"""Service (the business logic): members buy tokens with a NayaPay QR code; the owner approves every payment.

The flow
  1. The member picks a package (tokens, optional bonus tokens, a price in dollars and in rupees) and an ORDER is made with the prices as they were that moment.
  2. They pay the exact rupees with the owner's QR code and upload the receipt screenshot.
  3. The studio READS the receipt with AI and CHECKS it in code: amount, receiver, status, date, a transaction number never used before, a picture never used before.
     Nothing is decided by the AI. A receipt that is an exact repeat of an approved payment is rejected at once; everything else waits for the owner.
  4. The owner sees the picture next to what was read and the checks, and approves or rejects. Approving adds the tokens ONCE (written in the token history).
Prices: dollars are the real price (one token is about $0.03); rupees are dollars x the owner's "Rs per $1", rounded to the nearest Rs 10.
Whop (later) will be a second `method` that feeds the same orders: its confirmation replaces steps 2-3.
"""
import hashlib
import io
import re
import threading
from datetime import timedelta
from pathlib import Path
from typing import Dict, List, Optional

from app.config import STATE_DIR
from app.models import PaymentOrder, System, User, now, oid
from app.services import token_service as tokens

DOC = "payments"
RECEIPT_DIR = STATE_DIR / "receipts"
MAX_RECEIPT = 8 * 1024 * 1024
MAX_QR = 4 * 1024 * 1024
OPEN = ("awaiting_receipt", "checking", "review")
DEFAULTS = {"rate": 280.0, "valid_hours": 24, "max_open": 3, "max_attempts": 3, "expiry_days": 60, "payee_name": "", "payee_id": "", "instructions": ""}
DEFAULT_PACKAGES = [{"id": "starter", "name": "Starter", "tokens": 100, "bonus": 0, "usd": 3.0, "on": True},
                    {"id": "basic", "name": "Basic", "tokens": 350, "bonus": 25, "usd": 10.5, "on": True},
                    {"id": "pro", "name": "Pro", "tokens": 1000, "bonus": 100, "usd": 30.0, "on": True}]
EDITORS = ("photoshop", "canva", "gimp", "picsart", "snapseed", "lightroom", "pixlr", "photopea", "paint.net", "fotor", "picsay", "pixelmator", "affinity")
STATUS_WORDS = {"awaiting_receipt": "Pay with the QR code, then upload your receipt.", "checking": "Reading your receipt…", "review": "Your receipt is waiting for the owner to confirm it.",
                "approved": "Paid. The tokens were added to your account.", "rejected": "Not accepted.", "cancelled": "Cancelled.", "expired": "Not paid in time.", "reversed": "The tokens were taken back."}


def _doc() -> Dict:
    return System.find_one(id=DOC) or {}


def _iso(dt) -> Optional[str]:
    return dt.replace(tzinfo=None).isoformat() + "Z" if dt else None


# ------------------------------------------------------------------ owner settings and packages
def settings() -> Dict:
    d, s = _doc(), dict(DEFAULTS)
    for k, v in DEFAULTS.items():
        if k in d and d[k] not in (None, ""):
            s[k] = type(v)(d[k]) if not isinstance(v, str) else str(d[k])
    s["has_qr"] = bool(d.get("qr_file")) and (STATE_DIR / str(d.get("qr_file"))).is_file()
    s["qr_version"] = int(d.get("qr_version") or 0)
    return s


def set_settings(data: Dict) -> Dict:
    upd = {}
    rules = {"rate": (float, 1, 100000), "valid_hours": (int, 1, 720), "max_open": (int, 1, 20), "max_attempts": (int, 1, 10), "expiry_days": (int, 0, 3650)}
    for k, (typ, lo, hi) in rules.items():
        if k in data and data[k] not in (None, ""):
            try:
                v = typ(data[k])
            except (TypeError, ValueError):
                raise ValueError(f"{k} must be a number")
            if not lo <= v <= hi:
                raise ValueError(f"{k} must be from {lo} to {hi}")
            upd[k] = round(v, 2) if typ is float else v
    for k, n in (("payee_name", 80), ("payee_id", 60), ("instructions", 600)):
        if k in data:
            upd[k] = " ".join(str(data[k] or "").split())[:n]
    if upd:
        System.set_fields(DOC, upd, upsert=True)
    return settings()


