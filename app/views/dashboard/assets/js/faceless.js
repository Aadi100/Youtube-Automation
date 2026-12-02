/* Faceless channels (BETA): a channel plan is one niche and a mix of video formats. The AI fills a calendar with dated topics (some grouped into series), you approve them,
   and each approved topic is made as an AI Short. The page: plan cards, and for each plan a Calendar, a Board and Settings. */
"use strict";
const FX_ICON = {
  facts: '<circle cx="12" cy="12" r="8.5"/><path d="M12 11v5M12 8v.01"/>',
  story: '<path d="M5 4h10a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3z"/><path d="M8 8h6M8 11h6"/>',
  explainer: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
  tips: '<path d="M5 12.5l4.2 4.2L19 7"/>',
  coin: '<circle cx="12" cy="12" r="8"/><path d="M12 8v8M9.5 10.2c.6-.9 1.6-1.2 2.5-1.2 1.4 0 2.5.7 2.5 1.7 0 2.3-5 1-5 3.3 0 1 1.1 1.7 2.5 1.7 1 0 1.9-.3 2.5-1.2"/>',
  chart: '<path d="M4 20V4M4 20h16"/><path d="M8 16v-5M13 16V8M18 16v-9"/>',
  search: '<circle cx="11" cy="11" r="6.5"/><path d="M20 20l-4-4"/>',
  cal: '<rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M8 3v4M16 3v4M3.5 10h17"/>',
  board: '<rect x="3.5" y="4" width="5" height="16" rx="1.5"/><rect x="10" y="4" width="5" height="10" rx="1.5"/><rect x="16.5" y="4" width="4" height="13" rx="1.5"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1"/>',
  spark: '<path d="M12 3l1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8z"/>',
  film: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M10 9.5v5l4.5-2.5z"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  inbox: '<path d="M4 13l2.5-7h11L20 13v6H4z"/><path d="M4 13h4.5a3.5 3.5 0 0 0 7 0H20"/>',
};
const fxSvg = n => `<svg viewBox="0 0 24 24" aria-hidden="true">${FX_ICON[n] || ""}</svg>`;
const FX_DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const FX_STATUS = {proposed: ["Waiting for you", "pending"], approved: ["Approved", "uploaded"], making: ["Being made", "running"], done: ["Made", "uploaded"], failed: ["Did not work", "failed"], rejected: ["Rejected", "declined"], script_ready: ["Read the script", "pending"], held: ["Held by the checks", "failed"]};
const fxBadge = s => `<span class="badge ${(FX_STATUS[s] || ["", ""])[1]}">${esc((FX_STATUS[s] || [s])[0])}</span>`;
const fxDate = iso => iso ? new Date(iso + "T00:00:00Z") : null;
const fxToday = () => new Date().toISOString().slice(0, 10);
const fxMonday = d => { const x = new Date(d.getTime()); const wd = (x.getUTCDay() + 6) % 7; x.setUTCDate(x.getUTCDate() - wd); return x; };
const fxFmt = (d, o) => d.toLocaleDateString([], {...o, timeZone: "UTC"});

function addFacelessMenu() {
  api("/api/faceless").then(d => {
    if (!d.allowed || document.querySelector('#nav a[data-r="faceless"]')) return;
    const anchor = document.querySelector('#nav a[data-r="social"]'); if (!anchor) return;
    anchor.insertAdjacentHTML("afterend", `<a href="#/faceless" data-r="faceless">${svg("faceless")}<span>Faceless <i class="betatag">Beta</i></span></a>`);
  }).catch(() => {});
}

/* the shared pieces of the plan form (create and settings) */
function fxFormatTiles(D, cur) {
  return `<div class="fxtiles" id="fx_formats">${D.formats.map(f => `<button type="button" class="fxtile ft-${f.id} ${cur.includes(f.id) ? "on" : ""}" data-f="${f.id}"><span class="fxic">${fxSvg(f.id)}</span><b>${esc(f.name)}</b><small>${esc(f.about)}</small></button>`).join("")}</div>`;
}
const FX_CONTROL = [["careful", "I read every script", "Each script waits for you to read (and change) it before any picture is made. Always used for sensitive subjects."],
  ["topics", "I approve the topics", "You approve topics. The studio checks each script and makes the video if it passes; otherwise it is held for you."],
  ["auto", "Automatic for safe topics", "The studio also approves safe topics itself (factual topics need a source). Anything it is unsure about waits for you."]];
function fxControlTiles(cur, locked) {
  return `<div class="fxtiles" id="fx_control">${FX_CONTROL.map(([id, t, d]) => `<button type="button" class="fxtile fxc ${cur === id ? "on" : ""} ${locked && id !== "careful" ? "off" : ""}" data-c="${id}" ${locked && id !== "careful" ? "disabled" : ""}><b>${esc(t)}</b><small>${esc(d)}</small></button>`).join("")}</div>`;
}
function fxDayChips(cur) { return `<div class="fxchips" id="fx_days">${FX_DAYS.map((n, i) => `<button type="button" class="fxchip ${cur.includes(i) ? "on" : ""}" data-d="${i}">${n}</button>`).join("")}</div>`; }
function fxToneChips(D, cur) { return `<div class="fxchips" id="fx_tone">${Object.entries(D.tones).map(([k, v]) => `<button type="button" class="fxchip ${cur === k ? "on" : ""}" data-t="${k}">${esc(k[0].toUpperCase() + k.slice(1))}</button>`).join("")}</div>`; }
function fxWireForm(root) {
  root.querySelectorAll("#fx_formats .fxtile").forEach(b => b.onclick = () => b.classList.toggle("on"));
  root.querySelectorAll("#fx_days .fxchip").forEach(b => b.onclick = () => b.classList.toggle("on"));
  root.querySelectorAll("#fx_tone .fxchip").forEach(b => b.onclick = () => { root.querySelectorAll("#fx_tone .fxchip").forEach(x => x.classList.toggle("on", x === b)); });
  root.querySelectorAll("#fx_control .fxtile").forEach(b => b.onclick = () => { if (!b.disabled) root.querySelectorAll("#fx_control .fxtile").forEach(x => x.classList.toggle("on", x === b)); });
  const rng = root.querySelector("#fx_sec"); if (rng) rng.oninput = () => { root.querySelector("#fx_secv").textContent = rng.value + " s"; };
}
function fxReadForm(root) {
  const on = s => [...root.querySelectorAll(s + ".on")];
  return {formats: on("#fx_formats .fxtile").map(b => b.dataset.f), days: on("#fx_days .fxchip").map(b => +b.dataset.d), tone: (on("#fx_tone .fxchip")[0] || {dataset: {}}).dataset.t || "friendly",
    control: (on("#fx_control .fxtile")[0] || {dataset: {}}).dataset.c || "topics", seconds: +root.querySelector("#fx_sec").value, style: root.querySelector("#fx_style").value, voice: root.querySelector("#fx_voice").value, genre: root.querySelector("#fx_genre").value};
}
const fxOpt = (list, cur) => list.map(([v, t]) => `<option value="${esc(v)}" ${cur === v ? "selected" : ""}>${esc(t)}</option>`).join("");
function fxExtras(D, voices, p) {
  const genres = {scary: "Scary", what_if: "What if…", mystery: "Mystery", funny: "Funny", motivation: "Motivation", history: "History"};
  return `<div class="grid g2" style="gap:0 18px">
      <div><label>Picture style</label><select id="fx_style" class="nopk">${fxOpt(D.styles.map(s => [s.id, s.name]), p.style || "cartoon3d")}</select></div>
      <div><label>Narrator</label><select id="fx_voice" class="nopk">${fxOpt([["", "Chosen for each video"]].concat(voices.map(v => [v.id, `${v.name} · ${String(v.locale || "").replace("en-", "")}`])), p.voice || "")}</select></div>
      <div><label>Story genre <span class="muted">(for Short stories)</span></label><select id="fx_genre" class="nopk">${fxOpt(D.genres.map(g => [g, genres[g] || g]), p.genre || "mystery")}</select></div>
      <div><label>Length: <b id="fx_secv">${p.seconds || 40} s</b></label><input id="fx_sec" type="range" min="25" max="60" step="5" value="${p.seconds || 40}"></div></div>`;
}

