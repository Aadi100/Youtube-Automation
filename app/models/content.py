"""Content: games, clips, videos, jobs and the claims that keep every video unique to one member."""
import re
import time as _t
from datetime import timedelta
from pathlib import Path
from typing import Dict, List, Optional

from mongoengine import BooleanField, DateTimeField, DictField, FloatField, IntField, ListField, StringField
from mongoengine.errors import NotUniqueError

from app.config import TWITCH_GAME_NAME, YOUTUBE_QUERY
from app.models.base import Doc, clean, now, oid, raw, scope, scope_uid


def _sets(fields: Dict) -> Dict:
    return {f"set__{k}": v for k, v in fields.items()}


# ---- games ---------------------------------------------------------------
class CategoryType(Doc):
    """A type a person defined for their categories (besides the built-in Video game and Any other topic): how an AI prompt should describe it and its pictures."""
    id = StringField(primary_key=True)            # slug-xxxxxx
    name = StringField()
    user_id = StringField()
    ai_about = StringField()                      # how a prompt names a category of this type; {name} is the category
    ai_art = StringField()                        # the picture style sentence; {name} is the category
    twitch = BooleanField(default=False)          # does this type have Twitch categories to search?
    created_at = DateTimeField()
    meta = {"collection": "category_types", "indexes": ["user_id"]}


class ChannelPlan(Doc):
    """A faceless channel (beta): one niche and one kind of video, made again and again from a list of approved topics."""
    user_id = StringField()
    name = StringField()
    niche = StringField()                         # any topic, in the owner's words: "space facts", "cooking tips", "scary stories"
    format = StringField(default="facts")         # the main format: facts | story | explainer | tips
    formats = ListField(StringField())            # the formats the calendar rotates through (the main one first)
    days = ListField(IntField())                  # the weekdays a video is planned for (0 = Monday)
    genre = StringField(default="history")        # the story genre that sets the narrator's mood
    tone = StringField(default="friendly")
    style = StringField(default="cartoon3d")      # the picture style of every scene
    voice = StringField(default="")               # a narrator id; empty = chosen from the genre
    language = StringField(default="en")
    seconds = IntField(default=40)
    per_week = IntField(default=2)
    auto_make = BooleanField(default=False)       # make the next approved topic by itself (never for sensitive niches)
    status = StringField(default="active")        # active | paused
    sensitive = StringField(default="")           # why this niche needs a human check (health, money, law, news ...), or empty
    created_at = DateTimeField()
    last_made_at = DateTimeField()
    weekly_budget = IntField(default=0)           # tokens the plan may spend each week (Monday to Sunday); 0 = no limit
    pause_on_bad = BooleanField(default=True)     # stop automatic making when views fall or the channel looks mass-produced
    control = StringField(default="topics")       # careful | topics | auto: how much a person checks (see faceless_checks)
    research = DictField()                        # the last research: summary, themes, and the bank of sourced ideas
    research_state = DictField()                  # {status: running | done | error, error, started}
    meta = {"collection": "channel_plans", "indexes": [("user_id", "-created_at")]}


class PlanTopic(Doc):
    """One video idea of a channel plan and where it stands."""
    plan_id = StringField()
    user_id = StringField()
    title = StringField()
    angle = StringField()
    status = StringField(default="proposed")      # proposed | approved | rejected | making | done | failed
    slot = DateTimeField()                        # the day it is planned for (the calendar)
    series_id = StringField()                     # topics of one series share this
    series_title = StringField()
    part = IntField(default=0)
    parts = IntField(default=0)
    format = StringField()                        # this video's format (the plan's main one when empty)
    hook = StringField()                          # the first line of the video
    thumb_idea = StringField()                    # the words on the thumbnail
    script_title = StringField()                  # the written script, kept while a person has to look at it
    script_text = StringField()
    checks = DictField()                          # the verdict of the checks: ok, reasons, warnings, quality, risk
    sources = ListField(DictField())              # [{url, note}] the pages this topic comes from (research)
    verified = BooleanField(default=False)        # has a source page the AI really opened
    story_id = StringField()                      # the story job that makes it
    error = StringField()
    created_at = DateTimeField()
    made_at = DateTimeField()
    meta = {"collection": "plan_topics", "indexes": [("plan_id", "created_at"), ("user_id", "status")]}


