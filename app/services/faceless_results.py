"""Results of a faceless channel plan: what happened on YouTube to the videos it made, what seems to work, what needs attention, and a short hint the next planning can use.

A topic that was made has a story job; the finished video carries that job's id (`story_job_id`), so every video is linked to its topic, format, series and source.
The numbers are the ones the studio already reads from YouTube Analytics for each uploaded video (the channel owner must have allowed Analytics). Nothing here is a fact about WHY
a video did well: the sentences are suggestions from comparing your own videos, and they appear only when there are enough videos with numbers to compare.
"""
import statistics
from datetime import datetime, timezone
from typing import Dict, List, Optional

from app.models import PlanTopic, Video, now
from app.services import analytics_service as an

MIN_VIDEOS = 5            # numbered videos needed before any comparison is made
MIN_GROUP = 2             # videos a group needs before it is compared with another
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _num(v) -> Optional[float]:
    try:
        return None if v is None else float(v)
    except (TypeError, ValueError):
        return None


def _day(d) -> Optional[str]:
    return d.strftime("%Y-%m-%d") if d else None


def _avg(rows: List[Dict], k: str) -> Optional[float]:
    xs = [r[k] for r in rows if r.get(k) is not None]
    return round(sum(xs) / len(xs), 1) if xs else None


def rows_for(uid, pid: str, plan: Dict) -> List[Dict]:
    """One row per topic that was made: its video (if saved), where it stands on YouTube and its numbers."""
    topics = [t for t in PlanTopic.find_all(plan_id=pid, limit=400) if t.get("story_id") and t.get("status") in ("done", "making")]
    vids = {str(v.get("story_job_id")): v for v in Video.find_all(user_id=str(uid), story_job_id__in=[t["story_id"] for t in topics])} if topics else {}
    out = []
    for t in topics:
        v = vids.get(t["story_id"])
        a = an.view(v) if v else None
        yid = (v or {}).get("youtube_id")
        pub = (v or {}).get("uploaded_at") or (v or {}).get("created_at")
        out.append({"topic_id": str(t["_id"]), "title": t.get("title"), "format": t.get("format") or plan.get("format"), "series": bool(t.get("series_id")), "verified": bool(t.get("verified")),
                    "video_id": str(v["_id"]) if v else "", "state": ("public" if (v or {}).get("status") == "public" else "uploaded") if yid else ("waiting" if v else "making"),
                    "youtube_url": (v or {}).get("youtube_url") or (f"https://youtu.be/{yid}" if yid else ""), "published": _day(pub) if yid else None,
                    "weekday": WEEKDAYS[pub.weekday()] if yid and pub else None, "age_days": (now() - pub).days if yid and pub else None,
                    "views": int(a["views"]) if a else None, "avp": _num(a.get("avp")) if a else None, "avd": _num(a.get("avd")) if a else None, "stayed": (round(_num(a.get("stayed")) * 100, 1) if a and a.get("stayed") is not None else None),
                    "minutes": _num(a.get("minutes")) if a else None, "likes": a.get("likes") if a else None, "comments": a.get("comments") if a else None, "shares": a.get("shares") if a else None})
    out.sort(key=lambda r: (r["published"] or "", r["title"] or ""))
    return out


def _group(rows: List[Dict], key) -> List[Dict]:
    g: Dict[str, List[Dict]] = {}
    for r in rows:
        k = key(r)
        if k:
            g.setdefault(k, []).append(r)
    return [{"name": k, "videos": len(v), "views": _avg(v, "views"), "avp": _avg(v, "avp"), "stayed": _avg(v, "stayed")} for k, v in sorted(g.items())]


def _compare(groups: List[Dict], what: str, fmt_name=lambda x: x) -> List[Dict]:
    """A plain sentence when one group clearly keeps people watching longer (or gets clearly more views) than another."""
    ok = [g for g in groups if g["videos"] >= MIN_GROUP and g["avp"] is not None]
    if len(ok) < 2:
        return []
    best, worst = max(ok, key=lambda g: g["avp"]), min(ok, key=lambda g: g["avp"])
    out = []
    if best["avp"] - worst["avp"] >= 8:
        out.append({"kind": "good", "text": f"{what}: {fmt_name(best['name'])} videos keep people watching longer ({best['avp']:.0f}% watched on average, against {worst['avp']:.0f}% for {fmt_name(worst['name'])}).", "dim": what, "best": best["name"]})
    vb = [g for g in ok if g["views"]]
    if len(vb) >= 2:
        hi, lo = max(vb, key=lambda g: g["views"]), min(vb, key=lambda g: g["views"])
        if hi["views"] >= 1.5 * lo["views"] and hi["name"] != best["name"]:
            out.append({"kind": "info", "text": f"{what}: {fmt_name(hi['name'])} videos get more views ({hi['views']:.0f} on average, against {lo['views']:.0f}).", "dim": what, "best": hi["name"]})
    return out


