"""The clip finder: scan a stream, replay or video, show the member every good moment found, and process only the ones they pick.

A long video is read automatically in parts of 20 minutes, one after another (a 100 minute video is 5 parts), and every part adds its best moments to one list.
One scan reads at most 3 hours; "scan more" goes on after that. An uploaded video is read the same way.
Nothing here costs tokens (see app/engine/finder.py). The expensive steps (commentary, voice, thumbnail) only run for picked clips.
"""
import secrets
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, List, Optional

from app.config import BASE_DIR, OUTPUT_DIR
from app.engine import clipcfg
from app.engine import discovery as D
from app.engine import finder as F
from app.models import Scan, now, oid
from app.services import editor_service as ed
from app.services import notification_service as notes

PART_SECONDS = 20 * 60                            # one part of a long video
LAST_PART_MIN = 150                               # a rest shorter than this joins the last part
MAX_SCAN_SECONDS = ed.MAX_SOURCE_SECONDS          # one scan reads at most this much (3 hours)
MAX_CANDIDATES = 10                               # moments kept from a one-part video
TOTAL_CANDIDATES = 30                             # about this many moments in all from a long video
KEEP_SCANS = 6
KEEP_HOURS = 72
_SCAN = threading.Semaphore(1)                    # one scan at a time: they use the network and the CPU of the shared server


def folder(uid, sid) -> Path:
    d = OUTPUT_DIR / "finder" / str(uid) / str(sid)
    d.mkdir(parents=True, exist_ok=True)
    return d


def valid_url(url: str) -> bool:
    url = (url or "").strip()
    return len(url) <= 300 and bool(ed.LINK_RE.match(url) or F.is_channel_url(url))


# ---------------------------------------------------------------- what the browser sees
def cview(sid: str, c: Dict) -> Dict:
    return {"id": c["id"], "start": c["start"], "end": c["end"], "length": round(c["end"] - c["start"]), "score": c["score"], "reasons": c.get("reasons") or [],
            "ready": bool(c.get("ready")), "video": f"/api/finder/scans/{sid}/c/{c['id']}/video", "thumb": f"/api/finder/scans/{sid}/c/{c['id']}/thumb" if c.get("has_thumb") else None}


def view(doc: Dict) -> Dict:
    sid = str(doc["_id"])
    cands = [c for c in (doc.get("candidates") or []) if not c.get("flagged")]
    return {"id": sid, "title": doc.get("title"), "creator": doc.get("creator"), "platform": doc.get("platform"), "kind": doc.get("kind"), "live": bool(doc.get("live")),
            "status": doc.get("status"), "message": doc.get("message") or "", "pct": int(doc.get("pct") or 0), "duration": doc.get("duration"), "window": doc.get("window"),
            "part": int(doc.get("part") or 0), "parts": int(doc.get("parts") or 1), "max_hours": MAX_SCAN_SECONDS // 3600,
            "next_start": doc.get("next_start"), "more": bool(doc.get("more")), "hidden": sum(1 for c in (doc.get("candidates") or []) if c.get("flagged")),
            "candidates": [cview(sid, c) for c in sorted(cands, key=lambda c: -c["score"])], "created_at": doc["created_at"].replace(tzinfo=None).isoformat() + "Z" if doc.get("created_at") else None,
            "url": doc.get("url"), "note": doc.get("note") or ""}


def get_scan(uid, sid: str, is_owner: bool = False) -> Optional[Dict]:
    try:
        doc = Scan.find_one(id=oid(sid))
    except ValueError:
        return None
    return doc if doc and (doc.get("user_id") == str(uid) or is_owner) else None


def list_scans(uid) -> List[Dict]:
    return [{"id": str(d["_id"]), "title": d.get("title"), "creator": d.get("creator"), "status": d.get("status"), "kind": d.get("kind"),
             "count": sum(1 for c in (d.get("candidates") or []) if not c.get("flagged")), "created_at": d["created_at"].replace(tzinfo=None).isoformat() + "Z"}
            for d in Scan.find_all(user_id=str(uid), order=("-created_at",), limit=KEEP_SCANS)]