class PlanSpend(Doc):
    """One cost of a channel plan, in tokens at the studio's prices (topic ideas, research, a script check, a video)."""
    plan_id = StringField()
    user_id = StringField()
    t = DateTimeField()
    kind = StringField()                          # topics | research | check | video
    amount = FloatField(default=0)
    ref = StringField()                           # the topic a video line belongs to
    meta = {"collection": "plan_spend", "indexes": [("plan_id", "-t"), ("plan_id", "kind", "ref")]}


class KieJob(Doc):
    """One video made by kie.ai (Video maker, beta): the model, the prompt, kie.ai's task id and where the finished video is."""
    user_id = StringField()
    model = StringField()
    prompt = StringField()
    options = DictField()
    task_id = StringField()
    status = StringField(default="waiting")       # waiting | queuing | generating | success | fail
    video_url = StringField()
    file = StringField()
    error = StringField()
    credits = FloatField()
    asked_at = FloatField(default=0.0)
    created_at = DateTimeField()
    finished_at = DateTimeField()
    meta = {"collection": "kie_jobs", "indexes": [("user_id", "-created_at")]}


class Game(Doc):
    """One doc per category you cover (a video game or any other topic): where to find its clips and how to brand its videos."""
    id = StringField(primary_key=True)            # slug
    name = StringField()
    kind = StringField(default="game")            # game | topic (older categories have none and count as games)
    user_id = StringField()
    enabled = BooleanField(default=True)
    created_at = DateTimeField()
    last_used_at = DateTimeField()
    meta = {"collection": "games", "indexes": ["user_id"]}

    @staticmethod
    def slugify(s: str) -> str:
        return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40] or "game"

    @staticmethod
    def default_data() -> Dict:
        """A neutral fallback game for command-line runs that name no game. The studio itself works from the games each person adds on the Games tab."""
        return {"id": "gaming", "name": "Gaming", "twitch_category": TWITCH_GAME_NAME,
                "youtube_query": YOUTUBE_QUERY, "hashtags": ["Gaming"],
                "thumb_label": "GAMING", "enabled": True}

    @classmethod
    def ensure_default(cls) -> None:
        """Nothing is made up for a new studio: the owner adds the games they cover on the Games tab (a run with no games says so in plain words)."""
        return None

    @classmethod
    def list_for(cls, uid: Optional[str] = None) -> List[Dict]:
        return [clean(raw(g)) for g in cls.objects(**scope(uid)).order_by("created_at")]

    @classmethod
    def get_for(cls, game_id: str, uid: Optional[str] = None) -> Optional[Dict]:
        g = cls.objects(id=game_id, **scope(uid)).first()
        return clean(raw(g)) if g else None

    @classmethod
    def create_for(cls, fields: Dict, uid: Optional[str] = None) -> Dict:
        gid, n = cls.slugify(fields["name"]), 2
        base = gid
        while cls.objects(id=gid).first():   # game ids are unique across all members
            gid, n = f"{base}-{n}"[:40], n + 1
        cls(id=gid, **fields, user_id=scope_uid(uid), created_at=now(), last_used_at=None).save(force_insert=True)
        return cls.get_for(gid, uid)

    @classmethod
    def update_for(cls, game_id: str, fields: Dict, uid: Optional[str] = None) -> Optional[Dict]:
        n = cls.objects(id=game_id, **scope(uid)).update(**_sets(fields))
        return cls.get_for(game_id, uid) if n else None

    @classmethod
    def delete_for(cls, game_id: str, uid: Optional[str] = None) -> bool:
        return cls.objects(id=game_id, **scope(uid)).delete() > 0

    @classmethod
    def resolve(cls, game_id: Optional[str], uid: Optional[str] = None) -> Dict:
        """'auto'/None -> the enabled game used longest ago (round-robin); otherwise that exact game."""
        if game_id and game_id != "auto":
            g = cls.get_for(game_id, uid)
            if not g:
                raise ValueError(f"Game '{game_id}' not found. Add it on the Categories page.")
            return g
        enabled = [g for g in cls.list_for(uid) if g.get("enabled", True)]
        if not enabled:
            raise ValueError("No enabled games. Add or enable one on the Games tab.")
        return min(enabled, key=lambda g: g.get("last_used_at") or "")

    @classmethod
    def touch(cls, game_id: str) -> None:
        cls.objects(id=game_id).update(set__last_used_at=now())