def packages(only_on: bool = False) -> List[Dict]:
    saved = _doc().get("packages")
    rows = saved if isinstance(saved, list) else DEFAULT_PACKAGES
    return [p for p in rows if p.get("on")] if only_on else list(rows)


def set_packages(rows: List[Dict]) -> List[Dict]:
    if not isinstance(rows, list) or len(rows) > 12:
        raise ValueError("Send up to 12 packages.")
    out, seen = [], set()
    for i, r in enumerate(rows):
        name = " ".join(str((r or {}).get("name") or "").split())[:40]
        if not name:
            raise ValueError(f"Package {i + 1} needs a name.")
        try:
            t, b, usd = int(r.get("tokens")), int(r.get("bonus") or 0), round(float(r.get("usd")), 2)
        except (TypeError, ValueError):
            raise ValueError(f"'{name}': tokens, bonus and the price must be numbers.")
        if not 1 <= t <= 1_000_000 or not 0 <= b <= 1_000_000:
            raise ValueError(f"'{name}': tokens must be 1 to 1,000,000 and the bonus 0 to 1,000,000.")
        if not 0.5 <= usd <= 10000:
            raise ValueError(f"'{name}': the price must be from $0.50 to $10,000.")
        pid = str(r.get("id") or "")
        if not re.fullmatch(r"[a-z0-9]{3,12}", pid) or pid in seen:
            pid = "p" + hashlib.sha1(f"{name}{i}{now().timestamp()}".encode()).hexdigest()[:8]
        seen.add(pid)
        out.append({"id": pid, "name": name, "tokens": t, "bonus": b, "usd": usd, "on": bool(r.get("on", True))})
    System.set_fields(DOC, {"packages": out}, upsert=True)
    return out


def rs_of(usd: float, rate: float) -> int:
    return max(10, int(round(float(usd) * float(rate) / 10.0)) * 10)


def package_view(p: Dict, rate: float) -> Dict:
    total = int(p["tokens"]) + int(p.get("bonus") or 0)
    return {"id": p["id"], "name": p["name"], "tokens": int(p["tokens"]), "bonus": int(p.get("bonus") or 0), "total": total, "bonus_pct": round(100.0 * int(p.get("bonus") or 0) / int(p["tokens"])),
            "usd": float(p["usd"]), "rs": rs_of(p["usd"], rate), "usd_per_token": round(float(p["usd"]) / total, 4), "on": bool(p.get("on"))}


def set_qr(data: bytes) -> Dict:
    from PIL import Image
    if not 0 < len(data) <= MAX_QR:
        raise ValueError("The QR picture must be smaller than 4 MB.")
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:
        raise ValueError("That file is not a picture. Upload the QR code as a PNG or JPG.")
    img = img.convert("RGB")
    if max(img.size) > 1600:
        img.thumbnail((1600, 1600), Image.LANCZOS)
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    img.save(STATE_DIR / "payment_qr.png", "PNG")
    System.set_fields(DOC, {"qr_file": "payment_qr.png", "qr_version": int(now().timestamp())}, upsert=True)
    return settings()


def qr_path() -> Optional[Path]:
    p = STATE_DIR / str(_doc().get("qr_file") or "")
    return p if p.is_file() else None


def clear_qr() -> Dict:
    p = qr_path()
    if p:
        p.unlink(missing_ok=True)
    System.set_fields(DOC, {"qr_file": ""}, upsert=True)
    return settings()


def ready() -> str:
    """'' when members can buy, else the reason in plain words."""
    s = settings()
    if not s["has_qr"]:
        return "Buying tokens is not open yet: the owner has not added a payment QR code."
    if not (s["payee_name"] or s["payee_id"]):
        return "Buying tokens is not open yet: the owner has not said who receives the money."
    if not packages(True):
        return "There is no package to buy right now."
    return ""


# ------------------------------------------------------------------ orders
def _expire() -> None:
    PaymentOrder.objects(status="awaiting_receipt", created_at__lt=now() - timedelta(hours=48)).update(set__status="expired")