def delete_scan(uid, sid: str) -> bool:
    d = get_scan(uid, sid)
    if not d:
        return False
    shutil.rmtree(OUTPUT_DIR / "finder" / str(uid) / sid, ignore_errors=True)
    Scan.objects(id=d["_id"]).delete()
    return True


def _prune(uid) -> None:
    docs = Scan.find_all(user_id=str(uid), order=("-created_at",))
    for i, d in enumerate(docs):
        old = d.get("created_at") and (now() - d["created_at"].replace(tzinfo=now().tzinfo)).total_seconds() > KEEP_HOURS * 3600
        if i >= KEEP_SCANS or old:
            shutil.rmtree(OUTPUT_DIR / "finder" / str(uid) / str(d["_id"]), ignore_errors=True)
            Scan.objects(id=d["_id"]).delete()


# ---------------------------------------------------------------- how a long video is split
def overlap() -> int:
    """Seconds of the end of the last part that the next part listens to again, so a moment on the border is not cut in half."""
    before, after = clipcfg.span()
    return int(max(30, min(90, before + after + 10)))


def plan_parts(dur: float, a: Optional[float] = None, b: Optional[float] = None) -> List[tuple]:
    """The parts one scan reads, in order: [(start, end), ...] in seconds. A part is PART_SECONDS long; a rest shorter than LAST_PART_MIN joins the last part.
    One scan never reads more than MAX_SCAN_SECONDS (a longer video goes on with 'scan more')."""
    a = max(0.0, float(a or 0.0))
    end = min(float(dur or 0), float(b) if b else a + MAX_SCAN_SECONDS, a + MAX_SCAN_SECONDS)
    parts, s = [], a
    while s < end - 1:
        e = min(end, s + PART_SECONDS)
        if end - e < LAST_PART_MIN:
            e = end
        parts.append((s, e))
        s = e
    return parts


def probe(uid, url: Optional[str] = None, source_id: Optional[str] = None) -> Dict:
    """How long a link or an uploaded video is, and how many parts the scan will use. Reads only the length; nothing is downloaded or saved."""
    if source_id:
        s = ed.get_source(uid, str(source_id))
        if not s:
            raise ValueError("That upload is not available any more.")
        dur, title, live = float(s.get("duration") or 0), s.get("title") or "My video", False
    else:
        url = (url or "").strip()
        if not valid_url(url):
            raise ValueError("Paste a link to a YouTube, Twitch or Kick video, a stream replay or a live stream.")
        if F.is_channel_url(url):                              # a streamer's live page: read back, one pass
            return {"title": "", "duration": 0, "live": True, "parts": 1, "part_seconds": PART_SECONDS, "max_seconds": MAX_SCAN_SECONDS, "limited": False}
        info = F.probe_url(url)
        dur, title, live = float(info["duration"] or 0), info["title"], bool(info["live"])
    n = 1 if live else len(plan_parts(dur))
    return {"title": str(title)[:140], "duration": dur, "live": live, "parts": n, "part_seconds": PART_SECONDS, "max_seconds": MAX_SCAN_SECONDS, "limited": dur > MAX_SCAN_SECONDS}


# ---------------------------------------------------------------- scanning
def _set(sid, **f) -> None:
    Scan.objects(id=oid(str(sid))).update(**{f"set__{k}": v for k, v in f.items()})


