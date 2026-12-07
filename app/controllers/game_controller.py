"""Controller (the C of MVC): game endpoints."""
import re

from flask import Blueprint

from app.http import register
import threading

from app.models import Clip, Game, System, Video, now
from app.http import rate_ok


def _game_fields(d: dict, partial: bool = False, uid=None) -> dict:
    """Validate/clean a game form. Raises ValueError with a message the dashboard can show."""
    out = {}
    if not partial:  # new game: blank fields mean "fill in automatically"
        d = {k: v for k, v in d.items() if v not in ("", None, [])}
    if "name" in d or not partial:
        name = str(d.get("name", "")).strip()
        if not 1 <= len(name) <= 60:
            raise ValueError("Game name is required (max 60 characters).")
        out["name"] = name
    if "kind" in d or not partial:
        from app.engine import subject
        k = str(d.get("kind") or "game").strip()
        if not subject.type_exists(k, uid):
            raise ValueError("That type does not exist. Choose another or add it first.")
        out["kind"] = k
    if "twitch_category" in d:
        out["twitch_category"] = "\n".join(l.strip() for l in str(d["twitch_category"]).splitlines() if l.strip())[:400]
    if "youtube_query" in d:
        out["youtube_query"] = "\n".join(l.strip() for l in str(d["youtube_query"]).splitlines() if l.strip())[:800]
    if "hashtags" in d:
        raw = d["hashtags"] if isinstance(d["hashtags"], list) else re.split(r"[,\s]+", str(d["hashtags"]))
        out["hashtags"] = [t for t in (re.sub(r"[^A-Za-z0-9_]", "", str(x)) for x in raw) if t][:10]
    if "thumb_label" in d:
        out["thumb_label"] = str(d["thumb_label"]).strip()[:20]
    if "notes" in d:
        from app.engine import subject
        out["notes"] = subject.clean_notes(d["notes"])
    if "enabled" in d:
        out["enabled"] = bool(d["enabled"])
    if not partial:  # sensible defaults for a new game: what its type starts with, else a plain default
        from app.engine import subject
        topic = not subject.get_type(out.get("kind"))["twitch"]
        if not topic:                                  # a type without Twitch categories (a topic): no category means Twitch is skipped
            out.setdefault("twitch_category", out["name"])
        st_searches, st_tags = subject.starter(out["name"], out.get("kind"), uid)
        out.setdefault("youtube_query", st_searches or (f"{out['name']} best moments" if topic else f"{out['name']} gameplay highlights"))
        out.setdefault("hashtags", st_tags or ([re.sub(r"[^A-Za-z0-9]", "", out["name"])] if re.sub(r"[^A-Za-z0-9]", "", out["name"]) else []))
        out.setdefault("thumb_label", out["name"].upper()[:20])
        out.setdefault("enabled", True)
    return out


def h_games(h):
    games = Game.list_for(h.uid)
    for g in games:
        g["videos"] = Video.total(game_id=g["id"], user_id=h.uid)
        g["clips"] = Clip.total(game_id=g["id"], user_id=h.uid)
    h.send_json(200, games)


def h_game_create(h):
    if Game.total(user_id=h.uid) >= (200 if h.is_owner() else 12):
        raise ValueError("You have reached the limit for games.")
    h.send_json(201, Game.create_for(_game_fields(h.body_json(), uid=h.uid), h.uid))


def h_game_patch(h, gid):
    g = Game.update_for(gid, _game_fields(h.body_json(), partial=True, uid=h.uid) or {"enabled": True}, h.uid)
    h.send_json(200 if g else 404, g or {"error": "not found"})


def h_game_delete(h, gid):
    if not Game.get_for(gid, h.uid):
        return h.send_json(404, {"error": "not found"})
    Game.delete_for(gid, h.uid)  # existing videos/clips keep their game name; nothing else is deleted
    h.send_json(200, {"ok": True})