def view(o: Dict, owner: bool = False) -> Dict:
    st = o.get("status")
    out = {"id": str(o["_id"]), "code": o.get("code"), "status": st, "status_text": STATUS_WORDS.get(st, st), "package": o.get("package_name"), "tokens": int(o.get("tokens") or 0), "bonus": int(o.get("bonus") or 0),
           "total": int(o.get("tokens") or 0) + int(o.get("bonus") or 0), "usd": float(o.get("usd") or 0), "rs": int(o.get("rs") or 0), "note": o.get("note") or "", "attempts": int(o.get("attempts") or 0),
           "created_at": _iso(o.get("created_at")), "decided_at": _iso(o.get("decided_at")), "has_receipt": bool(o.get("receipt_hash")), "method": o.get("method") or "nayapay_qr"}
    s = settings()
    out["can_upload"] = st in ("awaiting_receipt", "rejected") and not o.get("final") and out["attempts"] < s["max_attempts"]
    out["can_cancel"] = st in ("awaiting_receipt", "rejected")
    if st == "rejected":
        out["status_text"] = "Not accepted." + (" You can upload a better receipt." if out["can_upload"] else " Make a new order to try again.")
    if owner:
        out.update(ocr=o.get("ocr") or {}, checks=o.get("checks") or [], txn_id=o.get("txn_id") or "", rate=float(o.get("rate") or 0), uploaded_at=_iso(o.get("uploaded_at")), final=bool(o.get("final")))
    return out


def store(uid) -> Dict:
    s = settings()
    why = ready()
    u = User.find_one(id=oid(str(uid))) or {}
    _expire()
    mine = PaymentOrder.find_all(user_id=str(uid), order=("-created_at",), limit=30)
    return {"ready": not why, "why": why, "owner": u.get("role") == "owner", "balance": tokens.balance(uid), "rate": s["rate"], "valid_hours": s["valid_hours"], "max_attempts": s["max_attempts"], "payee_name": s["payee_name"], "payee_id": s["payee_id"],
            "expiry": __import__("app.services.token_lots", fromlist=["x"]).summary(uid, tokens.balance(uid)), "instructions": s["instructions"], "expiry_days": s["expiry_days"], "qr_version": s["qr_version"], "packages": [package_view(p, s["rate"]) for p in packages(True)], "orders": [view(o) for o in mine]}


def create(uid, package_id: str) -> Dict:
    u = User.find_one(id=oid(str(uid))) or {}
    if u.get("role") == "owner":
        raise ValueError("The owner is never charged, so there is nothing to buy.")
    why = ready()
    if why:
        raise ValueError(why)
    s = settings()
    p = next((x for x in packages(True) if x["id"] == str(package_id)), None)
    if not p:
        raise ValueError("That package is not on sale.")
    _expire()
    if PaymentOrder.total(user_id=str(uid), status__in=list(OPEN)) >= s["max_open"]:
        raise ValueError(f"You already have {s['max_open']} unfinished orders. Finish or cancel one first.")
    o = PaymentOrder(user_id=str(uid), package_id=p["id"], package_name=p["name"], tokens=int(p["tokens"]), bonus=int(p.get("bonus") or 0), usd=float(p["usd"]), rate=s["rate"], rs=rs_of(p["usd"], s["rate"]),
                     status="awaiting_receipt", created_at=now()).save()
    PaymentOrder.objects(id=o.id).update_one(set__code="CS-" + str(o.id)[-6:].upper())
    return view(PaymentOrder.find_one(id=o.id))


def _mine(uid, oid_: str) -> Dict:
    o = PaymentOrder.find_one(id=oid(oid_), user_id=str(uid))
    if not o:
        raise LookupError("order")
    return o


def get_mine(uid, oid_: str) -> Dict:
    return view(_mine(uid, oid_))


def cancel(uid, oid_: str) -> Dict:
    o = _mine(uid, oid_)
    if o["status"] not in ("awaiting_receipt", "rejected"):
        raise ValueError("This order cannot be cancelled now.")
    PaymentOrder.objects(id=o["_id"], status=o["status"]).update_one(set__status="cancelled", set__decided_at=now())
    return view(PaymentOrder.find_one(id=o["_id"]))


def receipt_path(o_id) -> Path:
    return RECEIPT_DIR / f"{o_id}.jpg"


