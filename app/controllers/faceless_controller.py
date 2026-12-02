"""Controller (the C of MVC): faceless YouTube channels (BETA). Every endpoint is closed unless the beta is open for this person (the owner, or everybody when the owner switches it on)."""
from flask import Blueprint

from app.http import OWNER_ONLY, register
from app.services import faceless_service as svc


def _beta(fn):
    """Closed unless the beta is open for this person; plain 'not found' answers for a missing plan or topic."""
    def wrap(h, *a):
        if not svc.allowed(h.user):
            return h.send_json(403, {"error": "Faceless channels are in beta and not open for your account yet."})
        try:
            return fn(h, *a)
        except LookupError:
            h.send_json(404, {"error": "That was not found."})
    wrap.__name__ = fn.__name__
    return wrap


def h_home(h):
    """Always answers (the menu asks it): is the beta open for this person, and the plans if it is."""
    ok = svc.allowed(h.user)
    from app.engine import story_script
    out = {"mode": svc.mode(), "allowed": ok, "owner": h.is_owner()}
    if ok:
        from app.models import ChannelPlan
        out.update(plans=[svc.plan_view(p) for p in ChannelPlan.find_all(user_id=h.uid, order=("created_at",))],
                   formats=[{"id": k, "name": v[0], "about": v[2]} for k, v in svc.FORMATS.items()], genres=list(svc.GENRES), tones=svc.TONES, max_plans=svc.MAX_PLANS,
                   styles=[{"id": a, "name": b} for a, b, _ in story_script.ART_STYLES])
    h.send_json(200, out)


@_beta
def h_plan_create(h):
    h.send_json(201, svc.create_plan(h.uid, h.body_json()))


@_beta
def h_plan_get(h, pid):
    p = svc.plan_view(svc.get_plan(h.uid, pid))
    h.send_json(200, {"plan": p, "topics": svc.list_topics(h.uid, pid), "health": svc.plan_health(h.uid, pid)})


@_beta
def h_plan_patch(h, pid):
    h.send_json(200, svc.update_plan(h.uid, pid, h.body_json()))


@_beta
def h_plan_delete(h, pid):
    svc.delete_plan(h.uid, pid)
    h.send_json(200, {"ok": True})


@_beta
def h_propose(h, pid):
    h.send_json(200, svc.propose(h.uid, pid, int(h.body_json().get("n") or 8)))


@_beta
def h_calendar(h, pid):
    d = h.body_json()
    h.send_json(200, svc.calendar(h.uid, pid, int(d.get("weeks") or 4), bool(d.get("research"))))


@_beta
def h_research(h, pid):
    h.send_json(202, svc.start_research(h.uid, pid))


@_beta
def h_idea_use(h, pid, iid):
    h.send_json(201, svc.use_idea(h.uid, pid, iid))


@_beta
def h_idea_drop(h, pid, iid):
    svc.drop_idea(h.uid, pid, iid)
    h.send_json(200, {"ok": True})


@_beta
def h_budget(h, pid):
    h.send_json(200, svc.plan_budget(h.uid, pid))


@_beta
def h_results(h, pid):
    h.send_json(200, svc.plan_results(h.uid, pid))


@_beta
def h_results_refresh(h, pid):
    r = svc.refresh_results(h.uid, pid)
    h.send_json(200, {"refresh": r, "results": svc.plan_results(h.uid, pid)})


@_beta
def h_approve_all(h, pid):
    h.send_json(200, svc.approve_all(h.uid, pid))


@_beta
def h_topic_slot(h, tid):
    h.send_json(200, svc.set_slot(h.uid, tid, str(h.body_json().get("slot") or "")))


@_beta
def h_topic_add(h, pid):
    d = h.body_json()
    h.send_json(201, svc.add_topic(h.uid, pid, str(d.get("title") or ""), str(d.get("angle") or "")))


@_beta
def h_topic_status(h, tid):
    h.send_json(200, svc.set_status(h.uid, tid, str(h.body_json().get("status") or "")))


@_beta
def h_topic_make(h, tid):
    h.send_json(202, svc.make_topic(h.uid, tid))


@_beta
def h_topic_script(h, tid):
    d = h.body_json()
    h.send_json(202, svc.approve_script(h.uid, tid, d.get("text") if "text" in d else None))


@_beta
def h_topic_rewrite(h, tid):
    h.send_json(200, svc.rewrite_script(h.uid, tid))


@_beta
def h_topic_delete(h, tid):
    svc.delete_topic(h.uid, tid)
    h.send_json(200, {"ok": True})


def h_admin_mode(h):
    h.send_json(200, {"mode": svc.set_mode(str(h.body_json().get("mode") or ""))})


OWNER_ONLY.update({h_admin_mode})
ROUTES = [
    (r"/api/faceless", "GET", h_home),
    (r"/api/faceless/plans", "POST", h_plan_create),
    (r"/api/faceless/plans/([0-9a-f]{24})", "GET", h_plan_get),
    (r"/api/faceless/plans/([0-9a-f]{24})", "PATCH", h_plan_patch),
    (r"/api/faceless/plans/([0-9a-f]{24})", "DELETE", h_plan_delete),
    (r"/api/faceless/plans/([0-9a-f]{24})/propose", "POST", h_propose),
    (r"/api/faceless/plans/([0-9a-f]{24})/topics", "POST", h_topic_add),
    (r"/api/faceless/plans/([0-9a-f]{24})/calendar", "POST", h_calendar),
    (r"/api/faceless/plans/([0-9a-f]{24})/approve-all", "POST", h_approve_all),
    (r"/api/faceless/plans/([0-9a-f]{24})/research", "POST", h_research),
    (r"/api/faceless/plans/([0-9a-f]{24})/budget", "GET", h_budget),
    (r"/api/faceless/plans/([0-9a-f]{24})/results", "GET", h_results),
    (r"/api/faceless/plans/([0-9a-f]{24})/results/refresh", "POST", h_results_refresh),
    (r"/api/faceless/plans/([0-9a-f]{24})/ideas/([0-9a-f]{8})/use", "POST", h_idea_use),
    (r"/api/faceless/plans/([0-9a-f]{24})/ideas/([0-9a-f]{8})", "DELETE", h_idea_drop),
    (r"/api/faceless/topics/([0-9a-f]{24})", "PATCH", h_topic_slot),
    (r"/api/faceless/topics/([0-9a-f]{24})/status", "POST", h_topic_status),
    (r"/api/faceless/topics/([0-9a-f]{24})/make", "POST", h_topic_make),
    (r"/api/faceless/topics/([0-9a-f]{24})/script", "POST", h_topic_script),
    (r"/api/faceless/topics/([0-9a-f]{24})/rewrite", "POST", h_topic_rewrite),
    (r"/api/faceless/topics/([0-9a-f]{24})", "DELETE", h_topic_delete),
    (r"/api/admin/faceless/settings", "PUT", h_admin_mode),
]
bp = Blueprint("faceless", __name__)
register(bp, ROUTES)
