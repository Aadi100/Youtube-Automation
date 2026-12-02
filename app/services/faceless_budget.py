"""Money side of a faceless channel plan: what it costs, a weekly token limit, and what a video costs next to its views.

Every paid thing a plan does is written down with its price in tokens (`PlanSpend`): a batch of topic ideas, a research, a script check, and each video (the story pipeline's own
estimate, taken when the video is queued; a video that fails is refunded, so its line is removed). The prices are the studio's token prices, the same for the owner (who is not
charged but sees the real cost) and for members (who are). A plan can have a weekly limit (Monday to Sunday, UTC): when the next video would go over it, the video is not made, and
automatic making simply waits for the next week.
"""
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

from app.models import ChannelPlan, PlanSpend, PlanTopic, now
from app.services import token_service as tokens

KINDS = {"topics": "Topic ideas and calendars", "research": "Research", "check": "Script checks", "video": "Videos"}
FALLBACK_SCENES = 8


class BudgetError(ValueError):
    """The plan's weekly limit would be passed."""


def week_start(d: Optional[datetime] = None) -> datetime:
    d = d or now()
    d = d.astimezone(timezone.utc) if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return (d - timedelta(days=d.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)


def price(key: str) -> float:
    return float(tokens.pricing().get(key) or 0)


def record(plan_id: str, uid, kind: str, amount: float, ref: str = "") -> None:
    """Write down a cost. Never raises: a missing line must not break the work."""
    try:
        if amount and amount > 0:
            PlanSpend(plan_id=str(plan_id), user_id=str(uid), t=now(), kind=kind, amount=round(float(amount), 2), ref=str(ref or "")).save()
    except Exception as e:
        print(f"[faceless] could not record a cost: {e}", flush=True)


def forget_video(plan_id: str, topic_id: str) -> None:
    """A video that failed or was cancelled was refunded: its cost is not counted."""
    PlanSpend.objects(plan_id=str(plan_id), ref=str(topic_id), kind="video").delete()


def spent_since(plan_id: str, since: datetime) -> float:
    return round(sum(float(r.get("amount") or 0) for r in PlanSpend.find_all(plan_id=str(plan_id), t__gte=since)), 2)


def typical_video(plan_id: str, plan: Dict) -> float:
    """What the next video will probably cost: the average of this plan's videos so far, else a typical 8-scene video at today's prices."""
    rows = [float(r["amount"]) for r in PlanSpend.find_all(plan_id=str(plan_id), kind="video", order=("-t",), limit=6)]
    if rows:
        return round(sum(rows) / len(rows), 2)
    try:
        from app.services import story_service as story
        dummy = {"scenes": [{"narration": "x" * 150} for _ in range(FALLBACK_SCENES)]}
        return float(story.estimate(dummy, "motion", False, 1, True, "render", True)["tokens"]) + price("story_script")
    except Exception:
        return 12.0


def state(plan: Dict) -> Dict:
    pid, weekly = str(plan["_id"]), int(plan.get("weekly_budget") or 0)
    ws = week_start()
    spent = spent_since(pid, ws)
    total = round(sum(float(r.get("amount") or 0) for r in PlanSpend.find_all(plan_id=pid)), 2)
    return {"weekly": weekly, "spent_week": spent, "left": max(0.0, round(weekly - spent, 2)) if weekly else None, "pct": min(100, round(100 * spent / weekly)) if weekly else None,
            "week_start": ws.strftime("%Y-%m-%d"), "spent_total": total, "pause_on_bad": bool(plan.get("pause_on_bad", True))}


def ensure_room(plan: Dict, extra: float) -> None:
    """Raise BudgetError when making one more thing of this cost would pass the weekly limit."""
    st = state(plan)
    if st["weekly"] and st["spent_week"] + extra > st["weekly"] + 1e-9:
        raise BudgetError(f"This plan's weekly budget would be passed ({st['spent_week']:g} of {st['weekly']} tokens used this week, and this video needs about {extra:g}). "
                          "Raise the budget in the Budget tab, or wait until Monday.")


def warn_if_close(uid, plan: Dict) -> None:
    """Tell the person once a week when 80% of the weekly limit is used."""
    st = state(plan)
    if st["weekly"] and st["spent_week"] >= 0.8 * st["weekly"]:
        try:
            from app.services import notification_service as notes
            notes.notify(str(uid), "story", f"'{plan['name']}' has used {st['pct']}% of its weekly budget", f"{st['spent_week']:g} of {st['weekly']} tokens. New videos wait if the limit is passed.", f"#/faceless/{plan['_id']}/budget", "warn", key=f"fl-budget-{plan['_id']}-{st['week_start']}")
        except Exception:
            pass


def report(uid, plan: Dict, rows: Optional[List[Dict]] = None) -> Dict:
    """Everything the Budget tab shows: this week, the last 8 weeks by kind, what a video costs, and the cost next to the views."""
    pid = str(plan["_id"])
    st = state(plan)
    ws = week_start()
    lines = PlanSpend.find_all(plan_id=pid, t__gte=ws - timedelta(weeks=7))
    weeks = []
    for i in range(7, -1, -1):
        a, b = ws - timedelta(weeks=i), ws - timedelta(weeks=i - 1)
        sel = [r for r in lines if a <= r["t"] < b] if i else [r for r in lines if r["t"] >= a]
        by = {k: round(sum(float(r["amount"]) for r in sel if r["kind"] == k), 2) for k in KINDS}
        weeks.append({"start": a.strftime("%Y-%m-%d"), "total": round(sum(by.values()), 2), "by": by})
    allrows = PlanSpend.find_all(plan_id=pid)
    by_kind = {k: round(sum(float(r["amount"]) for r in allrows if r["kind"] == k), 2) for k in KINDS}
    vids = [float(r["amount"]) for r in allrows if r["kind"] == "video"]
    out = {**st, "weeks": weeks, "by_kind": {k: {"name": v, "tokens": by_kind[k]} for k, v in KINDS.items()}, "videos": len(vids), "avg_video": round(sum(vids) / len(vids), 2) if vids else None, "next_video": typical_video(pid, plan),
           "kinds": KINDS}
    user_balance = None
    try:
        from app.models import User, oid
        u = User.find_one(id=oid(str(uid))) or {}
        user_balance = None if u.get("role") == "owner" else tokens.balance(uid)
    except Exception:
        pass
    out["balance"] = user_balance
    out["runway"] = int(user_balance // out["next_video"]) if user_balance is not None and out["next_video"] else None
    if rows is not None:
        views = sum(r["views"] for r in rows if r.get("views"))
        cost_of = {str(r["ref"]): float(r["amount"]) for r in allrows if r["kind"] == "video"}
        paid = sum(cost_of.get(r["topic_id"], 0) for r in rows if r.get("views") is not None)
        out["per_1k_views"] = round(paid * 1000 / views, 1) if views and paid else None
        try:
            from app.models import User, oid
            if (User.find_one(id=oid(str(uid))) or {}).get("role") == "owner":
                tu = float(tokens.real_costs().get("token_usd") or 0)
                out["token_usd"] = tu
        except Exception:
            pass
    return out