def start_scan(uid, url: Optional[str] = None, start=None, end=None, safety_on: bool = True, source_id: Optional[str] = None) -> str:
    url = (url or "").strip()
    local = None
    if source_id:                                              # an uploaded video of this member (never a path from the browser)
        local = ed.get_source(uid, str(source_id))
        if not local:
            raise ValueError("That upload is not available any more.")
        url = f"upload:{local['_id']}"
    elif not valid_url(url):
        raise ValueError("Paste a link to a YouTube, Twitch or Kick video, a stream replay or a live stream.")
    a, b = (ed._parse_time(start), ed._parse_time(end)) if (start or end) else (None, None)
    if a is not None and b and b - a < 60:
        raise ValueError("Choose a part at least a minute long.")
    if Scan.total(user_id=str(uid), status="running"):
        raise ValueError("A scan is already running. Wait for it to finish.")
    from app.services import token_service as tokens
    why = tokens.small_shortfall(uid, "finder_scan")
    if why:
        raise ValueError(why)
    _prune(uid)
    doc = Scan(user_id=str(uid), title=(local.get("title") if local else "Scanning…"), url=url, kind="vod", status="running", created_at=now(), pct=2, message="Starting…", candidates=[],
               local_source=str(local["_id"]) if local else None).save()
    threading.Thread(target=_run, args=(str(uid), str(doc.id), url, a, b, safety_on, False), daemon=True).start()
    return str(doc.id)


def scan_more(uid, sid: str, safety_on: bool = True) -> str:
    d = get_scan(uid, sid)
    if not d:
        raise ValueError("That scan is not available any more.")
    if d.get("status") == "running" or Scan.total(user_id=str(uid), status="running"):
        raise ValueError("A scan is already running. Wait for it to finish.")
    if not d.get("more"):
        raise ValueError("There is nothing more to scan in this source.")
    from app.services import token_service as tokens
    why = tokens.small_shortfall(uid, "finder_scan")
    if why:
        raise ValueError(why)
    a = float(d.get("next_start") or 0)
    _set(sid, status="running", pct=2, message="Scanning the next part…")
    threading.Thread(target=_run, args=(str(uid), sid, d["url"], a, None, safety_on, True), daemon=True).start()
    return sid


def _run(uid: str, sid: str, url: str, a: Optional[float], b: Optional[float], safety_on: bool, more: bool) -> None:
    try:
        _scan(uid, sid, url, a, b, safety_on, more)
    except ValueError as e:
        _set(sid, status="error", message=str(e)[:300])
    except Exception as e:
        _set(sid, status="error", message=f"Something went wrong: {type(e).__name__}: {str(e)[:200]}")


