"""Controller (the C of MVC): the owner's list of emails (sent and failed) and resending them."""
from flask import Blueprint

from app.http import OWNER_ONLY, register
from app.services import email_log_service as svc


def _safe(fn):
    def wrap(h, *a):
        try:
            return fn(h, *a)
        except (LookupError, ValueError):
            h.send_json(404, {"error": "That email was not found (it may be older than 90 days)."})
    wrap.__name__ = fn.__name__
    return wrap


def h_list(h):
    h.send_json(200, svc.listing(str(h.q.get("status") or ""), str(h.q.get("kind") or ""), str(h.q.get("q") or ""), int(h.q.get("days") or 30), int(h.q.get("page") or 1)))


@_safe
def h_one(h, eid):
    h.send_json(200, svc.detail(eid))


@_safe
def h_resend(h, eid):
    r = svc.resend(eid)
    h.send_json(200 if r["ok"] else 400, r if r["ok"] else {"error": r["message"]})


def h_resend_failed(h):
    h.send_json(200, svc.resend_failed())


OWNER_ONLY.update({h_list, h_one, h_resend, h_resend_failed})
ROUTES = [
    (r"/api/admin/emails", "GET", h_list),
    (r"/api/admin/emails/resend-failed", "POST", h_resend_failed),
    (r"/api/admin/emails/([0-9a-f]{24})", "GET", h_one),
    (r"/api/admin/emails/([0-9a-f]{24})/resend", "POST", h_resend),
]
bp = Blueprint("emails", __name__)
register(bp, ROUTES)