def _within_format(num: List[Dict], fname) -> List[Dict]:
    """Source and series, compared only among videos of the same kind (a story has no source, a fact usually has one: mixing them would prove nothing)."""
    out = []
    for fmt in sorted({r["format"] for r in num}):
        rows = [r for r in num if r["format"] == fmt]
        if len(rows) < 4:
            continue
        for key, what, yes, no in ((lambda r: "yes" if r["verified"] else "no", "Source", "with a source", "without one"), (lambda r: "yes" if r["series"] else "no", "Series", "in a series", "single")):
            g = _group(rows, lambda r: key(r))
            hi = next((x for x in g if x["name"] == "yes"), None)
            lo = next((x for x in g if x["name"] == "no"), None)
            if hi and lo and hi["videos"] >= MIN_GROUP and lo["videos"] >= MIN_GROUP and hi["avp"] is not None and lo["avp"] is not None and abs(hi["avp"] - lo["avp"]) >= 8:
                better, worse, bw, ww = (hi, lo, yes, no) if hi["avp"] > lo["avp"] else (lo, hi, no, yes)
                out.append({"kind": "good", "text": f"{what} ({fname(fmt)} only): videos {bw} keep people watching longer ({better['avp']:.0f}% watched on average, against {worse['avp']:.0f}% {ww}).", "dim": what, "best": better["name"]})
    return out


def results(uid, pid: str, plan: Dict, formats: Dict) -> Dict:
    """Everything the Results tab shows."""
    rows = rows_for(uid, pid, plan)
    pub = [r for r in rows if r["state"] in ("uploaded", "public")]
    num = [r for r in pub if r["views"] is not None]
    connected, granted = bool(an.yt.get_account(uid)), an.granted(uid)
    fname = lambda f: (formats.get(f) or [f])[0]
    state = ("no_channel" if not connected else "no_permission" if not granted else "nothing_published" if not pub else "waiting_for_numbers" if not num else "ok")
    out = {"state": state, "connected": connected, "granted": granted,
           "funnel": {"made": len([r for r in rows if r["state"] != "making"]), "waiting": len([r for r in rows if r["state"] == "waiting"]), "published": len(pub), "with_numbers": len(num)},
           "videos": rows, "totals": None, "best": None, "worst": None, "groups": {}, "insights": [], "warnings": []}
    if not num:
        return out
    out["totals"] = {"views": sum(r["views"] for r in num), "avg_views": _avg(num, "views"), "avp": _avg(num, "avp"), "stayed": _avg(num, "stayed"), "likes": sum(int(r["likes"] or 0) for r in num),
                     "comments": sum(int(r["comments"] or 0) for r in num), "minutes": round(sum(r["minutes"] or 0 for r in num))}
    ranked = sorted(num, key=lambda r: (r["avp"] if r["avp"] is not None else -1, r["views"]), reverse=True)
    out["best"], out["worst"] = ranked[0], ranked[-1] if len(ranked) > 1 else None
    out["groups"] = {"format": _group(num, lambda r: r["format"]), "series": _group(num, lambda r: "In a series" if r["series"] else "Single video"),
                     "source": _group(num, lambda r: "With a source" if r["verified"] else "No source"), "weekday": _group(num, lambda r: r["weekday"])}
    ins, warn = [], []
    if len(num) >= MIN_VIDEOS:
        ins += _compare(out["groups"]["format"], "Kind of video", fname)
        ins += _within_format(num, fname)                                    # source and series are only compared inside ONE kind of video, so the kind cannot be the real reason
        if len(num) >= 10:                                                   # a weekday needs several videos before it means anything
            ins += _compare([g for g in out["groups"]["weekday"] if g["videos"] >= 3], "Day posted")
        views = [r["views"] for r in num]
        med = statistics.median(views)
        for r in num:
            if med > 0 and r["views"] >= 2 * med and len(num) >= 3:
                ins.append({"kind": "good", "text": f"“{r['title']}” took off ({r['views']} views, about {r['views'] / med:.0f}x the usual). A part 2 or a similar topic may do well.", "dim": "winner", "best": r["title"]})
                break
        if len(num) >= 6:
            last, before = num[-3:], num[-6:-3]
            if _avg(before, "views") and _avg(last, "views") < 0.6 * _avg(before, "views"):
                warn.append(f"Views are falling: the last 3 videos got {_avg(last, 'views'):.0f} on average, the 3 before got {_avg(before, 'views'):.0f}. Try a different topic or format.")
    weak = [r for r in num if (r["age_days"] or 0) >= 2 and ((r["stayed"] is not None and r["stayed"] < 45) or (r["stayed"] is None and r["avp"] is not None and r["avp"] < 30))]
    if weak:
        warn.append("People leave early in " + ", ".join(f"“{r['title']}”" for r in weak[:3]) + ("…" if len(weak) > 3 else "") + ". A stronger opening line may help.")
    out["insights"], out["warnings"] = ins[:6], warn[:3]
    if len(num) < MIN_VIDEOS:
        out["note"] = f"Comparisons start when {MIN_VIDEOS} videos have numbers ({len(num)} so far)."
    return out


def hint(uid, pid: str, plan: Dict, formats: Dict) -> str:
    """A short sentence for the next planning prompts: what has worked on this channel. Empty until there is enough data."""
    try:
        r = results(uid, pid, plan, formats)
    except Exception:
        return ""
    if r["state"] != "ok" or len([v for v in r["videos"] if v["views"] is not None]) < MIN_VIDEOS:
        return ""
    bits = [i["text"].split(": ", 1)[-1] for i in r["insights"] if i["dim"] in ("Kind of video", "Series", "Source")][:3]
    if r["best"]:
        bits.append(f"the best video so far was “{r['best']['title']}”")
    return "; ".join(bits)[:420]
