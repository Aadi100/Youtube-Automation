/* The owner's Studio area: Overview, Members, Money, AI, Setup. Members, Money, AI and Setup reuse the pages that already existed, now in one place each. */
"use strict";

/* The little tab strips inside Money and AI. */
function studioTabs(group, active) {
  const T = {
    money: [["prices", "Prices", "#/money"], ["payments", "Payments", "#/payments"], ["packages", "Packages", "#/payments/packages"], ["profit", "Profit and costs", "#/reports"], ["stories", "Story videos", "#/reports/stories"]],
    ai: [["keys", "Keys and models", "#/ai"], ["usage", "Usage by platform", "#/aiusage"]],
  }[group] || [];
  return `<div class="aitabs" role="tablist">${T.map(([id, label, href]) => `<a class="${id === active ? "on" : ""}" href="${href}">${label}</a>`).join("")}</div>`;
}

const members = () => users();
const money = () => settings("money");
const ai = () => settings("ai");
const setup = () => settings("setup");

/* ------------------------------------------------------------ Overview: is everything fine? */
async function studio() {
  $("#main").innerHTML = `<h1>Overview</h1><div id="so_banner"></div><div id="so_att"></div><div class="kpis" id="so_kpi"></div><div id="so_more"></div>`;
  const usd = n => (n < 0 ? "-$" : "$") + Math.abs(n).toFixed(n !== 0 && Math.abs(n) < 1 ? 3 : 2);
  const num = n => Number(n || 0).toLocaleString();
  const safe = p => p.catch(() => null);
  const [sys, us, rep, ai, st, rf, em, pay] = await Promise.all([safe(api("/api/admin/system")), safe(api("/api/admin/users?page=1")), safe(api("/api/admin/report?days=7")), safe(api("/api/admin/ai-usage?days=1")), safe(api("/api/settings")), safe(api("/api/admin/refunds?status=pending")), safe(api("/api/admin/emails?days=7&status=failed")), safe(api("/api/admin/payments?status=open"))]);
  const has = k => st && st[k] && (st[k].secret ? st[k].set : st[k].value);
  const att = [];                                                   // [how bad (0 bad, 1 warn, 2 note), what is wrong, what to do, link, link text]
  if (sys) {
    if (!sys.workers.length) att.push([0, "No worker is running, so no video can be made.", "On the server run: sudo systemctl restart clipstudio-worker", "", ""]);
    if (sys.disk.free_pct < 15) att.push([sys.disk.free_pct < 8 ? 0 : 1, `Only ${sys.disk.free_gb} GB of disk is free (${sys.disk.free_pct}%).`, "Delete old videos or make the disk bigger.", "", ""]);
    if (sys.failed_24h > 5) att.push([1, `${sys.failed_24h} videos failed in the last 24 hours (${sys.done_24h} were made).`, "Open My videos or Make a video to see why.", "#/videos", "Open My videos"]);
    const yq = sys.yt_quota, pct = yq && yq.uploads_total ? Math.round(100 * yq.uploads_used / yq.uploads_total) : 0;
    if (pct > 90) att.push([1, `YouTube uploads today: ${yq.uploads_used} of ${yq.uploads_total}.`, "More uploads wait until tomorrow.", "", ""]);
    if (sys.uploads_waiting) att.push([2, `${sys.uploads_waiting} upload${sys.uploads_waiting === 1 ? " is" : "s are"} waiting for a free slot.`, "They go out by themselves.", "", ""]);
  }
  if (em && em.to_resend) att.push([1, `${em.to_resend} email${em.to_resend === 1 ? "" : "s"} could not be sent in the last 7 days.`, "Check the mail server, then send them again.", "#/emails", "Open Emails"]);
  if (pay && pay.waiting) att.push([1, `${pay.waiting} payment${pay.waiting === 1 ? " is" : "s are"} waiting for your approval.`, "Check the receipt and approve it so the member gets the tokens.", "#/payments", "Open Payments"]);
  if (rf && rf.waiting) att.push([1, `${rf.waiting} refund request${rf.waiting === 1 ? " is" : "s are"} waiting for your answer.`, "Approve or decline them.", "#/refunds", "Open refund requests"]);
  if (us && us.pending) att.push([1, `${us.pending} ${us.pending === 1 ? "person is" : "people are"} waiting for your approval.`, "Approve or decline them.", "#/members", "Open Members"]);
  if (st) {
    if (!has("GEMINI_API_KEY") && !has("DEEPSEEK_API_KEY") && !has("ANTHROPIC_API_KEY")) att.push([0, "No text AI key is saved, so titles and commentary cannot be written.", "Add at least one key.", "#/ai", "Open AI"]);
    if (!has("TWITCH_CLIENT_SECRET")) att.push([1, "The Twitch keys are not saved, so Twitch clips and live streams cannot be found.", "Add them in Setup.", "#/setup", "Open Setup"]);
    if (!has("CLOUDFLARE_API_TOKEN")) att.push([2, "Cloudflare is not set up, so the Best thumbnail level and story pictures use a plain card.", "Add the Cloudflare keys.", "#/ai", "Open AI"]);
    if (!has("SMTP_HOST")) att.push([2, "Email is not set up, so nobody gets approval or alert emails.", "Add the mail server.", "#/setup", "Open Setup"]);
  }
  if (ai) (ai.platforms || []).filter(p => p.failed).forEach(p => att.push([1, `${p.name}: ${p.failed} of ${p.calls} calls failed in the last 24 hours.`, "See the error text.", `#/aiusage/${p.id}`, "Open the failures"]));
  att.sort((a, b) => a[0] - b[0]);
  const bad = att.filter(a => a[0] < 2).length;
  $("#so_banner").innerHTML = `<div class="card sobanner ${bad ? "warn" : "ok"}"><span class="sodot"></span><div><b>${bad ? `${bad} thing${bad === 1 ? "" : "s"} need${bad === 1 ? "s" : ""} your attention` : "Everything is working"}</b><div class="muted">${att.length > bad ? `${att.length - bad} note${att.length - bad === 1 ? "" : "s"} below.` : bad ? "Details below." : "Nothing needs fixing right now."}</div></div></div>`;
  $("#so_att").innerHTML = att.length ? `<section class="card" style="margin-bottom:18px"><div class="sechead"><h2>To do</h2></div>${att.map(([lv, what, how, href, label]) => `<div class="soitem ${["bad", "warn", "note"][lv]}"><span class="sodot"></span><div class="grow"><b>${esc(what)}</b><div class="muted">${esc(how)}</div></div>${href ? `<a class="btn" href="${href}">${esc(label)}</a>` : ""}</div>`).join("")}</section>` : "";
  const k = (n, l, sub, tone, href) => `<${href ? `a href="${href}"` : "div"} class="card kpi"><div><div class="n">${n}</div><div class="l">${l}${sub ? `<br><span class="muted">${sub}</span>` : ""}</div></div></${href ? "a" : "div"}>`;
  $("#so_kpi").innerHTML = (us ? k(num(us.accounts), "Accounts", us.pending ? `${us.pending} waiting` : "all approved", "", "#/members") : "") +
    (sys ? k(`${sys.running}/${sys.max_jobs}`, "Videos being made", `${num(sys.queued)} waiting · ${sys.workers.length} worker${sys.workers.length === 1 ? "" : "s"}`) +
      k(num(sys.done_24h), "Made in 24 hours", `${num(sys.failed_24h)} failed`) + k(`${sys.disk.free_gb} GB`, "Disk free", `${sys.disk.free_pct}%`) : "");
  const t = rep && rep.totals;
  $("#so_more").innerHTML = `<div class="cols2">
    <section class="card"><div class="sechead"><h2>Money, last 7 days</h2><a href="#/reports">Open Money</a></div>${t ? `<div style="display:flex;gap:34px;flex-wrap:wrap"><div><div class="n" style="font-size:24px;font-weight:700">${usd(t.revenue_usd)}</div><div class="l">Billed to members</div></div><div><div class="n" style="font-size:24px;font-weight:700">${usd(t.real_usd)}</div><div class="l">Your real spend</div></div><div><div class="n" style="font-size:24px;font-weight:700;color:var(--${t.net_usd >= 0 ? "ok" : "bad"})">${usd(t.net_usd)}</div><div class="l">Left over</div></div></div>` : `<p class="muted">Not available.</p>`}</section>
    <section class="card"><div class="sechead"><h2>AI, last 24 hours</h2><a href="#/aiusage">Open AI usage</a></div>${ai && ai.platforms.some(p => p.has_data) ? ai.platforms.filter(p => p.has_data).map(p => `<div class="soitem"><div class="grow"><a href="#/aiusage/${p.id}"><b>${esc(p.name)}</b></a></div><span>${num(p.calls)} call${p.calls === 1 ? "" : "s"}${p.failed ? ` · <span style="color:var(--bad)">${num(p.failed)} failed</span>` : ""}</span></div>`).join("") : `<p class="muted">No AI calls in the last 24 hours.</p>`}</section></div>`;
}
