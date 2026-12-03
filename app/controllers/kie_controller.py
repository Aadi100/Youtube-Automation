"""Controller (the C of MVC): the Video maker (BETA, owner only), videos made by kie.ai from a model and a prompt."""
from flask import Blueprint

from app.http import OWNER_ONLY, register
from app.services import kie_service as svc


def _guard(fn):
    def wrap(h, *a):
        try:
            return fn(h, *a)
        except LookupError:
            h.send_json(404, {"error": "That was not found."})
    wrap.__name__ = fn.__name__
    return wrap


def h_home(h):
    """Always answers (the menu asks it): the page is for the owner only while it is in beta."""
    ok = h.is_owner()
    h.send_json(200, {"allowed": ok, **(svc.config() if ok else {})})


@_guard
def h_list(h):
    h.send_json(200, {"jobs": svc.list_jobs(h.uid)})


@_guard
def h_create(h):
    h.send_json(201, svc.create(h.uid, h.body_json()))


@_guard
def h_file(h, jid):
    p = svc.file_path(h.uid, jid)
    j = svc.get(h.uid, jid)
    import re
    name = (re.sub(r'[<>:"/\\|?*\x00-\x1f#]', "", j.get("prompt") or "video").strip()[:50] or "video") + ".mp4" if h.q.get("download") == "1" else None
    h.send_file(p, filename=name)


@_guard
def h_delete(h, jid):
    svc.delete(h.uid, jid)
    h.send_json(200, {"ok": True})


OWNER_ONLY.update({h_list, h_create, h_file, h_delete})
ROUTES = [
    (r"/api/kie", "GET", h_home),
    (r"/api/kie/jobs", "GET", h_list),
    (r"/api/kie/jobs", "POST", h_create),
    (r"/api/kie/jobs/([0-9a-f]{24})/file", "GET", h_file),
    (r"/api/kie/jobs/([0-9a-f]{24})", "DELETE", h_delete),
]
bp = Blueprint("kie", __name__)
register(bp, ROUTES)