# ---- clips ---------------------------------------------------------------
BANK_DAYS = 4   # a banked moment is used within this many days, then it is dropped (live moments go stale)


class Clip(Doc):
    id = StringField(primary_key=True)            # source clip / moment id
    user_id = StringField()
    status = StringField()                        # downloaded | banked | used | expired | rejected
    game_id = StringField()
    score = FloatField()
    created_at = DateTimeField()
    meta = {"collection": "clips", "indexes": [("user_id", "status"), "-created_at"]}

    @classmethod
    def known_ids(cls, ids: List[str]) -> set:
        return {str(c.id) for c in cls.objects(id__in=ids).only("id")}

    @classmethod
    def save_downloaded(cls, item: Dict) -> None:
        cls.objects(id=item["clip_id"]).update_one(
            upsert=True,
            set_on_insert__created_at=now(), set_on_insert__status="downloaded", set_on_insert__user_id=scope_uid(item.get("user_id")),
            **_sets({"source": item.get("source", "twitch"), "game_id": item.get("game_id"),
                     "channel_url": item.get("channel_url"), "streamer": item["streamer"], "title": item["title"], "views": item.get("views", 0),
                     "url": item.get("url"), "path": item["path"], "license": item.get("license")}))

    @classmethod
    def bank(cls, item: Dict) -> None:
        """Keep a good moment for a later video. Needs clip_id, streamer, title, url, source; plus either `path` (file already cut)
        or `window` [start, end] + `src_duration` (a part of a long video that is downloaded only when it is used)."""
        cls.objects(id=item["clip_id"]).update_one(
            upsert=True, set_on_insert__created_at=now(), set_on_insert__user_id=scope_uid(item.get("user_id")),
            **_sets({"status": "banked", "source": item.get("source", "youtube"), "game_id": item.get("game_id"), "channel_url": item.get("channel_url"),
                     "streamer": item["streamer"], "title": item["title"], "views": item.get("views", 0), "url": item.get("url"),
                     "path": item.get("path"), "window": item.get("window"), "src_duration": item.get("src_duration"),
                     "duration": item.get("duration"), "score": float(item.get("score") or 0), "hook": item.get("hook", ""), "reason": item.get("reason", ""),
                     "context": item.get("context", "")}))

    @classmethod
    def expire_banked(cls) -> int:
        """Drop banked moments older than the bank time (and delete their files)."""
        try:
            from app.engine import clipcfg
            days = clipcfg.load()["bank_days"]
        except Exception:
            days = BANK_DAYS
        cutoff = now() - timedelta(days=days)
        n = 0
        for c in list(cls.objects(status="banked", created_at__lt=cutoff)):
            try:
                if c.path:
                    Path(c.path).unlink(missing_ok=True)
            except Exception:
                pass
            cls.objects(id=c.id).update(set__status="expired")
            n += 1
        return n

    @classmethod
    def banked_for(cls, game_id: Optional[str], limit: int = 5, uid: Optional[str] = None, sources: Optional[List[str]] = None) -> List[Dict]:
        """Best banked moments of this member for a game first (highest score). `sources`: only moments from these places (youtube / twitch)."""
        extra = {"source__in": list(sources)} if sources else {}
        return cls.find_all(status="banked", game_id=game_id, order=("-score", "created_at"), limit=limit, **extra, **scope(uid))

    @classmethod
    def bank_size(cls, uid: Optional[str] = None) -> int:
        return cls.total(status="banked", **scope(uid))

    @classmethod
    def mark_used(cls, clip_ids: List[str], video_id: Optional[str] = None) -> None:
        if clip_ids:
            cls.objects(id__in=clip_ids).update(set__status="used", set__video_id=video_id, set__used_at=now())