def receipt_for(user: Dict, oid_: str) -> Path:
    """The receipt picture of an order: its member or the owner only."""
    o = PaymentOrder.find_one(id=oid(oid_))
    if not o or (user.get("role") != "owner" and o.get("user_id") != str(user["_id"])):
        raise LookupError("order")
    p = receipt_path(o["_id"])
    if not p.is_file():
        raise LookupError("receipt")
    return p


# ------------------------------------------------------------------ uploading a receipt
def _open_image(data: bytes):
    from PIL import Image
    if not 0 < len(data) <= MAX_RECEIPT:
        raise ValueError("The receipt picture must be smaller than 8 MB.")
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        if img.size[0] * img.size[1] > 40_000_000:
            raise ValueError("That picture is too large.")
        info = " ".join(str(v) for v in [img.info.get("Software"), (img.getexif() or {}).get(305)] if v).lower()
        img.load()
    except ValueError:
        raise
    except Exception:
        raise ValueError("That file is not a picture. Upload a screenshot of the receipt (JPG, PNG or WEBP).")
    if fmt not in ("JPEG", "PNG", "WEBP"):
        raise ValueError("Upload the receipt as a JPG, PNG or WEBP screenshot.")
    return img, [e for e in EDITORS if e in info]


def upload_receipt(uid, oid_: str, data: bytes) -> Dict:
    """Keep the picture, then read and check it in the background. The order shows 'checking' until that is done."""
    o = _mine(uid, oid_)
    v = view(o)
    if not v["can_upload"]:
        raise ValueError("A receipt cannot be uploaded for this order now." if o["status"] not in ("awaiting_receipt", "rejected") else "You have used all your tries for this order. Make a new order.")
    from PIL import Image
    img, editors = _open_image(data)
    digest = hashlib.sha256(data).hexdigest()
    img = img.convert("RGB")
    if max(img.size) > 1600:
        img.thumbnail((1600, 1600), Image.LANCZOS)
    RECEIPT_DIR.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    receipt_path(o["_id"]).write_bytes(buf.getvalue())
    got = PaymentOrder.objects(id=o["_id"], status=o["status"]).modify(set__status="checking", set__receipt_hash=digest, set__uploaded_at=now(), inc__attempts=1, set__note="", set__ocr={}, set__checks=[], set__txn_id="", new=True)
    if not got:
        raise ValueError("This order changed. Reload the page.")
    threading.Thread(target=check_order, args=(str(o["_id"]), buf.getvalue(), editors), daemon=True).start()
    return view(PaymentOrder.find_one(id=o["_id"]))


# ------------------------------------------------------------------ the checks (code, not AI)
def _chk(cid: str, label: str, state: str, detail: str) -> Dict:
    return {"id": cid, "label": label, "state": state, "detail": detail}


def _id_match(cfg: str, shown: str) -> bool:
    """Is the account number on the receipt the owner's? Receipts often hide the middle (0300*****67): the visible start and end must fit the owner's number."""
    cfg = re.sub(r"[^a-z0-9]", "", (cfg or "").lower())
    if len(cfg) < 4 or not shown:
        return False
    if re.search(r"[*•●]", shown):
        parts = re.split(r"[*•●]+", shown.lower())
        head, tail = re.sub(r"[^a-z0-9]", "", parts[0]), re.sub(r"[^a-z0-9]", "", parts[-1])
        return len(head) + len(tail) >= 4 and cfg.startswith(head) and cfg.endswith(tail) and len(head) + len(tail) <= len(cfg)
    seen = re.sub(r"[^a-z0-9]", "", shown.lower())
    return len(seen) >= 4 and cfg[-4:] in seen


def _words(s: str) -> List[str]:
    return [w for w in re.findall(r"[a-z0-9]+", (s or "").lower()) if len(w) >= 2]