def _scan(uid: str, sid: str, url: str, a: Optional[float], b: Optional[float], safety_on: bool, more: bool) -> None:
    from app.engine import safety
    from app.services import token_service as tokens
    fold = folder(uid, sid)
    doc = Scan.find_one(id=oid(sid))
    before, after = clipcfg.span()
    ov = overlap()
    local = None                                               # the member's uploaded video, when this scan is of an upload
    if doc.get("local_source"):
        src = ed.get_source(uid, str(doc["local_source"]))
        if not src:
            raise ValueError("The uploaded video is not there any more. Upload it again.")
        local = Path(src["path"])
    _set(sid, message="Reading the link…" if not local else "Reading the video…", pct=3)
    src_url = url
    if local:
        info = {"id": str(doc["local_source"]), "title": src.get("title") or "My video", "creator": "My video", "channel_url": None, "duration": float(src.get("duration") or 0), "live": False,
                "heatmap": [], "age_limit": 0, "url": None, "platform": "upload"}
    elif F.is_channel_url(url):                                # a streamer's live page
        if F.platform_of(url) == "twitch":
            vod = F.twitch_current_vod(url.rstrip("/").rsplit("/", 1)[-1])
            if vod:
                src_url = vod
        if src_url == url:
            info = F.probe_url(url)                            # not a Twitch replay: read the live stream itself (raises when it is offline)
        else:
            info = F.probe_url(src_url)
            info["live"] = True
    else:
        info = F.probe_url(url)
    if safety_on and info["age_limit"] >= 18:
        raise ValueError("That video is age-restricted, so it cannot be used.")
    live_rec = info["live"] and src_url == url and not local   # YouTube / Kick live: read back what the stream keeps
    kind = "live" if live_rec else ("file" if local else "vod")
    fields = dict(title=info["title"][:140], creator=info["creator"], channel_url=info["channel_url"], platform=info["platform"], kind=kind, live=bool(info["live"]),
                  source_id=info["id"], page_url=info["url"], scan_url=src_url)

    def mine():                                                # the scan as saved now, or None when the member deleted it (that stops the scan)
        return Scan.find_one(id=oid(sid))

    def make_previews(cands, media_of, src_of, done_base, done_span, label):
        """Cut a small playable preview of each new moment (two at a time) and hide the ones the free safety detector would block."""
        def one(c):
            out = fold / f"{c['id']}.mp4"
            try:
                if media_of:
                    F.cut_preview(media_of, c["start"], c["end"], out)
                else:
                    F.download_preview(src_of, c["start"], c["end"], out)
                c["ready"] = True
                if F.thumbnail(out, fold / f"{c['id']}.jpg"):
                    c["has_thumb"] = True
                if safety_on:
                    try:
                        ok, _why = (lambda r: (r[0] is not False, r[1]))(safety.review_locally(out))
                        if not ok:
                            c["flagged"] = True
                    except Exception:
                        pass
            except Exception as e:
                c["flagged"] = True
                c["error"] = str(e)[:120]
            return c
        done = 0
        with ThreadPoolExecutor(2) as pool:
            for _c in pool.map(one, cands):
                done += 1
                cur = mine()
                if not cur:
                    return
                keep = [x for x in (cur.get("candidates") or []) if x["id"] not in {y["id"] for y in cands}]
                _set(sid, candidates=keep + cands, pct=min(99, done_base + int(done_span * done / len(cands))), message=f"{label}: previews ready {done} of {len(cands)}")

    ok_total = 0
    if live_rec:                                               # one pass over what the live stream still keeps
        _set(sid, message="Reading back the live stream…", pct=10, parts=1, part=1, **fields)
        rec = fold / "live.ts"
        with _SCAN:
            secs = F.record_back(src_url, rec)
        _set(sid, message="Listening for the best moments…", pct=45, duration=secs, window=[0, secs], more=False, note="Live stream: only the part the platform still keeps could be read.")
        found = F.sound_moments(rec, MAX_CANDIDATES + 4)
        cands = [{**c, "id": f"c{i + 1}", "ready": False, "flagged": False} for i, c in enumerate(F.merge(found, MAX_CANDIDATES))]
        if not cands:
            _set(sid, status="done", pct=100, message="No clear highlights found in this part.", candidates=[])
            return
        _set(sid, candidates=cands, message=f"Found {len(cands)} moments. Cutting previews…", pct=55)
        with _SCAN:
            make_previews(cands, rec, None, 55, 40, "Live stream")
        ok_total = sum(1 for c in (mine() or {}).get("candidates", []) if c.get("ready") and not c.get("flagged"))
    else:
        dur = info["duration"] or 0
        if not dur:
            raise ValueError("That stream has no replay to read, so only its live picture exists. Try again later, or open a past stream.")
        a0 = float(a or 0.0)
        parts = plan_parts(dur, a0, b)
        if not parts:
            raise ValueError("Nothing is left to scan after that point.")
        n = len(parts)
        cap = MAX_CANDIDATES if n == 1 else max(4, min(MAX_CANDIDATES, TOTAL_CANDIDATES // n))     # a long video gives fewer moments per part, so the whole list stays short
        scan_end = parts[-1][1]
        _set(sid, duration=dur, window=[a0, parts[0][1]], parts=n, part=0, **fields)
        heat = []
        if info["heatmap"]:
            heat = F.heat_moments(info, TOTAL_CANDIDATES + 10)        # YouTube's most-replayed peaks for the whole video, no download; each part takes its own
        for i, (ps, pe) in enumerate(parts):
            cur = mine()
            if not cur:
                return                                         # deleted by the member: stop
            old = list(cur.get("candidates") or [])
            base = 5 + int(90 * i / n)
            span = int(90 / n)
            tag = f"Part {i + 1} of {n}" if n > 1 else "This video"
            _set(sid, part=i + 1, window=[a0, pe], pct=base, message=f"{tag}: reading minutes {int(ps // 60)} to {int(pe // 60)}…")
            found = [c for c in heat if ps <= c["start"] < pe]
            if pe - ps >= before + after + 15:
                a_from = max(0.0, ps - ov) if (i > 0 or more) else ps
                with _SCAN:                                    # one heavy step at a time on the shared server; other members' scans take turns between parts
                    if local:
                        audio = F.cut_audio(local, (a_from, pe), fold / "audio")
                    else:
                        audio = F.download_audio(src_url, (a_from, pe), fold / "audio")
                _set(sid, pct=base + span // 3, message=f"{tag}: listening for the best moments…")
                try:
                    found += F.sound_moments(audio, cap + 4, offset=a_from)
                finally:
                    audio.unlink(missing_ok=True)
            cands = []
            for k, c in enumerate(F.merge(found, cap)):
                c = {**c, "id": f"c{len(old) + len(cands) + 1}", "ready": False, "flagged": False}
                if any(abs(o["start"] - c["start"]) < 25 for o in old):
                    continue
                cands.append(c)
            if not cands:
                _set(sid, pct=base + span, message=f"{tag}: no clear highlights here.")
                continue
            _set(sid, candidates=old + cands, pct=base + span // 2, message=f"{tag}: found {len(cands)} moments. Cutting previews…")
            with _SCAN:
                make_previews(cands, local, src_url, base + span // 2, span // 2, tag)
        cur = mine()
        if not cur:
            return
        ok_total = sum(1 for c in (cur.get("candidates") or []) if c.get("ready") and not c.get("flagged"))
        left = b is None and scan_end < dur - 120
        _set(sid, more=bool(left), next_start=scan_end, window=[a0, scan_end])
    cur = mine()
    if not cur:
        return
    if ok_total:
        tokens.charge_action(uid, "finder_scan", ref=sid)          # a scan that found moments is paid for once, however many parts it had; one that found nothing is free
    nparts = int(cur.get("parts") or 1)
    _set(sid, status="done", pct=100, message=(f"{ok_total} moment{'s' if ok_total != 1 else ''} ready to choose" + (f", from {nparts} parts." if nparts > 1 else ".")) if ok_total
         else "No clear highlights found." + (" Try scanning the next part." if cur.get("more") else ""))
    if ok_total:
        notes.notify(uid, "editor", "Your clip finder is done", f"{ok_total} moments found in {info['title'][:60]}. Open the Editor to choose.", "#/editor", "success", key=f"scan-{sid}")


# ---------------------------------------------------------------- picking
def candidate(doc: Dict, cid: str) -> Optional[Dict]:
    return next((c for c in (doc.get("candidates") or []) if c["id"] == cid and not c.get("flagged")), None)


def file_of(uid, sid: str, cid: str, what: str) -> Optional[Path]:
    p = folder(uid, sid) / f"{cid}.{'mp4' if what == 'video' else 'jpg'}"
    return p if p.is_file() else None


def _materialize(uid: str, doc: Dict, c: Dict, dest: Path) -> Path:
    """The chosen moment at full quality in its own file."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    if doc.get("kind") == "live":
        F.cut_full(folder(uid, str(doc["_id"])) / "live.ts", c["start"], c["end"], dest)
    elif doc.get("kind") == "file":                                 # an uploaded video: cut it from the member's own file
        src = ed.get_source(uid, str(doc.get("local_source") or ""))
        if not src:
            raise ValueError("The uploaded video is not there any more. Upload it again.")
        F.cut_full(Path(src["path"]), c["start"], c["end"], dest)
    else:
        D._fetch(doc.get("scan_url") or doc["url"], "finder", (c["start"], c["end"]), float(doc.get("duration") or 0), dest)
    if not dest.is_file():
        raise ValueError("Could not cut that moment.")
    return dest


def _credit(doc: Dict) -> Dict:
    return {"creator": doc.get("creator"), "title": doc.get("title"), "platform": doc.get("platform"), "video_url": doc.get("page_url") or doc.get("url"),
            "channel_url": doc.get("channel_url")}


def pick_editor(uid, sid: str, cids: List[str]) -> List[str]:
    """Open the chosen clips in the editor (each becomes an item in 'Open again'). Returns task ids."""
    doc = get_scan(uid, sid)
    if not doc:
        raise ValueError("That scan is not available any more.")
    chosen = [candidate(doc, c) for c in cids[:6]]
    if not chosen or any(c is None for c in chosen):
        raise ValueError("Choose at least one moment.")
    tasks = []
    for c in chosen:
        def work(report, c=c):
            report(10, "Cutting the moment…")
            out = ed.src_dir(uid) / f"find_{secrets.token_hex(5)}.mp4"
            _materialize(str(uid), doc, c, out)
            report(85, "Preparing…")
            title = f"{doc.get('title') or 'Moment'} ({int(c['start'] // 60)}:{int(c['start'] % 60):02d})"
            return {"source": ed._add(uid, title, out, "link", ed.editor.probe(out), credit=_credit(doc))}
        tasks.append(ed.start_task(uid, "download", work, ed._DOWNLOAD))
    return tasks


def pick_short(uid, sid: str, cids: List[str], audio_mode: str, after: str) -> List[str]:
    """Make an AI video (commentary, captions, thumbnail) from each chosen moment. Returns task ids; each task result holds the job id."""
    from app.services.queue_service import enqueue
    doc = get_scan(uid, sid)
    if not doc:
        raise ValueError("That scan is not available any more.")
    chosen = [candidate(doc, c) for c in cids[:5]]
    if not chosen or any(c is None for c in chosen):
        raise ValueError("Choose at least one moment.")
    if audio_mode not in ("replace", "bed", "original", "default"):
        audio_mode = "default"
    tasks = []
    for c in chosen:
        length = c["end"] - c["start"]
        if length > 58:
            raise ValueError("A Short can be at most 58 seconds. Use the editor for longer clips.")

        def work(report, c=c):
            report(10, "Cutting the moment…")
            out = BASE_DIR / "inputs" / str(uid) / "finder" / f"{sid}_{c['id']}_{secrets.token_hex(3)}.mp4"
            _materialize(str(uid), doc, c, out)
            report(80, "Starting your video…")
            bucket = f"fc_{doc.get('platform')}_{doc.get('source_id') or sid}_{int(c['start'] // 20)}"
            meta = {"streamer": doc.get("creator"), "title": doc.get("title"), "url": doc.get("page_url") or doc.get("url"), "channel_url": doc.get("channel_url"),
                    "source": doc.get("platform"), "claim": bucket}
            params = {"audio_mode": audio_mode if audio_mode != "default" else _default_audio(uid), "source": "youtube", "game_id": "auto", "diy": {"own_file": str(out), "own_meta": meta}}
            if after in ("auto", "hold"):
                params["after"] = after
            jid, err = enqueue("auto-short", params, "dashboard", uid)
            if jid is None:
                out.unlink(missing_ok=True)
                raise ValueError(err)
            return {"job_id": jid}
        tasks.append(ed.start_task(uid, "download", work, ed._DOWNLOAD))
    return tasks


def _default_audio(uid) -> str:
    from app.controllers.job_controller import default_audio
    return default_audio(uid)
