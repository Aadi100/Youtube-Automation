"""Controller (the C of MVC): buying tokens with a QR code. A member buys and uploads a receipt; the owner sets the packages and approves each payment."""
from flask import Blueprint

from app.http import OWNER_ONLY, register
from app.services import payment_service as svc


def _safe(fn):
    def wrap(h, *a):
        try:
            return fn(h, *a)
        except LookupError:
            h.send_json(404, {"error": "That was not found."})
    wrap.__name__ = fn.__name__
    return wrap


def _upload(h, limit: int) -> bytes:
    n = int(h.headers.get("Content-Length") or 0)
    if not 0 < n <= limit:
        raise ValueError(f"Send a picture smaller than {limit // 1024 // 1024} MB.")
    return h.rfile.read(n)


# ---- every member
def h_store(h):
    h.send_json(200, svc.store(h.uid))


def h_qr(h):
    p = svc.qr_path()
    if not p:
        return h.send_json(404, {"error": "No QR code yet."})
    h.send_file(p, "image/png")


def h_create(h):
    h.send_json(201, svc.create(h.uid, str(h.body_json().get("package_id") or "")))


@_safe
def h_one(h, pid):
    h.send_json(200, svc.get_mine(h.uid, pid))


@_safe
def h_upload(h, pid):
    h.send_json(200, svc.upload_receipt(h.uid, pid, _upload(h, svc.MAX_RECEIPT)))


@_safe
def h_cancel(h, pid):
    h.send_json(200, svc.cancel(h.uid, pid))


@_safe
def h_receipt(h, pid):
    h.send_file(svc.receipt_for(h.user, pid), "image/jpeg")


# ---- the owner
def h_admin_list(h):
    h.send_json(200, svc.list_all(str(h.q.get("status") or "review")))


def h_admin_setup(h):
    h.send_json(200, {"settings": svc.settings(), "packages": [svc.package_view(p, svc.settings()["rate"]) for p in svc.packages()]})


def h_admin_setup_put(h):
    d = h.body_json()
    if "settings" in d:
        svc.set_settings(d["settings"] or {})
    if "packages" in d:
        svc.set_packages(d["packages"])
    h_admin_setup(h)


def h_admin_qr(h):
    svc.set_qr(_upload(h, svc.MAX_QR))
    h_admin_setup(h)


def h_admin_qr_delete(h):
    svc.clear_qr()
    h_admin_setup(h)


@_safe
def h_admin_decide(h, pid):
    d = h.body_json()
    h.send_json(200, svc.decide(h.uid, pid, bool(d.get("approve")), str(d.get("note") or "")))


@_safe
def h_admin_reverse(h, pid):
    h.send_json(200, svc.reverse(h.uid, pid, str(h.body_json().get("note") or "")))


OWNER_ONLY.update({h_admin_list, h_admin_setup, h_admin_setup_put, h_admin_qr, h_admin_qr_delete, h_admin_decide, h_admin_reverse})
ROUTES = [
    (r"/api/payments/store", "GET", h_store),
    (r"/api/payments/qr", "GET", h_qr),
    (r"/api/payments", "POST", h_create),
    (r"/api/payments/([0-9a-f]{24})", "GET", h_one),
    (r"/api/payments/([0-9a-f]{24})/receipt", "POST", h_upload),
    (r"/api/payments/([0-9a-f]{24})/receipt", "GET", h_receipt),
    (r"/api/payments/([0-9a-f]{24})/cancel", "POST", h_cancel),
    (r"/api/admin/payments", "GET", h_admin_list),
    (r"/api/admin/payments/setup", "GET", h_admin_setup),
    (r"/api/admin/payments/setup", "PUT", h_admin_setup_put),
    (r"/api/admin/payments/qr", "POST", h_admin_qr),
    (r"/api/admin/payments/qr", "DELETE", h_admin_qr_delete),
    (r"/api/admin/payments/([0-9a-f]{24})/decide", "POST", h_admin_decide),
    (r"/api/admin/payments/([0-9a-f]{24})/reverse", "POST", h_admin_reverse),
]
bp = Blueprint("payments", __name__)
register(bp, ROUTES)
