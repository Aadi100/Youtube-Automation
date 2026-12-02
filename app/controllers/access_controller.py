"""Controller (the C of MVC): members asking the owner to approve their YouTube connection, and the owner's switch, queue and answers."""
from flask import Blueprint

from app.http import OWNER_ONLY, register
from app.services import access_service as svc


def _safe(fn):
    def wrap(h, *a):
        try:
            return fn(h, *a)
        except LookupError:
            h.send_json(404, {"error": "That was not found."})
    wrap.__name__ = fn.__name__
    return wrap


def h_state(h):
    h.send_json(200, svc.yt_state(h.uid))


def h_request(h):
    svc.request_youtube(h.uid)
    h.send_json(201, svc.yt_state(h.uid))


def h_cancel(h):
    svc.cancel(h.uid)
    h.send_json(200, svc.yt_state(h.uid))


def h_list(h):
    h.send_json(200, svc.list_all(str(h.q.get("status") or "pending")))


def h_setting(h):
    svc.set_yt_gate(bool(h.body_json().get("yt_approval")))
    h.send_json(200, {"gate": svc.yt_gate_on()})


@_safe
def h_decide(h, rid):
    d = h.body_json()
    h.send_json(200, svc.decide(h.uid, rid, bool(d.get("approve")), str(d.get("note") or "")))


@_safe
def h_revoke(h, rid):
    h.send_json(200, svc.revoke(h.uid, rid, str(h.body_json().get("note") or "")))


OWNER_ONLY.update({h_list, h_setting, h_decide, h_revoke})
ROUTES = [
    (r"/api/access/youtube", "GET", h_state),
    (r"/api/access/youtube", "POST", h_request),
    (r"/api/access/youtube/cancel", "POST", h_cancel),
    (r"/api/admin/access", "GET", h_list),
    (r"/api/admin/access/settings", "PUT", h_setting),
    (r"/api/admin/access/([0-9a-f]{24})/decide", "POST", h_decide),
    (r"/api/admin/access/([0-9a-f]{24})/revoke", "POST", h_revoke),
]
bp = Blueprint("access", __name__)
register(bp, ROUTES)