def run_checks(o: Dict, ocr: Dict, s: Dict, editors: List[str]) -> Dict:
    """Every check for one order. Returns {checks, txn_id, repeat} where repeat is a reason when the receipt was already used by an approved payment."""
    out, repeat = [], ""
    me = o["_id"]
    # 1 - could it be read
    if ocr.get("is_receipt") and ocr.get("legible", 0) >= 0.5:
        out.append(_chk("read", "Looks like a payment receipt", "ok", f"{(ocr.get('app') or 'app').title()}, readable"))
    else:
        out.append(_chk("read", "Looks like a payment receipt", "bad", "It does not look like a clear payment receipt." if not ocr.get("is_receipt") else "It is hard to read."))
    # 2 - amount
    amt, want = ocr.get("amount"), int(o.get("rs") or 0)
    if amt is None:
        out.append(_chk("amount", "Amount is right", "bad", f"No amount was read. Should be Rs {want:,}."))
    elif abs(amt - want) < 0.5:
        out.append(_chk("amount", "Amount is right", "ok", f"Rs {amt:,.0f}"))
    elif amt > want:
        out.append(_chk("amount", "Amount is right", "warn", f"Paid Rs {amt:,.0f}, asked Rs {want:,}: more than needed."))
    else:
        out.append(_chk("amount", "Amount is right", "bad", f"Paid Rs {amt:,.0f}, asked Rs {want:,}: too little."))
    # 3 - receiver
    name_ok = id_ok = False
    pw, pid = _words(s["payee_name"]), re.sub(r"[^a-z0-9]", "", (s["payee_id"] or "").lower())
    rw = set(_words(ocr.get("receiver_name")))
    if pw:
        hit = sum(1 for w in pw if w in rw)
        name_ok = hit >= min(2, len(pw))
    id_ok = _id_match(s["payee_id"], ocr.get("receiver_id") or "")
    shown = " · ".join(x for x in (ocr.get("receiver_name"), ocr.get("receiver_id")) if x) or "nothing was read"
    if not (pw or pid):
        out.append(_chk("receiver", "Sent to your account", "warn", f"Set your name or ID in Packages and payment setup so this can be checked. Receipt shows: {shown}"))
    elif name_ok or id_ok:
        out.append(_chk("receiver", "Sent to your account", "ok", shown))
    else:
        out.append(_chk("receiver", "Sent to your account", "bad", f"Receipt shows: {shown}"))
    # 4 - status
    st = ocr.get("status")
    out.append(_chk("status", "Receipt says it went through", "ok" if st == "successful" else "bad" if st in ("failed", "pending") else "warn",
                    {"successful": "Successful", "failed": "The receipt says FAILED", "pending": "The receipt says it is still pending"}.get(st, "The receipt does not say")))
    # 5 - date
    paid = None
    try:
        from app.engine.receipt_reader import parse_time
        paid = parse_time(ocr.get("date_time"))
    except Exception:
        pass
    created = o["created_at"]
    if paid is None:
        out.append(_chk("date", "Paid after ordering, in time", "warn", "No date and time could be read."))
    elif paid < created - timedelta(minutes=10):
        out.append(_chk("date", "Paid after ordering, in time", "bad", f"Paid {ocr['date_time']} (Pakistan time), before this order was made."))
    elif paid > created + timedelta(hours=s["valid_hours"]):
        out.append(_chk("date", "Paid after ordering, in time", "bad", f"Paid {ocr['date_time']} (Pakistan time): more than {s['valid_hours']} hours after the order."))
    else:
        out.append(_chk("date", "Paid after ordering, in time", "ok", f"{ocr['date_time']} (Pakistan time)"))
    # 6 - transaction number
    txn = ocr.get("txn_id") or ""
    if not txn:
        out.append(_chk("txn", "Transaction number is new", "bad", "No transaction number was read."))
    else:
        used = [x for x in PaymentOrder.find_all(txn_id=txn, limit=6) if x["_id"] != me and x.get("status") not in ("cancelled", "expired", "rejected")]
        done = [x for x in used if x.get("status") in ("approved", "reversed")]
        if done:
            repeat = f"The transaction number {ocr.get('txn_shown') or txn} was already used for order {done[0].get('code')}."
            out.append(_chk("txn", "Transaction number is new", "bad", repeat))
        elif used:
            out.append(_chk("txn", "Transaction number is new", "bad", f"The same number is on another order waiting ({used[0].get('code')})."))
        else:
            out.append(_chk("txn", "Transaction number is new", "ok", ocr.get("txn_shown") or txn))
    # 7 - picture
    same = [x for x in PaymentOrder.find_all(receipt_hash=o.get("receipt_hash"), limit=6) if x["_id"] != me and x.get("status") not in ("cancelled", "expired", "rejected")]
    if same:
        if any(x.get("status") in ("approved", "reversed") for x in same) and not repeat:
            repeat = "This exact picture was already used for another payment."
        out.append(_chk("picture", "Picture was not used before", "bad", f"Same picture as order {same[0].get('code')}."))
    else:
        out.append(_chk("picture", "Picture was not used before", "ok", "New picture"))
    # 8 - signs of editing (a hint only)
    signs = list(ocr.get("edited_signs") or []) + [f"made or saved with {e.title()}" for e in editors]
    if signs:
        out.append(_chk("edit", "No sign of editing", "warn", "; ".join(signs)))
    return {"checks": out, "txn_id": txn, "repeat": repeat}


