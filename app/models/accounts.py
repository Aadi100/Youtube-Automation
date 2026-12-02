"""Accounts: users, login sessions, failed-login log, per-user preferences."""
from mongoengine import BooleanField, DateTimeField, IntField, ObjectIdField, StringField

from app.models.base import Doc


class User(Doc):
    email = StringField(required=True)
    name = StringField()
    pw_hash = StringField()
    role = StringField(default="member")          # owner | member
    status = StringField(default="active")        # active | pending | disabled
    tokens = IntField(default=0)
    upload_limit = IntField()                     # uploads per day set by the owner for this member (empty = the default for everybody)
    created_at = DateTimeField()
    last_login = DateTimeField()
    meta = {"collection": "users", "indexes": [{"fields": ["email"], "unique": True}]}


class Session(Doc):
    id = StringField(primary_key=True)            # sha256 of the cookie token (the token itself is never stored)
    user_id = ObjectIdField()
    created_at = DateTimeField()
    expires_at = DateTimeField()
    meta = {"collection": "sessions", "indexes": [{"fields": ["expires_at"], "expireAfterSeconds": 0}]}


class AuthAttempt(Doc):
    key = StringField()
    t = DateTimeField()
    meta = {"collection": "auth_attempts", "indexes": ["key", {"fields": ["t"], "expireAfterSeconds": 900}]}


class UserPrefs(Doc):
    id = StringField(primary_key=True)            # user id
    meta = {"collection": "user_prefs"}

    @classmethod
    def of(cls, uid) -> dict:
        """The preferences of one user ({} when there are none)."""
        return (cls.find_one(id=str(uid)) or {}) if uid else {}


class EmailLog(Doc):
    """One email the studio tried to send (sent or failed), kept so the owner can read it and send it again. Written by notify_service.send_mail."""
    t = DateTimeField()
    kind = StringField()                          # a notification kind, or approval | failed_run | alert | test
    to = StringField()
    user_id = StringField()                       # the member it was for (empty for owner alerts)
    subject = StringField()
    text = StringField()
    html = StringField()
    image = StringField()                         # the thumbnail that was attached (the Approve email), if it still exists on resend
    ok = BooleanField(default=True)
    error = StringField()
    resent_of = StringField()                     # set on a row that is itself a resend
    resent_count = IntField(default=0)
    resent_ok = BooleanField(default=False)       # a failed email that a later resend delivered
    meta = {"collection": "email_log", "indexes": [("-t",), ("ok", "-t"), {"fields": ["t"], "expireAfterSeconds": 90 * 86400}]}


class AccessRequest(Doc):
    """A member asking the owner for something that needs approval (now: connecting their YouTube channel), and the owner's answer."""
    user_id = StringField()
    kind = StringField(default="youtube")
    status = StringField(default="pending")       # pending | approved | rejected | cancelled | revoked
    note = StringField()                          # the owner's words to the member
    created_at = DateTimeField()
    decided_at = DateTimeField()
    decided_by = StringField()
    meta = {"collection": "access_requests", "indexes": [("user_id", "kind", "-created_at"), ("status", "created_at")]}


class Notification(Doc):
    """One message in a member's bell: what happened, a link to where to look, and whether it was read."""
    user_id = StringField()
    kind = StringField()
    title = StringField()
    body = StringField()
    link = StringField()
    level = StringField(default="info")           # info | success | warn | error
    key = StringField()                           # the same problem is shown once, not every few minutes
    read = BooleanField(default=False)
    created_at = DateTimeField()
    meta = {"collection": "notifications", "indexes": [("user_id", "-created_at"), ("user_id", "read"),
                                                       {"fields": ["created_at"], "expireAfterSeconds": 60 * 86400}]}