/* ============================================================ the list of plans */
async function faceless() {
  const sub = location.hash.split("/")[2] || "";
  if (sub) return facelessPlan(sub);
  $("#main").innerHTML = `<div id="fx_page"><p class="muted">Loading…</p></div>`;
  const D = await api("/api/faceless");
  const page = $("#fx_page");
  if (!D.allowed) { page.innerHTML = `<h1>Faceless channels</h1><div class="card">Faceless channels are in beta and not open for your account yet.</div>`; return; }
  const voices = await api("/api/voices").catch(() => []);
  const sum = k => D.plans.reduce((a, p) => a + (p.counts[k] || 0), 0);
  const tile = (ic, n, l, tone) => `<div class="fxkpi ${tone || ""}"><span class="fxic">${fxSvg(ic)}</span><div><b>${n}</b><span>${l}</span></div></div>`;
  const card = p => {
    const c = p.counts, total = c.done + c.approved + c.proposed + c.making + c.failed || 1, pct = Math.round(100 * c.done / total);
    return `<a class="fxplan ft-${p.format}" href="#/faceless/${p.id}"><div class="fxplanh"><span class="fxic">${fxSvg(p.format)}</span><div class="grow"><b>${esc(p.name)}</b><span>${esc(p.niche)}</span></div>${p.status === "paused" ? `<span class="badge declined">paused</span>` : ""}</div>
      <div class="fxfmts">${p.formats.map(f => `<span class="fxpill ft-${f}">${esc((D.formats.find(x => x.id === f) || {}).name || f)}</span>`).join("")}</div>
      <div class="fxbar"><i style="width:${pct}%"></i></div>
      <div class="fxplanf"><span>${c.done} made · ${c.approved} approved · ${c.proposed} waiting</span><span>${p.next_slot ? "Next: " + fxFmt(fxDate(p.next_slot), {weekday: "short", day: "numeric", month: "short"}) : `${p.per_week}/week`}</span></div>
      <div class="fxflags">${p.sensitive ? `<span class="badge pending">sensitive: ${esc(p.sensitive)}</span>` : ""}${p.auto_make ? `<span class="badge running">auto</span>` : ""}${c.failed ? `<span class="badge failed">${c.failed} failed</span>` : ""}</div></a>`;
  };
  page.innerHTML = `
    <section class="fxhero"><div><h1>Faceless channels <i class="betatag big">Beta</i></h1><p>Plan a channel on any topic. The AI fills a calendar with dated topics, you approve them, and the studio makes each video: script, AI pictures, narrator, captions and music.</p></div>
      <div class="fxkpis">${tile("film", sum("done"), "videos made")}${tile("inbox", sum("proposed"), "waiting for you", sum("proposed") ? "warn" : "")}${tile("clock", sum("making"), "being made")}${tile("cal", D.plans.length + "/" + D.max_plans, "channels")}</div></section>
    <div class="fxnote">${fxSvg("facts")}<span><b>Beta.</b> Nothing is published by itself: finished videos wait in My videos. YouTube can stop paying channels that post many near-identical AI videos, so keep topics varied, check every video, and label realistic AI content. No stock clips yet.</span></div>
    ${D.owner ? `<section class="card fxowner"><div style="flex:1;min-width:240px"><b>Who can use the beta</b><div class="muted">Only you can see it now. Open it to every member when you are happy with it.</div></div>
      <select id="fl_mode" class="nopk"><option value="owner" ${D.mode === "owner" ? "selected" : ""}>Only me (the owner)</option><option value="all" ${D.mode === "all" ? "selected" : ""}>Everybody</option></select></section>` : ""}
    <div class="fxgrid">${D.plans.map(card).join("")}<button class="fxplan fxnew" id="fx_open_new" type="button"><span class="fxic">${fxSvg("spark")}</span><b>New channel plan</b><span>Any topic. Pick the formats and the days.</span></button></div>
    <section class="card fxform" id="fx_new" hidden><div class="sechead"><h2>New channel plan</h2><span class="muted">${D.plans.length} of ${D.max_plans}</span></div>
      <div class="grid g2" style="gap:0 18px"><div><label>Name</label><input id="np_name" maxlength="50" placeholder="e.g. Space Facts Daily"></div><div><label>What is it about? (any topic)</label><input id="np_niche" maxlength="80" placeholder="e.g. space facts, cooking tips, scary stories"></div></div>
      <label>Kinds of video <span class="muted">(choose one or mix several: the calendar takes turns)</span></label>${fxFormatTiles(D, ["facts"])}
      <label>Days of the week for a new video</label>${fxDayChips([1, 4])}
      <label>Tone</label>${fxToneChips(D, "friendly")}
      <label>How much do you want to check?</label>${fxControlTiles("topics", false)}
      ${fxExtras(D, voices, {})}
      <div class="row" style="margin-top:16px;gap:10px"><button class="pri" id="np_go">Create the plan</button><button id="np_cancel" type="button">Cancel</button></div></section>`;
  fxWireForm($("#fx_new"));
  $("#fx_open_new").onclick = () => { $("#fx_new").hidden = false; $("#fx_new").scrollIntoView({behavior: "smooth", block: "start"}); $("#np_name").focus(); };
  $("#np_cancel").onclick = () => { $("#fx_new").hidden = true; };
  if ($("#fl_mode")) $("#fl_mode").onchange = guard(async () => { await api("/api/admin/faceless/settings", {method: "PUT", body: {mode: $("#fl_mode").value}}); toast($("#fl_mode").value === "all" ? "Members can now use the beta" : "Only you can use the beta"); });
  $("#np_go").onclick = guard(async () => {
    const p = await api("/api/faceless/plans", {method: "POST", body: {name: $("#np_name").value, niche: $("#np_niche").value, ...fxReadForm($("#fx_new"))}});
    location.hash = "#/faceless/" + p.id;
  });
}