def h_game_test(h, gid):
    """Check that this game's Twitch category and YouTube search return something."""
    from app.engine import discovery
    g = Game.get_for(gid, h.uid)
    if not g:
        return h.send_json(404, {"error": "not found"})
    t_ok, t_msg = discovery.twitch_check(g.get("twitch_category", ""))
    y_ok, y_msg = discovery.youtube_check(g.get("youtube_query", ""))
    h.send_json(200, {"twitch": {"ok": t_ok, "message": t_msg}, "youtube": {"ok": y_ok, "message": y_msg}})


def _job_doc(jid: str) -> str:
    return f"gamefill:{jid}"


def _fill_run(jid: str, uid: str, name: str) -> None:
    """Research one game in the background; the page asks for the answer every few seconds (the web research can take a minute)."""
    try:
        from app.engine import game_ai
        from app.engine import subject
        res = game_ai.fill(name, subject.types_for(uid))
        from app.services import token_service as tokens
        tokens.charge_action(uid, "game_fill", ref=jid)                  # a fill that worked is paid for (0.1 token); a failed one is free
        System.set_fields(_job_doc(jid), {"status": "done", "result": res}, upsert=True)
    except Exception as e:
        System.set_fields(_job_doc(jid), {"status": "error", "error": (str(e) if isinstance(e, RuntimeError) else f"{type(e).__name__}: {str(e)}")[:300]}, upsert=True)


def h_game_ai_start(h):
    name = str(h.body_json().get("name") or "").strip()
    if len(name) < 2:
        raise ValueError("Type the name of the category first.")
    if not rate_ok(f"gamefill:{h.uid}", 8, 600):
        raise ValueError("Slow down: you can fill in 8 categories with AI every 10 minutes.")
    from app.services import token_service as tokens
    why = tokens.small_shortfall(h.uid, "game_fill")
    if why:
        raise ValueError(why)
    import secrets
    jid = secrets.token_hex(10)
    System.set_fields(_job_doc(jid), {"user_id": h.uid, "status": "running", "t": now().timestamp()}, upsert=True)
    threading.Thread(target=_fill_run, args=(jid, h.uid, name), daemon=True).start()
    h.send_json(202, {"id": jid})


def h_game_ai_poll(h, jid):
    d = System.find_one(id=_job_doc(jid))
    if not d or d.get("user_id") != h.uid:
        return h.send_json(404, {"error": "not found"})
    h.send_json(200, {"status": d.get("status"), "result": d.get("result"), "error": d.get("error")})


def _type_fields(d: dict) -> dict:
    """Validate and clean a type form (plain words only: it ends up inside AI prompts). Raises ValueError with a message the page can show."""
    from app.engine import subject
    name = subject.clean_tpl(d.get("name"), 30).replace("{name}", "").replace("{type}", "").strip()
    if len(name) < 2:
        raise ValueError("Give the type a name (at least 2 letters), for example Cooking or News.")
    if name.lower() in {t["name"].lower() for t in subject.BUILTIN.values()}:
        raise ValueError("That name is used by a built-in type. Choose another one.")
    about = subject.clean_tpl(d.get("ai_about"), 120)
    art = subject.clean_tpl(d.get("ai_art"), 160)
    if about and "{name}" not in about:
        raise ValueError("The line that describes a category needs {name} in it, for example: a cooking channel about {name}")
    if art and "{name}" not in art:
        raise ValueError("The picture style needs {name} in it, for example: about {name}, bright food photography")
    return {"name": name, "description": subject.clean_tpl(d.get("description"), 200).replace("{name}", "").replace("{type}", "").strip(), "ai_about": about, "ai_art": art,
            "twitch": bool(d.get("twitch")), "searches": subject.clean_searches(d.get("searches")), "hashtags": subject.clean_tags(d.get("hashtags"))}


def h_types(h):
    from app.engine import subject
    out = subject.types_for(h.uid)
    for t in out:                                       # how many of this member's categories use each type
        t["uses"] = Game.total(user_id=h.uid, kind=t["id"]) if t["id"] != "game" else Game.total(user_id=h.uid, kind__in=["game", None, ""])
    h.send_json(200, out)