# ---- videos --------------------------------------------------------------
class Video(Doc):
    user_id = StringField()
    game_id = StringField()
    kind = StringField()                          # short | compilation
    status = StringField()                        # rendered | uploaded | public | declined | discarded ...
    upload_status = StringField()
    title = StringField()
    created_at = DateTimeField()
    meta = {"collection": "videos", "indexes": [("upload_status", "created_at"), ("user_id", "-created_at"),
                                                "-created_at", "status", "game_id"]}

    @classmethod
    def save_manifest(cls, manifest: Dict, job_id: Optional[str] = None, uid: Optional[str] = None) -> str:
        """Store the video a pipeline run just made."""
        doc = {k: manifest[k] for k in ("kind", "title", "description", "tags", "video_path",
                                       "thumbnail_path", "audio_mode", "clip_ids")}
        doc.update({"game_id": manifest.get("game_id"), "game_name": manifest.get("game_name"),
                    "credits": manifest.get("credits", []), "thumb_style": manifest.get("thumb_style"),
                    "content_type": manifest.get("content_type"), "thumb_recipe": manifest.get("thumb_recipe"),
                    "thumb_tier": manifest.get("thumb_tier"), "context_card": bool(manifest.get("context_card"))})
        doc.update({"status": "rendered", "privacy_status": manifest.get("privacy_status", "unlisted"),
                    "youtube_id": None, "twitch": {"status": "pending"},  # twitch is uploaded by hand
                    "created_at": now(), "job_id": job_id, "user_id": scope_uid(uid)})
        return str(cls(**doc).save().id)


# ---- jobs ----------------------------------------------------------------
class Job(Doc):
    user_id = StringField()
    mode = StringField()
    status = StringField()                        # queued | running | done | failed | cancelled
    worker = StringField()
    heartbeat = FloatField()
    tokens = IntField()
    created_at = DateTimeField()
    finished_at = DateTimeField()
    meta = {"collection": "jobs", "indexes": [("user_id", "-created_at"), ("status", "created_at"), "-created_at"]}

    @classmethod
    def create(cls, mode: str, params: Dict, source: str, uid: Optional[str] = None, status: str = "running") -> str:
        j = cls(mode=mode, params=params, source=source, status=status, user_id=scope_uid(uid), log=[], video_id=None, error=None,
                created_at=now(), finished_at=None).save()
        return str(j.id)

    @classmethod
    def update_fields(cls, job_id: str, **fields) -> None:
        cls.objects(id=oid(job_id)).update(**_sets(fields))

    @classmethod
    def fail_stale(cls, worker_id: Optional[str] = None) -> int:
        """Jobs left 'running' by a worker that was stopped / crashed (only that worker's jobs when worker_id is given)."""
        q = cls.objects(status="running", **({"worker": worker_id} if worker_id else {}))
        return q.update(set__status="failed", set__error="worker restarted", set__finished_at=now())

    @classmethod
    def reap_stale(cls, max_age: int = 180) -> List[str]:
        """Running jobs whose worker stopped sending heartbeats (machine lost) -> failed. Returns their ids (to refund tokens)."""
        out = []
        for j in cls.objects(status="running", heartbeat__lt=_t.time() - max_age).only("id"):
            if cls.objects(id=j.id, status="running").update(set__status="failed", set__error="worker lost", set__finished_at=now()):
                out.append(str(j.id))
        return out