def check_order(order_id: str, jpeg: bytes, editors: List[str]) -> None:
    """Read the receipt and run the checks, then hand the order to the owner. Never raises."""
    try:
        o = PaymentOrder.find_one(id=oid(order_id))
        if not o or o["status"] != "checking":
            return
        s = settings()
        ocr, read_err = {}, ""
        try:
            from app.engine import receipt_reader
            ocr = receipt_reader.read(jpeg)
        except Exception as e:
            read_err = str(e)[:140]
        if read_err:
            res = {"checks": [_chk("read", "Receipt was read by the AI", "warn", f"The AI could not read it ({read_err}). Please read the picture yourself.")], "txn_id": "", "repeat": ""}
            if editors:
                res["checks"].append(_chk("edit", "No sign of editing", "warn", "; ".join(f"made or saved with {e.title()}" for e in editors)))
        else:
            res = run_checks(o, ocr, s, editors)
        if res["repeat"]:
            PaymentOrder.objects(id=o["_id"], status="checking").update_one(set__status="rejected", set__final=True, set__ocr=ocr, set__checks=res["checks"], set__txn_id=res["txn_id"],
                                                                            set__note="This receipt was already used for another payment.", set__decided_at=now(), set__decided_by="studio")
            _tell_member(o["user_id"], "Your receipt was not accepted", "This receipt was already used for another payment. Make a new order and pay again.", "warn")
            return
        PaymentOrder.objects(id=o["_id"], status="checking").update_one(set__status="review", set__ocr=ocr, set__checks=res["checks"], set__txn_id=res["txn_id"])
        try:
            from app.services import notification_service as notes
            u = User.find_one(id=oid(o["user_id"])) or {}
            bad = sum(1 for c in res["checks"] if c["state"] == "bad")
            notes.notify_owner("payment", f"A payment is waiting: {u.get('name') or u.get('email') or 'a member'}", f"{o.get('package_name')} · ${o.get('usd'):.2f} · Rs {o.get('rs'):,}. " + (f"{bad} check{'s' if bad != 1 else ''} failed." if bad else "All checks passed."),
                               "#/payments", "warn" if bad else "info", key=f"pay-{o['_id']}-{o.get('attempts')}")
        except Exception:
            pass
    except Exception as e:                                           # a receipt must never get stuck: the owner can always read it
        print(f"[payments] check failed: {e}", flush=True)
        try:
            PaymentOrder.objects(id=oid(order_id), status="checking").update_one(set__status="review", set__checks=[_chk("read", "Receipt was checked", "warn", "The automatic check failed. Please read the picture yourself.")])
        except Exception:
            pass


def purge_receipts(days: int = 90) -> int:
    """Delete the receipt PICTURES of finished orders older than `days`. The order stays (with its transaction number and picture fingerprint), so a receipt can never be reused."""
    n = 0
    for o in PaymentOrder.find_all(created_at__lt=now() - timedelta(days=days), status__nin=list(OPEN), only=("_id",)):
        p = receipt_path(o["_id"])
        if p.is_file():
            p.unlink(missing_ok=True)
            n += 1
    return n


def _tell_member(uid: str, title: str, body: str, level: str) -> None:
    try:
        from app.services import notification_service as notes
        notes.notify(uid, "payment", title, body, "#/buy", level)
    except Exception:
        pass