def h_type_ai(h):
    """'Make with AI' for a type: the AI proposes the wording, searches and hashtags; the member checks them and saves (nothing is saved here)."""
    d = h.body_json()
    name = str(d.get("name") or "").strip()
    if len(name) < 2:
        raise ValueError("Type a name for the type first.")
    if not rate_ok(f"typeai:{h.uid}", 8, 600):
        raise ValueError("Slow down: you can make 8 types with AI every 10 minutes.")
    from app.services import token_service as tokens
    why = tokens.small_shortfall(h.uid, "type_fill")
    if why:
        raise ValueError(why)
    from app.engine import type_ai
    try:
        res = type_ai.make(name, str(d.get("description") or ""))
    except RuntimeError as e:
        raise ValueError(f"The AI could not write it: {str(e)[:200]}")
    tokens.charge_action(h.uid, "type_fill")           # a type that worked is paid for (0.1 token); a failed one is free
    h.send_json(200, res)


def h_type_create(h):
    import secrets as _s
    from app.models import CategoryType
    f = _type_fields(h.body_json())
    from app.engine import subject
    if len(subject.types_for(h.uid)) - len(subject.BUILTIN) >= 20:
        raise ValueError("You can add up to 20 types.")
    if any(t["name"].lower() == f["name"].lower() for t in subject.types_for(h.uid)):
        raise ValueError("You already have a type with that name.")
    tid = (re.sub(r"[^a-z0-9]+", "-", f["name"].lower()).strip("-")[:20] or "type") + "-" + _s.token_hex(3)
    CategoryType(id=tid, user_id=h.uid, created_at=now(), **f).save(force_insert=True)
    h.send_json(201, {**subject.get_type(tid), "uses": 0})


def h_type_patch(h, tid):
    from app.engine import subject
    from app.models import CategoryType
    d = CategoryType.objects(id=tid, user_id=h.uid).first()
    if not d:
        return h.send_json(404, {"error": "That type was not found (the built-in types cannot be changed)."})
    f = _type_fields({**{"name": d.name, "description": d.description, "ai_about": d.ai_about, "ai_art": d.ai_art, "twitch": d.twitch, "searches": d.searches, "hashtags": d.hashtags}, **h.body_json()})
    if any(t["name"].lower() == f["name"].lower() and t["id"] != tid for t in subject.types_for(h.uid)):
        raise ValueError("You already have a type with that name.")
    CategoryType.objects(id=tid).update(**{f"set__{k}": v for k, v in f.items()})
    h.send_json(200, {**subject.get_type(tid), "uses": Game.total(user_id=h.uid, kind=tid)})


def h_type_delete(h, tid):
    from app.models import CategoryType
    if Game.total(user_id=h.uid, kind=tid):
        raise ValueError("Some of your categories use this type. Change their type first.")
    n = CategoryType.objects(id=tid, user_id=h.uid).delete()
    h.send_json(200 if n else 404, {"ok": bool(n)} if n else {"error": "That type was not found."})


ROUTES = [
    (r"/api/category-types", "GET", h_types),
    (r"/api/category-types", "POST", h_type_create),
    (r"/api/category-types/ai", "POST", h_type_ai),
    (r"/api/category-types/([a-z0-9-]{1,40})", "PATCH", h_type_patch),
    (r"/api/category-types/([a-z0-9-]{1,40})", "DELETE", h_type_delete),
    (r"/api/games/ai-fill", "POST", h_game_ai_start),
    (r"/api/games/ai-fill/([0-9a-f]{20})", "GET", h_game_ai_poll),
    (r"/api/games", "GET", h_games),
    (r"/api/games", "POST", h_game_create),
    (r"/api/games/([a-z0-9-]{1,40})", "PATCH", h_game_patch),
    (r"/api/games/([a-z0-9-]{1,40})", "DELETE", h_game_delete),
    (r"/api/games/([a-z0-9-]{1,40})/test", "POST", h_game_test),
]
bp = Blueprint("game", __name__)
register(bp, ROUTES)