# ---- unique clips: one source can only ever go to ONE member -------------------
class Claim(Doc):
    id = StringField(primary_key=True)
    user_id = StringField()
    t = DateTimeField()
    meta = {"collection": "claims", "indexes": ["t"]}

    @classmethod
    def source(cls, source_id: str, uid: Optional[str] = None) -> bool:
        """Atomically reserve a whole source (a video, a Twitch clip) for one member. False if another member already has it."""
        u = scope_uid(uid)
        try:
            cls(id=source_id, user_id=u, t=now()).save(force_insert=True)
            return True
        except NotUniqueError:
            d = cls.objects(id=source_id).first()
            return bool(d and d.user_id == u)

    @classmethod
    def release(cls, source_id: str, uid: Optional[str] = None) -> None:
        cls.objects(id=source_id, user_id=scope_uid(uid)).delete()

    @classmethod
    def window(cls, source_id: str, start: float, end: float, uid: Optional[str] = None) -> bool:
        """Reserve a stretch of a live stream (30-second buckets, all or nothing). False if any part is already someone else's."""
        u = scope_uid(uid)
        mine = []
        for b in range(int(start // 30), int(end // 30) + 1):
            key = f"{source_id}#{b}"
            try:
                cls(id=key, user_id=u, t=now()).save(force_insert=True)
                mine.append(key)
            except NotUniqueError:
                d = cls.objects(id=key).first()
                if d and d.user_id == u:
                    continue
                if mine:
                    cls.objects(id__in=mine).delete()
                return False
        return True


class ChannelRegion(Doc):
    """Cached country of a YouTube channel (so creators outside the allowed regions are skipped)."""
    id = StringField(primary_key=True)
    meta = {"collection": "channel_regions"}


# ---- the video editor ----------------------------------------------------
class EditSource(Doc):
    """A video a member opened in the editor: an upload, a downloaded part of a link, or one of their own finished videos."""
    user_id = StringField()
    title = StringField()
    origin = StringField()                        # upload | link | video
    path = StringField()
    created_at = DateTimeField()
    meta = {"collection": "edit_sources", "indexes": [("user_id", "-created_at")]}


class StoryJob(Doc):
    """One story video being made for a member (script -> pictures -> moving scenes -> narration -> a project in the editor). A queue shared by every member."""
    user_id = StringField()
    status = StringField(default="queued")        # queued | running | done | error | cancelled
    step = StringField()
    pct = IntField(default=0)
    created_at = DateTimeField()
    meta = {"collection": "story_jobs", "indexes": [("status", "created_at"), ("user_id", "-created_at")]}


class ClipSnap(Doc):
    """How many views a Twitch clip had at one moment (spike alerts compare two looks)."""
    clip_id = StringField()
    category = StringField()
    views = IntField()
    t = FloatField()
    meta = {"collection": "clip_snaps", "indexes": [("clip_id", "-t"), "t"]}


class SpikeAlert(Doc):
    """One clip that took off, told to one member (once)."""
    user_id = StringField()
    clip_id = StringField()
    category = StringField()
    status = StringField(default="new")           # new | making | made | skipped
    created_at = DateTimeField()
    meta = {"collection": "spike_alerts", "indexes": [{"fields": ["user_id", "clip_id"], "unique": True}, ("user_id", "-created_at")]}




class EditProject(Doc):
    """A timeline of several clips a member is putting together in the editor. `version` goes up with every save, so two open tabs can never overwrite each other unnoticed."""
    user_id = StringField()
    title = StringField()
    version = IntField(default=1)
    created_at = DateTimeField()
    updated_at = DateTimeField()
    meta = {"collection": "edit_projects", "indexes": [("user_id", "-updated_at")]}


class EditRender(Doc):
    """One request to render a project: a queue shared by every member. queued -> running -> done | error | cancelled. The worker service picks them up, oldest first."""
    user_id = StringField()
    project_id = StringField()
    status = StringField(default="queued")
    pct = IntField(default=0)
    created_at = DateTimeField()
    meta = {"collection": "edit_renders", "indexes": [("status", "created_at"), ("user_id", "-created_at"), ("project_id", "-created_at")]}


# ---- the clip finder -------------------------------------------------------
class Scan(Doc):
    """One search for good moments in a stream, replay or video: the candidates it found wait here for the member to choose."""
    user_id = StringField()
    title = StringField()
    url = StringField()
    kind = StringField()                          # vod | live
    status = StringField(default="running")       # running | done | error
    created_at = DateTimeField()
    meta = {"collection": "scans", "indexes": [("user_id", "-created_at")]}


# ---- clipping research ------------------------------------------------------
class ResearchRun(Doc):
    """One research question asked of Claude (with its web search): what it asked, what it found, what it cost."""
    user_id = StringField()
    scope = StringField()                         # world | game | creator | platform | marketplace
    query = StringField()
    status = StringField(default="running")       # running | done | error
    created_at = DateTimeField()
    meta = {"collection": "research_runs", "indexes": [("user_id", "-created_at")]}


class ResearchLead(Doc):
    """A creator or clipping programme found by a research run, with the proof: links and quotes. The member keeps a status and notes."""
    user_id = StringField()
    run_id = StringField()
    key = StringField()                           # normalised creator / programme name + platform (no duplicates)
    name = StringField()
    allows = StringField()                        # yes | conditional | no | unknown
    status = StringField(default="new")           # new | saved | contacted | approved | rejected
    created_at = DateTimeField()
    meta = {"collection": "research_leads", "indexes": [("user_id", "key"), ("user_id", "-created_at")]}

