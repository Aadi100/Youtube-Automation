"""Controller (the C of MVC): refunds of tokens. A member asks (and sees the answer); the owner reviews, approves or declines and sets the rules."""
from flask import Blueprint

from app.http import OWNER_ONLY, register
from app.services import refund_service as svc


def _safe(fn):
    def wrap(h, *a):
        try:
            return fn(h, *a)
        except LookupError:
            h.send_json(404, {"error": "That was not found."})
    wrap.__name__ = fn.__name__
    return wrap


def h_mine(h):
    h.send_json(200, {"requests": svc.list_mine(h.uid), "days": svc.settings()["days"], "categories": [{"id": k, "name": n} for k, n in svc.CATEGORIES]})


def h_check(h):
    h.send_json(200, svc.check(h.uid, str(h.q.get("kind") or ""), str(h.q.get("ref") or "")))


@_safe
def h_request(h):
    d = h.body_json()
    h.send_json(201, svc.request(h.uid, str(d.get("kind") or ""), str(d.get("ref") or ""), str(d.get("category") or ""), str(d.get("text") or ""), d.get("amount")))


@_safe
def h_cancel(h, rid):
    h.send_json(200, svc.cancel(h.uid, rid))


def h_admin_list(h):
    h.send_json(200, {**svc.list_all(str(h.q.get("status") or "")), "settings": svc.settings()})


@_safe
def h_admin_decide(h, rid):
    d = h.body_json()
    h.send_json(200, svc.decide(h.uid, rid, bool(d.get("approve")), d.get("amount"), str(d.get("note") or "")))


def h_admin_settings(h):
    h.send_json(200, svc.settings())


def h_admin_settings_put(h):
    h.send_json(200, svc.set_settings(h.body_json()))


OWNER_ONLY.update({h_admin_list, h_admin_decide, h_admin_settings, h_admin_settings_put})
ROUTES = [
    (r"/api/refunds", "GET", h_mine),
    (r"/api/refunds", "POST", h_request),
    (r"/api/refunds/check", "GET", h_check),
    (r"/api/refunds/([0-9a-f]{24})/cancel", "POST", h_cancel),
    (r"/api/admin/refunds", "GET", h_admin_list),
    (r"/api/admin/refunds/settings", "GET", h_admin_settings),
    (r"/api/admin/refunds/settings", "PUT", h_admin_settings_put),
    (r"/api/admin/refunds/([0-9a-f]{24})/decide", "POST", h_admin_decide),
]
bp = Blueprint("refunds", __name__)
register(bp, ROUTES)