# ------------------------------------------------------------------ the owner
def list_all(status: str = "") -> Dict:
    _expire()
    q = {}
    if status == "review":
        q["status__in"] = ["review", "checking"]
    elif status == "answered":
        q["status__in"] = ["approved", "rejected", "reversed", "cancelled", "expired"]
    elif status == "open":
        q["status"] = "awaiting_receipt"
    rows = PaymentOrder.find_all(order=("created_at",) if status == "review" else ("-created_at",), limit=100, **q)
    users = {str(u["_id"]): u for u in User.find_all(id__in=[oid(x) for x in {r.get("user_id") for r in rows} if x])}
    out = []
    for r in rows:
        u = users.get(r.get("user_id")) or {}
        out.append({**view(r, True), "member": u.get("name") or u.get("email") or "(deleted)", "email": u.get("email", "")})
    return {"orders": out, "waiting": PaymentOrder.total(status__in=["review", "checking"]), "unpaid": PaymentOrder.total(status="awaiting_receipt")}


def decide(owner_uid, oid_: str, approve: bool, note: str = "") -> Dict:
    note = " ".join(str(note or "").split())[:500]
    cur = PaymentOrder.find_one(id=oid(oid_))
    if not cur:
        raise LookupError("order")
    if cur["status"] not in ("review", "checking") and not (cur["status"] == "rejected" and approve and not cur.get("final")):
        raise ValueError("This payment was already answered.")
    if not approve and len(note) < 3:
        raise ValueError("Write a short reason when you reject, so the member understands.")
    frm = cur["status"]
    got = PaymentOrder.objects(id=cur["_id"], status=frm).modify(set__status="approved" if approve else "rejected", set__note=note, set__decided_at=now(), set__decided_by=str(owner_uid), new=True)
    if not got:
        raise ValueError("This payment was already answered.")
    total = int(cur.get("tokens") or 0) + int(cur.get("bonus") or 0)
    if approve:
        try:
            tokens.adjust(cur["user_id"], total, f"Bought {cur.get('package_name')} ({cur.get('code')})", str(cur["_id"]), lots=False)
            from app.services import token_lots
            token_lots.grant(cur["user_id"], total, str(cur["_id"]), cur.get("code") or "", settings()["expiry_days"])      # purchased tokens expire (Packages -> setup)
        except Exception as e:                                       # the tokens could not be added: the order waits again, nothing is lost
            PaymentOrder.objects(id=cur["_id"]).update_one(set__status=frm, unset__decided_at=True)
            raise ValueError(f"The tokens could not be added ({str(e)[:80]}). The payment is still waiting.")
        _tell_member(cur["user_id"], f"Payment confirmed: {total:,} tokens added", f"{cur.get('package_name')}{' (' + str(cur['bonus']) + ' bonus)' if cur.get('bonus') else ''}. Thank you!{' ' + note if note else ''}", "success")
    else:
        _tell_member(cur["user_id"], "Your payment was not accepted", f"{cur.get('code')}: {note} You can upload a better receipt from Buy tokens.", "warn")
    return view(PaymentOrder.find_one(id=cur["_id"]), True)


def reverse(owner_uid, oid_: str, note: str = "") -> Dict:
    """Take the tokens of an approved payment back (for example the money never arrived). Takes what the member still has, up to what was added."""
    cur = PaymentOrder.find_one(id=oid(oid_))
    if not cur:
        raise LookupError("order")
    note = " ".join(str(note or "").split())[:500]
    if len(note) < 3:
        raise ValueError("Write why you take the tokens back.")
    got = PaymentOrder.objects(id=cur["_id"], status="approved").modify(set__status="reversed", set__note=note, set__decided_at=now(), set__decided_by=str(owner_uid), new=True)
    if not got:
        raise ValueError("Only an approved payment can be taken back.")
    total = int(cur.get("tokens") or 0) + int(cur.get("bonus") or 0)
    take = min(total, tokens.balance(cur["user_id"]))
    if take > 0:
        tokens.adjust(cur["user_id"], -take, f"Payment taken back ({cur.get('code')})", str(cur["_id"]), lots=False)
        from app.services import token_lots
        token_lots.consume(cur["user_id"], take, prefer_order=str(cur["_id"]))
    _tell_member(cur["user_id"], "A payment was taken back", f"{cur.get('code')}: {note}", "warn")
    return {**view(PaymentOrder.find_one(id=cur["_id"]), True), "taken": take, "short": total - take}
