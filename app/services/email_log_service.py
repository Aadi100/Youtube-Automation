"""The owner's list of emails: which ones went out, which failed (and why), what each one said, and sending one again.

Every email is written to the log by notify_service.send_mail at the moment it is tried, so this list is what really happened.
A resend sends the same subject and text to the same address again; it is never charged to a member.
"""
import re
from datetime import timedelta
from pathlib import Path
from typing import Dict, List, Optional

from app.models import EmailLog, User, clean, now, oid

OTHER_KINDS = {"approval": "Approve and publish a video", "failed_run": "A run failed (to you)", "alert": "Server alert (to you)", "test": "Test email", "other": "Other"}
PER_PAGE = 30


def kind_names() -> Dict[str, str]:
    from app.services import notification_service as notes
    return {**{k: v[0] for k, v in notes.KINDS.items()}, **OTHER_KINDS}


def _row(r: Dict, names: Dict[str, str], people: Dict[str, Dict]) -> Dict:
    c = clean(r)
    who = people.get(r.get("user_id") or "") or {}
    return {"id": c["id"], "t": c.get("t"), "kind": r.get("kind") or "other", "kind_name": names.get(r.get("kind") or "other", r.get("kind") or "Other"), "to": r.get("to") or "",
            "member": who.get("name") or "", "member_email": who.get("email") or "", "subject": r.get("subject") or "", "ok": bool(r.get("ok")), "error": r.get("error") or "",
            "resent_count": int(r.get("resent_count") or 0), "resent_ok": bool(r.get("resent_ok")), "resent_of": r.get("resent_of") or ""}


def _people(rows: List[Dict]) -> Dict[str, Dict]:
    ids = []
    for r in rows:
        try:
            if r.get("user_id"):
                ids.append(oid(r["user_id"]))
        except ValueError:
            pass
    return {str(u["_id"]): u for u in User.find_all(id__in=ids)} if ids else {}


def listing(status: str = "", kind: str = "", q: str = "", days: int = 30, page: int = 1) -> Dict:
    days, page = max(1, min(90, int(days or 30))), max(1, int(page or 1))
    base = {"t__gte": now() - timedelta(days=days)}
    if kind:
        base["kind"] = kind
    query = EmailLog.objects(**base)
    q = (q or "").strip()[:80]
    if q:
        from mongoengine import Q
        query = query.filter(Q(to__icontains=q) | Q(subject__icontains=q))
    sent, failed = query.filter(ok=True).count(), query.filter(ok=False).count()
    shown = query.filter(ok=True) if status == "sent" else query.filter(ok=False) if status == "failed" else query
    total = sent + failed if status not in ("sent", "failed") else (sent if status == "sent" else failed)
    rows = [r.to_mongo().to_dict() for r in shown.order_by("-t").skip((page - 1) * PER_PAGE).limit(PER_PAGE)]
    names, people = kind_names(), _people(rows)
    used = sorted({k for k in EmailLog.objects(t__gte=now() - timedelta(days=days)).distinct("kind")})
    from app.services import notify_service as mail
    waiting = EmailLog.objects(ok=False, resent_ok__ne=True, resent_of__in=["", None], t__gte=now() - timedelta(days=7)).count()
    return {"rows": [_row(r, names, people) for r in rows], "total": total, "page": page, "pages": max(1, -(-total // PER_PAGE)), "sent": sent, "failed": failed,
            "to_resend": waiting, "kinds": [{"id": k, "name": names.get(k, k)} for k in used], "configured": mail.configured()}


def detail(eid: str) -> Dict:
    r = EmailLog.find_one(id=oid(eid))
    if not r:
        raise LookupError("email")
    page = re.sub(r"<img[^>]*cid:thumb[^>]*>", "", r.get("html") or "")        # the attached picture is not stored in the page
    out = _row(r, kind_names(), _people([r]))
    out.update({"text": r.get("text") or "", "html": page, "has_image": bool(r.get("image"))})
    return out


def resend(eid: str) -> Dict:
    """Send the same email again to the same address. The result is written as a new row; a failed original is marked fixed when it arrives."""
    r = EmailLog.find_one(id=oid(eid))
    if not r:
        raise LookupError("email")
    from app.services import notify_service as mail
    cfg = mail.get_cfg()
    cfg["to"] = r.get("to") or cfg["to"]
    image = Path(r["image"]) if r.get("image") else None
    ok, msg = mail.send_mail(r.get("subject") or "", r.get("text") or "", r.get("html") or None, image if image and image.is_file() else None, cfg,
                             kind=r.get("kind") or "other", user_id=r.get("user_id") or "", resent_of=str(r["_id"]))
    EmailLog.objects(id=r["_id"]).update(inc__resent_count=1, **({"set__resent_ok": True} if ok and not r.get("ok") else {}))
    return {"ok": ok, "message": msg}


def resend_failed(limit: int = 50) -> Dict:
    """Send again every email that failed in the last 7 days and was not delivered since."""
    todo = EmailLog.find_all(ok=False, resent_ok__ne=True, resent_of__in=["", None], t__gte=now() - timedelta(days=7), order=("t",), limit=limit)
    done = sum(1 for r in todo if resend(str(r["_id"]))["ok"])
    return {"tried": len(todo), "sent": done, "failed": len(todo) - done}
