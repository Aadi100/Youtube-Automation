"""Video maker (BETA, owner only): make a video with kie.ai from a model and a prompt.

kie.ai works in two steps: `createTask` returns a task id, and `recordInfo` says later whether it is waiting, generating, done (with the video link) or failed.
Nothing runs in the background here: every time the page asks for the list, each unfinished job is asked about once (at most every few seconds), so a restart of the
server loses nothing. A finished video is downloaded to outputs/kie/ (kie.ai keeps its own copy for only 14 days). The API key is saved in Setup (KIE_API_KEY) and never sent to the browser.
"""
import json
import os
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import requests

from app.config import OUTPUT_DIR
from app.models import KieJob, now, oid
from app.utils.envfile import read_env

API = "https://api.kie.ai/api/v1/jobs"
FOLDER = OUTPUT_DIR / "kie"
MAX_ACTIVE = 3                     # videos waiting or being made at the same time, so a mistake cannot spend a lot
GIVE_UP_AFTER = 60 * 60            # an unfinished job older than this is shown as failed
ASK_EVERY = 3.0                    # seconds between two questions to kie.ai about the same job
MAX_DOWNLOAD = 600 * 1024 * 1024
FINAL = ("success", "fail")

# the models the page offers. 'dur' is how that model wants the length: a number or a text ("5").
MODELS = {
    "ltx-2.5-fast": {"name": "LTX 2.5 Fast", "about": "Quick and cheap. Good for trying ideas.", "dur": "int"},
    "bytedance/v1-pro-text-to-video": {"name": "Seedance V1 Pro", "about": "Higher quality, up to 1080p.", "dur": "str"},
}
OTHER = "other"
ASPECTS = ["16:9", "9:16", "1:1"]
DURATIONS = [5, 10]
RESOLUTIONS = ["480p", "720p", "1080p"]
LABELS = {"waiting": "Waiting", "queuing": "In the queue", "generating": "Making it", "success": "Ready", "fail": "Did not work"}
CODE_HELP = {401: "kie.ai does not accept the API key. Check it in Setup.", 402: "There are not enough credits on your kie.ai account. Add credits there.", 429: "kie.ai says there are too many requests. Wait a minute.",
             455: "kie.ai is down for maintenance. Try again later.", 505: "kie.ai has turned this model off."}


def key() -> str:
    return (os.environ.get("KIE_API_KEY") or read_env().get("KIE_API_KEY", "")).strip()


def _head() -> Dict:
    return {"Authorization": f"Bearer {key()}", "Content-Type": "application/json"}


def _say(code, msg: str) -> str:
    try:
        return CODE_HELP.get(int(code)) or (str(msg or "kie.ai refused the request")[:200])
    except (TypeError, ValueError):
        return str(msg or "kie.ai refused the request")[:200]


def config() -> Dict:
    return {"has_key": bool(key()), "models": [{"id": k, "name": v["name"], "about": v["about"]} for k, v in MODELS.items()] + [{"id": OTHER, "name": "Other model (type its id)", "about": "Any kie.ai video model id."}],
            "aspects": ASPECTS, "durations": DURATIONS, "resolutions": RESOLUTIONS, "max_active": MAX_ACTIVE}


def _iso(d) -> Optional[str]:
    return d.astimezone(timezone.utc).isoformat() if isinstance(d, datetime) else None


def view(j: Dict) -> Dict:
    f = j.get("file")
    ok_file = bool(f) and Path(f).is_file()
    spec = MODELS.get(j.get("model") or "")
    return {"id": str(j["_id"]), "model": j.get("model"), "model_name": spec["name"] if spec else j.get("model"), "prompt": j.get("prompt") or "", "options": dict(j.get("options") or {}),
            "status": j.get("status") or "waiting", "label": LABELS.get(j.get("status") or "waiting", "Waiting"), "error": j.get("error") or "", "credits": j.get("credits"),
            "has_file": ok_file, "url": j.get("video_url") if (j.get("status") == "success" and not ok_file) else "", "created_at": _iso(j.get("created_at")), "finished_at": _iso(j.get("finished_at"))}


def _clean_model(model: str, custom: str) -> str:
    if model == OTHER:
        m = (custom or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9._/\-]{3,80}", m):
            raise ValueError("Type the model id exactly as kie.ai shows it, for example ltx-2.5-fast.")
        return m
    if model not in MODELS:
        raise ValueError("Choose one of the models.")
    return model