/* ============================================================ one plan */
async function facelessPlan(pid) {
  let tab = location.hash.split("/")[3] || "calendar", D = null, voices = [], weeks = 4, useRes = false, prevRes = null;
  $("#main").innerHTML = `<div id="fp_page"><p class="muted">Loading…</p></div>`;
  voices = await api("/api/voices").catch(() => []);
  const draw = guard(async () => {
    const keepOpen = !!(document.getElementById("fx_addbox") && !document.getElementById("fx_addbox").hidden), keepText = (document.getElementById("fp_own") || {}).value || "";
    const [home, plan] = await Promise.all([api("/api/faceless"), api("/api/faceless/plans/" + pid)]); D = {...home, ...plan};
    const RES = tab === "results" ? await api(`/api/faceless/plans/${pid}/results`) : null;
    const BUD = tab === "budget" || tab === "results" ? await api(`/api/faceless/plans/${pid}/budget`).catch(() => null) : null;
    const p = D.plan, T = s => D.topics.filter(t => t.status === s), today = fxToday();
    const fmtName = id => (D.formats.find(f => f.id === id) || {}).name || id;
    const tf = t => t.format || p.format;
    const series = t => t.series ? `<span class="fxser">${"●".repeat(t.series.part)}${"○".repeat(Math.max(0, t.series.parts - t.series.part))}</span> <span class="fxpill ser">Part ${t.series.part}/${t.series.parts} · ${esc(t.series.title)}</span>` : "";
    const source = t => (t.sources || []).length ? t.sources.map(x => `<a class="fxpill src" href="${esc(x.url)}" target="_blank" rel="noopener noreferrer" title="${esc(x.note)}">✓ Source: ${esc(x.host)}</a>`).join("") : (["facts", "explainer", "tips"].includes(tf(t)) ? `<span class="fxpill nosrc" title="This topic has no source page. Check its facts yourself.">No source</span>` : "");
    const chips = t => `<span class="fxpill ft-${tf(t)}">${esc(fmtName(tf(t)))}</span>${series(t)}${t.thumb_idea ? `<span class="fxpill th">Thumbnail: ${esc(t.thumb_idea)}</span>` : ""}${source(t)}${t.checks && t.checks.ok ? `<span class="fxpill chk" title="${esc((t.checks.warnings || []).join(" "))}">✓ Checked${t.checks.quality ? " · " + t.checks.quality + "/10" : ""}</span>` : ""}`;
    const dateBlock = t => { const d = fxDate(t.slot); return d ? `<div class="fxdate ${t.slot < today ? "late" : ""}"><small>${fxFmt(d, {weekday: "short"})}</small><b>${fxFmt(d, {day: "numeric"})}</b><small>${fxFmt(d, {month: "short"})}</small></div>` : `<div class="fxdate none"><small>no</small><b>–</b><small>day</small></div>`; };
    const acts = t => ({
      proposed: `<button class="pri fl_ok" title="Approve">Approve</button><button class="fl_no" title="Reject">Reject</button>`,
      approved: `<button class="pri fl_make">Make now</button>`,
      making: `<span class="muted"><span class="spin" style="display:inline-block;vertical-align:middle;width:15px;height:15px;border-width:2px"></span> working…</span>`,
      done: t.project_id ? `<a class="btn" href="#/projects/${t.project_id}">Open project</a>` : `<a class="btn" href="#/videos">My videos</a>`,
      script_ready: `<button class="pri fl_read">Read the script</button>`, held: `<button class="pri fl_read">See why</button><button class="fl_no">Reject</button>`,
      failed: `<button class="pri fl_make">Try again</button>`, rejected: `<button class="fl_back">Bring back</button>`}[t.status] || "");
    const dateIn = t => ["making", "done"].includes(t.status) ? "" : `<label class="fxdin" title="Change the day"><input type="date" class="fl_date" min="${today}" value="${t.slot || ""}">${fxSvg("cal")}</label>`;
    const topicCard = t => `<article class="fxtopic st-${t.status}" data-id="${t.id}">${dateBlock(t)}<div class="fxtbody"><div class="fxttl"><b>${esc(t.title)}</b>${fxBadge(t.status)}</div>
        ${t.hook ? `<p class="fxhook">“${esc(t.hook)}”</p>` : (t.angle ? `<p class="fxhook">${esc(t.angle)}</p>` : "")}<div class="fxmeta">${chips(t)}</div>${t.error ? `<div class="flerr">${esc(t.error)}</div>` : ""}${t.status === "held" && t.checks ? `<div class="fxwhy">${(t.checks.reasons || []).map(r => `<span>⚠ ${esc(r)}</span>`).join("")}</div>` : ""}</div>
        <div class="fxtact">${acts(t)}${dateIn(t)}${["making", "done"].includes(t.status) ? "" : `<button class="fl_del fxx" title="Remove">✕</button>`}</div></article>`;
    const mini = t => `<article class="fxmini st-${t.status}" data-id="${t.id}"><b>${esc(t.title)}</b><div class="fxmeta"><span class="fxpill ft-${tf(t)}">${esc(fmtName(tf(t)))}</span>${t.slot ? `<span class="fxpill th">${fxFmt(fxDate(t.slot), {day: "numeric", month: "short"})}</span>` : ""}${t.series ? `<span class="fxpill ser">${t.series.part}/${t.series.parts}</span>` : ""}</div>${t.error ? `<div class="flerr">${esc(t.error)}</div>` : ""}<div class="fxtact">${acts(t)}${["making", "done"].includes(t.status) ? "" : `<button class="fl_del fxx" title="Remove">✕</button>`}</div></article>`;
    const kpi = (ic, n, l, tone) => `<div class="fxkpi ${tone || ""}"><span class="fxic">${fxSvg(ic)}</span><div><b>${n}</b><span>${l}</span></div></div>`;
    /* calendar: grouped by week */
    const dated = D.topics.filter(t => t.slot && !["rejected"].includes(t.status)), undated = D.topics.filter(t => !t.slot && !["rejected"].includes(t.status));
    const weeksMap = new Map();
    dated.forEach(t => { const k = fxMonday(fxDate(t.slot)).toISOString().slice(0, 10); (weeksMap.get(k) || weeksMap.set(k, []).get(k)).push(t); });
    const thisMon = fxMonday(fxDate(today)).toISOString().slice(0, 10), nextMon = new Date(fxDate(thisMon).getTime() + 7 * 864e5).toISOString().slice(0, 10);
    const wname = k => k === thisMon ? "This week" : k === nextMon ? "Next week" : "Week of " + fxFmt(fxDate(k), {day: "numeric", month: "short"});
    const calendar = `<div class="fxbar2"><div class="fxbar2l"><b>Calendar</b><span class="muted">${p.per_week} a week · ${p.days.map(i => FX_DAYS[i]).join(", ")}</span></div>
        <div class="fxbar2r"><label class="fxsw ${(p.research || {}).free ? "" : "off"}" title="${(p.research || {}).free ? "Factual videos are based on researched ideas with a source page" : "Run the research first (Research tab)"}"><input type="checkbox" id="fp_useres" ${(p.research || {}).free ? "" : "disabled"}><span>Use researched ideas${(p.research || {}).free ? ` (${p.research.free})` : ""}</span></label><select id="fp_weeks" class="nopk"><option value="2">2 weeks</option><option value="4" selected>4 weeks</option><option value="6">6 weeks</option></select><button class="pri" id="fp_cal">${fxSvg("spark")}<span>Fill the calendar</span></button>${T("proposed").length ? `<button id="fp_all">Approve all (${T("proposed").length})</button>` : ""}</div></div>
      ${[...weeksMap.keys()].sort().map(k => `<section class="fxweek"><h3>${wname(k)}</h3>${weeksMap.get(k).map(topicCard).join("")}</section>`).join("")}
      ${undated.length ? `<section class="fxweek"><h3>No day yet</h3>${undated.map(topicCard).join("")}</section>` : ""}
      ${!dated.length && !undated.length ? `<div class="fxempty">${fxSvg("cal")}<b>Your calendar is empty</b><span>Press <b>Fill the calendar</b> and the AI plans the next weeks: dated topics, formats that take turns, series, a hook and thumbnail words for each. You approve what you like.</span></div>` : ""}`;
    /* board */
    const col = (title, list, ic) => `<section class="fxcol"><h3>${fxSvg(ic)}<span>${title}</span><i>${list.length}</i></h3>${list.map(mini).join("") || `<div class="fxcolempty">Nothing here</div>`}</section>`;
    const board = `<div class="fxboard">${col("Waiting for you", T("proposed"), "inbox")}${col("Approved", T("approved"), "tips")}${col("Needs your check", [...T("script_ready"), ...T("held")], "facts")}${col("Being made", T("making"), "clock")}${col("Made", T("done"), "film")}</div>
      ${T("failed").length ? `<h3 class="fxh3">Did not work</h3><div class="fxboard one">${T("failed").map(mini).join("")}</div>` : ""}${T("rejected").length ? `<h3 class="fxh3">Rejected</h3><div class="fxboard one">${T("rejected").map(mini).join("")}</div>` : ""}`;
    /* settings */
    const settings = `<section class="card fxform"><div class="grid g2" style="gap:0 18px"><div><label>Name</label><input id="ps_name" maxlength="50" value="${esc(p.name)}"></div><div><label>About</label><input id="ps_niche" maxlength="80" value="${esc(p.niche)}"></div></div>
      <label>Kinds of video</label>${fxFormatTiles(D, p.formats)}<label>Days of the week</label>${fxDayChips(p.days)}<label>Tone</label>${fxToneChips(D, p.tone)}<label>How much do you want to check?</label>${fxControlTiles(p.control, !!p.sensitive)}${fxExtras(D, voices, p)}
      <label class="pjchk" style="margin:16px 0 4px"><input type="checkbox" id="ps_auto" ${p.auto_make ? "checked" : ""} ${p.sensitive ? "disabled" : ""}><span>Make each approved topic by itself on its day</span></label>
      <div class="help" style="margin:0 0 14px">${p.sensitive ? "Not available for a sensitive subject." : "Topics with a day are made on that day, one at a time. It stops by itself if you run out of tokens or approved topics. Videos still wait for you before they are published."}</div>
      <div class="row" style="gap:10px"><button class="pri" id="ps_save">Save</button><button id="ps_pause">${p.status === "paused" ? "Resume the plan" : "Pause the plan"}</button><button class="dng" id="ps_del">Delete the plan</button></div></section>`;
    const R = p.research || {}, RS = p.research_state || {};
    const idea = i => `<article class="fxidea ${i.used ? "used" : ""}" data-id="${i.id}"><div class="grow"><b>${esc(i.title)}</b>${i.angle ? `<p>${esc(i.angle)}</p>` : ""}<blockquote><a href="${esc(i.url)}" target="_blank" rel="noopener noreferrer">${esc(i.host)} ↗</a> “${esc(i.note)}”</blockquote></div>
        <div class="fxtact">${i.used ? `<span class="badge uploaded">used</span>` : `<button class="pri fl_use">Use as a topic</button><button class="fl_drop fxx" title="Remove this idea">✕</button>`}</div></article>`;
    const research = `<section class="card fxform fxres"><div class="fxbar2" style="margin:0"><div class="fxbar2l"><b>Research with sources</b><span class="muted">The AI searches the web and finds ideas backed by real pages. An idea whose page the AI did not really open is thrown away.</span></div>
        <div class="fxbar2r"><button class="pri" id="fp_research" ${RS.status === "running" ? "disabled" : ""}>${fxSvg("search")}<span>${RS.status === "running" ? "Researching…" : R.at ? "Research again" : "Research now"}</span></button></div></div>
        <div class="muted" style="margin-top:8px">Costs about 3 tokens when it works (free for the owner). It can take a few minutes: you can leave this page.</div>
        ${RS.status === "running" ? `<div class="fxrun"><span class="spin"></span><span>Searching the web and reading pages…</span></div>` : ""}
        ${RS.status === "error" ? `<div class="coalert" style="margin-top:12px"><b>The research did not work.</b> ${esc(RS.error || "")}</div>` : ""}</section>
      ${R.summary ? `<section class="card fxform"><div class="sechead"><h2>What is trending now</h2><span class="muted">${esc(R.who)} · ${R.pages} page${R.pages === 1 ? "" : "s"} read${R.dropped ? ` · ${R.dropped} idea${R.dropped === 1 ? "" : "s"} thrown away (no real source)` : ""}${R.at ? " · " + when(R.at) : ""}</span></div>
        <p style="margin:0 0 10px">${esc(R.summary)}</p><div class="fxchips" style="margin:0">${(R.themes || []).map(t => `<span class="fxpill ser">${esc(t)}</span>`).join("")}</div></section>` : ""}
      ${(R.ideas || []).length ? `<div class="fxbar2" style="margin-top:6px"><div class="fxbar2l"><b>Ideas with a source</b><span class="muted">${R.free} not used yet</span></div></div>${R.ideas.map(idea).join("")}` : (RS.status === "running" ? "" : `<div class="fxempty">${fxSvg("search")}<b>No researched ideas yet</b><span>Press <b>Research now</b>. Then turn on <b>Use researched ideas</b> when you fill the calendar, so every factual video comes with its source.</span></div>`)}`;
    const H = D.health || {}, healthCard = H.score === null || H.score === undefined ? `<div class="fxhealth new"><span>Variety</span><b>Not enough videos yet to judge</b></div>`
      : `<div class="fxhealth ${H.level}"><div class="fxhl"><span>Channel variety</span><b>${H.score}<small>/100</small></b><em>${{good: "Good", ok: "Could be more varied", low: "Looks mass-produced"}[H.level] || ""}</em></div><div class="fxbar"><i style="width:${H.score}%"></i></div>${(H.warnings || []).length ? `<ul>${H.warnings.map(w => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}</div>`;
    const results = RES ? fxResults(RES, D, fmtName, BUD) : "";
    const budgetTab = tab === "budget" && BUD ? fxBudget(BUD, p) : "";
    const tabs = [["calendar", "Calendar", "cal"], ["research", "Research", "search"], ["results", "Results", "chart"], ["budget", "Budget", "coin"], ["board", "Board", "board"], ["settings", "Settings", "gear"]];
    $("#fp_page").innerHTML = `<p style="margin:0 0 8px"><a href="#/faceless">← Faceless channels</a></p>
      <section class="fxhead ft-${p.format}"><div class="fxheadl"><span class="fxic big">${fxSvg(p.format)}</span><div><h1>${esc(p.name)} <i class="betatag big">Beta</i></h1>
        <p>${esc(p.niche)} · ${p.formats.map(fmtName).join(" + ")} · ${p.seconds}s ${p.status === "paused" ? '· <span class="badge declined">paused</span>' : ""}${p.auto_make ? ' · <span class="badge running">auto</span>' : ""}</p></div></div>
        <div class="fxheadr"><button id="fx_addtoggle">＋ Add a topic</button></div></section>
      <div class="fxadd" id="fx_addbox" ${keepOpen ? "" : "hidden"}><input id="fp_own" maxlength="70" placeholder="Write your own topic, for example: Why the Moon is slowly drifting away" value="${esc(keepText)}"><button class="pri" id="fp_add">Add and approve</button><button id="fp_sug">${fxSvg("spark")}<span>Suggest a few ideas</span></button></div>
      ${p.sensitive ? `<div class="fxnote warn">${fxSvg("facts")}<span><b>Sensitive subject: ${esc(p.sensitive)}.</b> A wrong claim here can hurt people. The AI gives only well-known general information, never advice, and videos are never made by themselves. Read every script and video before you publish.</span></div>` : ""}
      <div class="fxkpis wide">${kpi("inbox", T("proposed").length, "waiting for you", T("proposed").length ? "warn" : "")}${kpi("tips", T("approved").length, "approved")}${kpi("clock", T("making").length, "being made")}${kpi("film", T("done").length, "made")}${T("script_ready").length + T("held").length ? kpi("facts", T("script_ready").length + T("held").length, "need your check", "warn") : ""}${T("failed").length ? kpi("facts", T("failed").length, "did not work", "bad") : ""}</div>${healthCard}
      <div class="fxtabs" role="tablist">${tabs.map(([id, t, ic]) => `<button class="${tab === id ? "on" : ""}" data-tab="${id}">${fxSvg(ic)}<span>${t}</span></button>`).join("")}</div>
      <div id="fx_tab">${tab === "calendar" ? calendar : tab === "research" ? research : tab === "results" ? results : tab === "budget" ? budgetTab : tab === "board" ? board : settings}</div>`;
    document.querySelectorAll(".fxtabs button").forEach(b => b.onclick = () => { tab = b.dataset.tab; history.replaceState(null, "", `#/faceless/${pid}/${tab}`); draw(); });
    $("#fx_addtoggle").onclick = () => { $("#fx_addbox").hidden = !$("#fx_addbox").hidden; if (!$("#fx_addbox").hidden) $("#fp_own").focus(); };
    const act = (sel, fn) => document.querySelectorAll(sel).forEach(b => b.onclick = guard(async () => fn(b.closest("[data-id]").dataset.id, b)));
    const st = (id, status) => api(`/api/faceless/topics/${id}/status`, {method: "POST", body: {status}});
    act(".fl_ok", async id => { await st(id, "approved"); draw(); });
    act(".fl_no", async id => { await st(id, "rejected"); draw(); });
    act(".fl_back", async id => { await st(id, "proposed"); draw(); });
    act(".fl_del", async id => { await api(`/api/faceless/topics/${id}`, {method: "DELETE"}); draw(); });
    act(".fl_make", async (id, b) => {
      if (!confirm("Make this video now? It is made like a story video and costs tokens (free for the owner)." + (p.sensitive ? "\n\nThis is a sensitive subject: read the script and the video carefully before you publish." : ""))) return;
      b.disabled = true; b.textContent = "Starting…";
      try { const r = await api(`/api/faceless/topics/${id}/make`, {method: "POST"}); toast(r.status === "making" ? "Started. It takes a few minutes." : r.status === "held" ? "Held back by the checks. Open it to see why." : "The script is ready for you to read.", r.status === "held"); } catch (e) { b.disabled = false; throw e; } finally { draw(); }
    });
    act(".fl_read", id => openScript(D.topics.find(x => x.id === id), draw));
    act(".fl_use", async id => { await api(`/api/faceless/plans/${pid}/ideas/${id}/use`, {method: "POST"}); toast("Added as an approved topic"); draw(); });
    act(".fl_drop", async id => { await api(`/api/faceless/plans/${pid}/ideas/${id}`, {method: "DELETE"}); draw(); });
    if ($("#fp_refresh")) $("#fp_refresh").onclick = guard(async () => {
      const b = $("#fp_refresh"); b.disabled = true; b.querySelector("span").textContent = "Reading YouTube…";
      try { const r = await api(`/api/faceless/plans/${pid}/results/refresh`, {method: "POST"}); toast(r.refresh.message || "Done", !r.refresh.ok); } finally { draw(); }
    });
    if ($("#fb_save")) $("#fb_save").onclick = guard(async () => {
      const v = $("#fb_weekly").value.trim();
      if (v !== "" && !/^\d+$/.test(v)) throw new Error("Type a whole number of tokens, or leave it empty for no limit.");
      await api("/api/faceless/plans/" + pid, {method: "PATCH", body: {weekly_budget: v === "" ? 0 : +v, pause_on_bad: $("#fb_bad").checked}}); toast("Budget saved"); draw();
    });
    if ($("#fp_research")) $("#fp_research").onclick = guard(async () => { await api(`/api/faceless/plans/${pid}/research`, {method: "POST"}); draw(); });
    if (prevRes === "running" && RS.status === "done") toast("Research finished: " + (R.ideas || []).length + " ideas with a source");
    if (prevRes === "running" && RS.status === "error") toast("The research did not work", true);
    prevRes = RS.status || null;
    document.querySelectorAll(".fl_date").forEach(i => i.onchange = guard(async () => { await api(`/api/faceless/topics/${i.closest("[data-id]").dataset.id}`, {method: "PATCH", body: {slot: i.value}}); toast(i.value ? "Day changed" : "Day cleared"); draw(); }));
    $("#fp_add").onclick = guard(async () => { await api(`/api/faceless/plans/${pid}/topics`, {method: "POST", body: {title: $("#fp_own").value}}); toast("Topic added and approved"); $("#fp_own").value = ""; draw(); });
    $("#fp_own").onkeydown = e => { if (e.key === "Enter") $("#fp_add").click(); };
    $("#fp_sug").onclick = guard(async () => {
      const b = $("#fp_sug"); b.disabled = true; b.querySelector("span").textContent = "Thinking…";
      try { const r = await api(`/api/faceless/plans/${pid}/propose`, {method: "POST", body: {n: 6}}); toast(`${r.added} ideas added`); } finally { draw(); }
    });
    if ($("#fp_cal")) {
      $("#fp_weeks").value = String(weeks); $("#fp_weeks").onchange = () => { weeks = +$("#fp_weeks").value; };
      $("#fp_useres").checked = useRes && !$("#fp_useres").disabled; $("#fp_useres").onchange = () => { useRes = $("#fp_useres").checked; };
      $("#fp_cal").onclick = guard(async () => {
        const b = $("#fp_cal"); b.disabled = true; b.querySelector("span").textContent = "Planning…";
        try { const r = await api(`/api/faceless/plans/${pid}/calendar`, {method: "POST", body: {weeks, research: $("#fp_useres").checked}}); toast(`${r.added} topics planned${r.series ? `, ${r.series} series` : ""}${r.sourced ? `, ${r.sourced} with a source` : ""}${r.auto_approved ? `, ${r.auto_approved} approved by the studio` : ""}`); } finally { draw(); }
      });
      if ($("#fp_all")) $("#fp_all").onclick = guard(async () => { const r = await api(`/api/faceless/plans/${pid}/approve-all`, {method: "POST"}); toast(`${r.approved} approved`); draw(); });
    }
    if (tab === "settings") {
      fxWireForm($("#fx_tab"));
      $("#ps_save").onclick = guard(async () => {
        await api(`/api/faceless/plans/${pid}`, {method: "PATCH", body: {name: $("#ps_name").value, niche: $("#ps_niche").value, ...fxReadForm($("#fx_tab")), auto_make: $("#ps_auto").checked}}); toast("Saved"); draw();
      });
      $("#ps_pause").onclick = guard(async () => { await api(`/api/faceless/plans/${pid}`, {method: "PATCH", body: {status: p.status === "paused" ? "active" : "paused"}}); draw(); });
      $("#ps_del").onclick = guard(async () => { if (!confirm("Delete this plan and all its topics? Videos already made are kept.")) return; await api(`/api/faceless/plans/${pid}`, {method: "DELETE"}); location.hash = "#/faceless"; });
    }
    stopTimer();
    if (T("making").length || RS.status === "running") timer = setInterval(() => { if ($("#fp_page") && !document.activeElement.matches("input, select, textarea")) draw(); }, RS.status === "running" ? 3000 : 8000);
  });
  await draw();
}

/* ---- the script reader: read, change, check, and decide */
function openScript(t, done) {
  if (!t || !t.script) return;
  const held = t.status === "held", ck = t.checks || {};
  const ov = document.createElement("div"); ov.className = "fxmodal";
  const words = s => (s.trim().match(/\S+/g) || []).length;
  ov.innerHTML = `<div class="fxmbox" role="dialog" aria-modal="true"><div class="fxmhead"><div><span class="muted">${held ? "Held by the checks" : "Waiting for you"}</span><h2>${esc(t.script.title || t.title)}</h2></div><button class="fxx" id="m_x" title="Close">✕</button></div>
    <div class="fxck ${ck.ok ? "ok" : "bad"}">${ck.ok ? `<b>✓ The checks passed</b>${ck.quality ? ` · writing ${ck.quality}/10 · fact risk ${esc(ck.risk || "")}` : ""}` : `<b>⚠ Why it was held</b><ul>${(ck.reasons || []).map(r => `<li>${esc(r)}</li>`).join("")}</ul>`}
      ${(ck.warnings || []).length ? `<div class="muted" style="margin-top:6px">${ck.warnings.map(esc).join(" · ")}</div>` : ""}</div>
    ${(t.sources || []).length ? `<div class="muted" style="margin:10px 0 0">Source: ${t.sources.map(x => `<a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.host)} ↗</a> “${esc(x.note)}”`).join(" · ")}</div>` : ""}
    <label style="margin-top:14px">The script the narrator will read <span class="muted">(you can change it)</span></label><textarea id="m_text" rows="11">${esc(t.script.text)}</textarea>
    <div class="muted" id="m_count" style="margin:4px 0 14px"></div>
    <div class="row" style="gap:10px;flex-wrap:wrap"><button class="pri" id="m_go">${held ? "Make it anyway" : "Make the video"}</button><button id="m_again">Write it again</button><button class="dng" id="m_no">Reject the topic</button></div></div>`;
  document.body.appendChild(ov);
  const close = () => { ov.remove(); document.removeEventListener("keydown", onKey); }, onKey = e => { if (e.key === "Escape") close(); };
  document.addEventListener("keydown", onKey);
  const cnt = () => { const n = words(ov.querySelector("#m_text").value); ov.querySelector("#m_count").textContent = `${n} words · about ${Math.round(n / 2.4)} seconds`; };
  ov.querySelector("#m_text").oninput = cnt; cnt();
  ov.querySelector("#m_x").onclick = close; ov.addEventListener("mousedown", e => { if (e.target === ov) close(); });
  ov.querySelector("#m_go").onclick = guard(async () => {
    if (held && !confirm("The checks held this script back. Make the video anyway?")) return;
    const b = ov.querySelector("#m_go"); b.disabled = true; b.textContent = "Starting…";
    try { await api(`/api/faceless/topics/${t.id}/script`, {method: "POST", body: {text: ov.querySelector("#m_text").value}}); toast("Started. It takes a few minutes."); close(); done(); } catch (e) { b.disabled = false; b.textContent = held ? "Make it anyway" : "Make the video"; throw e; }
  });
  ov.querySelector("#m_again").onclick = guard(async () => { const b = ov.querySelector("#m_again"); b.disabled = true; b.textContent = "Writing…"; try { await api(`/api/faceless/topics/${t.id}/rewrite`, {method: "POST"}); toast("Written again"); close(); done(); } catch (e) { b.disabled = false; b.textContent = "Write it again"; throw e; } });
  ov.querySelector("#m_no").onclick = guard(async () => { await api(`/api/faceless/topics/${t.id}/status`, {method: "POST", body: {status: "rejected"}}); close(); done(); });
}

/* ---- Results: what happened to the videos of a plan on YouTube */
function fxResults(R, D, fmtName, B) {
  const n = v => v === null || v === undefined ? "–" : Number(v).toLocaleString();
  const pct = v => v === null || v === undefined ? "–" : Math.round(v) + "%";
  const refresh = `<button id="fp_refresh" class="pri">${fxSvg("spark")}<span>Refresh from YouTube</span></button>`;
  const f = R.funnel || {};
  const funnel = `<div class="fxfunnel"><span><b>${f.made || 0}</b> made</span><i>›</i><span><b>${f.waiting || 0}</b> waiting for you in My videos</span><i>›</i><span><b>${f.published || 0}</b> published</span><i>›</i><span><b>${f.with_numbers || 0}</b> with numbers</span></div>`;
  const msg = (ic, title, text, extra) => `<div class="fxempty">${fxSvg(ic)}<b>${title}</b><span>${text}</span>${extra || ""}</div>${funnel}`;
  if (R.state === "no_channel") return msg("chart", "Connect your YouTube channel", "Results come from YouTube, so the channel that publishes these videos has to be connected.", `<a class="btn pri" href="#/profile/connections">Open Connections</a>`);
  if (R.state === "no_permission") return msg("chart", "Allow YouTube Analytics", "YouTube only shares views and watch time when you allow it (a separate, read-only permission).", `<a class="btn pri" href="#/settings/growth">Allow it in Settings</a>`);
  if (R.state === "nothing_published") return msg("film", "Nothing is published yet", "Finished videos wait in My videos until you publish them. Results appear here a day after a video is on YouTube.");
  if (R.state === "waiting_for_numbers") return msg("clock", "Waiting for the first numbers", "YouTube needs about a day before a video has results. The studio reads them every few hours, or you can read them now.", refresh);
  const T = R.totals, kpi = (ic, v, l) => `<div class="fxkpi"><span class="fxic">${fxSvg(ic)}</span><div><b>${v}</b><span>${l}</span></div></div>`;
  const num = R.videos.filter(v => v.views !== null && v.views !== undefined), mx = Math.max(1, ...num.map(v => v.views));
  const chart = `<div class="fxchart" role="img" aria-label="Views of each published video">${num.map(v => `<div class="fxcbar ft-${v.format}" title="${esc(v.title)}: ${n(v.views)} views"><i style="height:${Math.max(4, Math.round(100 * v.views / mx))}%"></i><small>${v.published ? v.published.slice(5) : ""}</small></div>`).join("")}</div>`;
  const ins = [...R.warnings.map(w => ({kind: "warn", text: w})), ...R.insights];
  const insights = ins.length ? `<ul class="fxins">${ins.map(i => `<li class="${i.kind}"><span>${i.kind === "warn" ? "⚠" : i.kind === "good" ? "✓" : "ℹ"}</span>${esc(i.text)}</li>`).join("")}</ul>` : `<p class="muted" style="margin:0">${esc(R.note || "No clear pattern yet. It is shown when one kind of video clearly does better than another.")}</p>`;
  const gcard = (title, list, fmtFn) => list.length ? `<section class="card fxgcard"><h3>${title}</h3>${list.map(g => `<div class="fxg"><div class="fxgn"><b>${esc(fmtFn ? fmtFn(g.name) : g.name)}</b><span>${g.videos} video${g.videos === 1 ? "" : "s"}</span></div><div class="fxbar"><i style="width:${Math.min(100, g.avp || 0)}%"></i></div><div class="fxgv"><span>${pct(g.avp)} watched</span><span>${n(g.views)} views</span></div></div>`).join("")}</section>` : "";
  const rowsHtml = R.videos.filter(v => v.state !== "making").slice().sort((a, b) => (b.avp ?? -1) - (a.avp ?? -1)).map(v => `<tr><td><b>${esc(v.title)}</b><div class="muted">${v.published || (v.state === "waiting" ? "waiting for you in My videos" : "")}</div></td><td><span class="fxpill ft-${v.format}">${esc(fmtName(v.format))}</span></td><td>${n(v.views)}</td><td>${pct(v.avp)}</td><td>${pct(v.stayed)}</td><td>${n(v.likes)}</td><td>${v.youtube_url ? `<a href="${esc(v.youtube_url)}" target="_blank" rel="noopener noreferrer">Open ↗</a>` : ""}</td></tr>`).join("");
  return `<div class="fxbar2"><div class="fxbar2l"><b>Results</b><span class="muted">What happened on YouTube. Numbers are read every few hours.</span></div><div class="fxbar2r">${refresh}</div></div>${funnel}
    <div class="fxkpis wide">${kpi("film", n(T.views), "total views")}${kpi("chart", n(T.avg_views), "views per video")}${kpi("clock", pct(T.avp), "of a video watched")}${kpi("tips", pct(T.stayed), "stayed to watch")}${kpi("inbox", n(T.likes), "likes")}${B && B.per_1k_views ? kpi("coin", B.per_1k_views, "tokens per 1,000 views") : ""}${B && B.avg_video ? kpi("coin", B.avg_video, "tokens per video") : ""}</div>
    <section class="card fxform"><div class="sechead"><h2>Views of each video</h2><span class="muted">oldest to newest</span></div>${chart}</section>
    <section class="card fxform"><div class="sechead"><h2>What the numbers say</h2><span class="muted">A suggestion from your own videos, not a promise</span></div>${insights}${R.state === "ok" && !R.note ? `<p class="muted" style="margin:12px 0 0">The next topic ideas and the next calendar are told what worked here.</p>` : ""}</section>
    <p class="muted" style="margin:6px 2px 10px">The groups below mix different kinds of videos, so read them as hints, not as proof.</p><div class="fxgroups">${gcard("Kind of video", R.groups.format, fmtName)}${gcard("Series or single", R.groups.series)}${gcard("Source page", R.groups.source)}${gcard("Day posted", R.groups.weekday)}</div>
    <section class="card fxform"><div class="sechead"><h2>All videos</h2><span class="muted">best watched first</span></div><div style="overflow-x:auto"><table><thead><tr><th>Video</th><th>Kind</th><th>Views</th><th>Watched</th><th>Stayed</th><th>Likes</th><th></th></tr></thead><tbody>${rowsHtml}</tbody></table></div></section>`;
}

/* ---- Budget: what the plan costs, a weekly limit, and what a video costs next to its views */
function fxBudget(B, p) {
  const t = v => v === null || v === undefined ? "–" : (Math.round(v * 10) / 10).toLocaleString();
  const kpi = (ic, v, l, tone) => `<div class="fxkpi ${tone || ""}"><span class="fxic">${fxSvg(ic)}</span><div><b>${v}</b><span>${l}</span></div></div>`;
  const hot = B.weekly && B.pct >= 80;
  const bar = B.weekly ? `<div class="fxbar fxbud ${hot ? "hot" : ""}"><i style="width:${B.pct}%"></i></div><div class="fxbudl"><span>${t(B.spent_week)} of ${t(B.weekly)} tokens used this week</span><span>${t(B.left)} left · starts again Monday</span></div>` : `<p class="muted" style="margin:0">No weekly limit is set. This week the plan used ${t(B.spent_week)} tokens.</p>`;
  const mx = Math.max(1, ...B.weeks.map(w => w.total));
  const chart = `<div class="fxchart" role="img" aria-label="Tokens used each week">${B.weeks.map((w, i) => `<div class="fxcbar" title="Week of ${w.start}: ${t(w.total)} tokens"><i style="height:${Math.max(3, Math.round(100 * w.total / mx))}%;${i === B.weeks.length - 1 ? "" : "opacity:.7"}"></i><small>${w.start.slice(5)}</small></div>`).join("")}</div>`;
  const kinds = Object.values(B.by_kind), tot = Math.max(1, kinds.reduce((a, k) => a + k.tokens, 0));
  const split = kinds.map(k => `<div class="fxg"><div class="fxgn"><b>${esc(k.name)}</b><span>${t(k.tokens)} tokens</span></div><div class="fxbar"><i style="width:${Math.round(100 * k.tokens / tot)}%"></i></div></div>`).join("");
  const money = B.token_usd && B.avg_video ? ` (about $${(B.avg_video * B.token_usd).toFixed(2)} per video at your token price)` : "";
  return `<div class="fxbar2"><div class="fxbar2l"><b>Budget</b><span class="muted">What this plan costs. The prices are the studio's token prices.</span></div></div>
    <div class="fxkpis wide">${kpi("coin", t(B.spent_week), "tokens this week", hot ? "warn" : "")}${kpi("film", t(B.avg_video || B.next_video), B.avg_video ? "tokens per video (average)" : "tokens per video (estimate)")}${B.runway === null || B.runway === undefined ? kpi("tips", "free", "owner: nothing is charged") : kpi("tips", B.runway, "videos your tokens can pay for", B.runway < 2 ? "bad" : "")}${B.per_1k_views ? kpi("chart", t(B.per_1k_views), "tokens per 1,000 views") : kpi("chart", "–", "tokens per 1,000 views (needs results)")}</div>
    <section class="card fxform"><div class="sechead"><h2>Weekly limit</h2><span class="muted">Monday to Sunday</span></div>${bar}
      <div class="grid g2" style="gap:0 18px;margin-top:14px"><div><label for="fb_weekly">Most tokens this plan may use each week</label><input id="fb_weekly" inputmode="numeric" placeholder="No limit" value="${B.weekly || ""}"><div class="help">When the next video would go over, it is not made (nothing is charged) and automatic making waits for next week. Leave empty for no limit.${B.next_video ? ` One video costs about ${t(B.next_video)}.` : ""}</div></div></div>
      <label class="pjchk" style="margin:12px 0 4px"><input type="checkbox" id="fb_bad" ${B.pause_on_bad ? "checked" : ""}><span>Pause automatic making by itself when views are falling</span></label>
      <div class="help" style="margin:0 0 14px">It looks at your last videos in the Results tab (needs 6 videos with numbers). You get a message and can switch it on again.</div>
      <button class="pri" id="fb_save">Save</button></section>
    <div class="fxgroups"><section class="card fxgcard"><h3>Where the tokens went</h3>${split}<p class="muted" style="margin:6px 0 0">All time: ${t(B.spent_total)} tokens${money}. A video that failed is refunded and not counted.</p></section>
      <section class="card fxgcard"><h3>Last 8 weeks</h3>${chart}</section></div>`;
}