def create(uid, d: Dict) -> Dict:
    if not key():
        raise ValueError("Add your kie.ai API key first (Setup → Video maker).")
    model = _clean_model(str(d.get("model") or ""), str(d.get("custom") or ""))
    prompt = " ".join(str(d.get("prompt") or "").split())
    if len(prompt) < 5:
        raise ValueError("Write what the video should show (a few words at least).")
    if len(prompt) > 2000:
        raise ValueError("The prompt is too long (2000 letters at most).")
    asp, res = str(d.get("aspect_ratio") or "16:9"), str(d.get("resolution") or "720p")
    try:
        dur = int(d.get("duration") or 5)
    except (TypeError, ValueError):
        dur = 5
    if asp not in ASPECTS or res not in RESOLUTIONS or dur not in DURATIONS:
        raise ValueError("That size or length is not offered.")
    if KieJob.total(user_id=str(uid), status__in=["waiting", "queuing", "generating"]) >= MAX_ACTIVE:
        raise ValueError(f"{MAX_ACTIVE} videos are already being made. Wait for one to finish.")
    spec = MODELS.get(model) or {"dur": "int"}
    body = {"model": model, "input": {"prompt": prompt, "aspect_ratio": asp, "duration": str(dur) if spec["dur"] == "str" else dur, "resolution": res}}
    try:
        r = requests.post(f"{API}/createTask", headers=_head(), json=body, timeout=30)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise ValueError(f"Could not reach kie.ai ({type(e).__name__}). Try again.")
    if int(data.get("code") or 0) != 200 or not (data.get("data") or {}).get("taskId"):
        raise ValueError(_say(data.get("code"), data.get("msg")))
    j = KieJob(user_id=str(uid), model=model, prompt=prompt, options={"aspect_ratio": asp, "duration": dur, "resolution": res}, task_id=str(data["data"]["taskId"]), status="waiting", created_at=now(), asked_at=0.0).save()
    return view(KieJob.find_one(id=j.id))


def _download(j: Dict, url: str) -> Optional[str]:
    """Save the finished video on this server. Returns the path, or None when it could not be saved (the link is still shown)."""
    if not url.lower().startswith("https://"):
        return None
    folder = FOLDER / str(j["user_id"])
    folder.mkdir(parents=True, exist_ok=True)
    p = folder / f"{j['_id']}.mp4"
    try:
        with requests.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            n = 0
            with open(p, "wb") as f:
                for chunk in r.iter_content(1 << 20):
                    n += len(chunk)
                    if n > MAX_DOWNLOAD:
                        raise ValueError("too big")
                    f.write(chunk)
        return str(p)
    except (requests.RequestException, OSError, ValueError):
        p.unlink(missing_ok=True)
        return None


def refresh(j: Dict) -> Dict:
    """Ask kie.ai about an unfinished job once (not more often than every few seconds) and store the answer."""
    if j.get("status") in FINAL:
        return j
    t = time.time()
    if t - float(j.get("asked_at") or 0) < ASK_EVERY:
        return j
    KieJob.objects(id=j["_id"]).update(set__asked_at=t)
    upd: Dict = {}
    if (now() - j["created_at"]).total_seconds() > GIVE_UP_AFTER:
        upd = {"status": "fail", "error": "It took more than an hour, so the studio stopped waiting. Check your kie.ai account.", "finished_at": now()}
    else:
        try:
            r = requests.get(f"{API}/recordInfo", params={"taskId": j["task_id"]}, headers=_head(), timeout=30)
            data = r.json()
        except (requests.RequestException, ValueError):
            return j                                              # a hiccup: ask again at the next look
        code = int(data.get("code") or 0)
        if code == 422:
            upd = {"status": "fail", "error": "kie.ai does not know this task any more.", "finished_at": now()}
        elif code != 200:
            if code in (401, 402, 455, 505):
                upd = {"status": "fail", "error": _say(code, data.get("msg")), "finished_at": now()}
            else:
                return j
        else:
            info = data.get("data") or {}
            st = str(info.get("state") or "")
            if st in ("waiting", "queuing", "generating"):
                upd = {"status": st}
            elif st == "success":
                try:
                    url = (json.loads(info.get("resultJson") or "{}").get("resultUrls") or [""])[0]
                except (ValueError, AttributeError):
                    url = ""
                if not url:
                    upd = {"status": "fail", "error": "kie.ai finished but gave no video link.", "finished_at": now()}
                else:
                    path = _download(j, str(url))
                    upd = {"status": "success", "video_url": str(url), "file": path or "", "finished_at": now(), "error": "" if path else "The video is ready but could not be saved here. Use the link (kie.ai keeps it for 14 days)."}
                    try:
                        upd["credits"] = float(info.get("creditsConsumed")) if info.get("creditsConsumed") is not None else None
                    except (TypeError, ValueError):
                        pass
            elif st == "fail":
                upd = {"status": "fail", "error": (str(info.get("failMsg") or "kie.ai could not make this video."))[:300], "finished_at": now()}
    if upd:
        KieJob.objects(id=j["_id"]).update(**{f"set__{k}": v for k, v in upd.items()})
        j = KieJob.find_one(id=j["_id"])
    return j


def list_jobs(uid) -> List[Dict]:
    rows = KieJob.find_all(user_id=str(uid), order=("-created_at",), limit=30)
    out = []
    for i, j in enumerate(rows):
        out.append(view(refresh(j) if j.get("status") not in FINAL else j))
    return out


def get(uid, jid: str) -> Dict:
    j = KieJob.find_one(id=oid(jid), user_id=str(uid))
    if not j:
        raise LookupError("job")
    return j


def file_path(uid, jid: str) -> Path:
    j = get(uid, jid)
    p = Path(j.get("file") or "")
    if not j.get("file") or not p.is_file():
        raise LookupError("file")
    p.resolve().relative_to(FOLDER.resolve())
    return p


def delete(uid, jid: str) -> None:
    j = get(uid, jid)
    if j.get("file"):
        try:
            Path(j["file"]).unlink(missing_ok=True)
        except OSError:
            pass
    KieJob.objects(id=j["_id"]).delete()
