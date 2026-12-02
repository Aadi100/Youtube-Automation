/* Faceless channels (BETA): a channel plan is one niche and one kind of video; the AI suggests topics, you approve them, and each approved topic is made as an AI Short. */
"use strict";
const FL_STATUS = {proposed: ["waiting for you", "pending"], approved: ["approved", "uploaded"], making: ["being made", "running"], done: ["made", "uploaded"], failed: ["did not work", "failed"], rejected: ["rejected", "declined"]};
const flBadge = s => `<span class="badge ${(FL_STATUS[s] || ["", ""])[1]}">${esc((FL_STATUS[s] || [s])[0])}</span>`;

function addFacelessMenu() {
  api("/api/faceless").then(d => {
    if (!d.allowed || document.querySelector('#nav a[data-r="faceless"]')) return;
    const anchor = document.querySelector('#nav a[data-r="social"]'); if (!anchor) return;
    anchor.insertAdjacentHTML("afterend", `<a href="#/faceless" data-r="faceless">${svg("faceless")}<span>Faceless <i class="betatag">Beta</i></span></a>`);
  }).catch(() => {});
}

async function faceless() {
  const sub = location.hash.split("/")[2] || "";
  if (sub) return facelessPlan(sub);
  $("#main").innerHTML = `<h1>Faceless channels <i class="betatag big">Beta</i></h1><div id="fl_body"><p class="muted">Loading…</p></div>`;
  const D = await api("/api/faceless");
  const body = $("#fl_body");
  if (!D.allowed) { body.innerHTML = `<div class="card">Faceless channels are in beta and not open for your account yet.</div>`; return; }
  const voices = await api("/api/voices").catch(() => []);
  const sel = (id, opts, cur) => `<select id="${id}" class="nopk">${opts.map(([v, t]) => `<option value="${esc(v)}" ${cur === v ? "selected" : ""}>${esc(t)}</option>`).join("")}</select>`;
  const genreName = {scary: "Scary", what_if: "What if…", mystery: "Mystery", funny: "Funny", motivation: "Motivation", history: "History"};
  const card = p => `<article class="card flplan" data-id="${p.id}"><div class="sechead"><h2>${esc(p.name)}</h2><span>${p.status === "paused" ? `<span class="badge declined">paused</span>` : ""}${p.sensitive ? ` <span class="badge pending">sensitive: ${esc(p.sensitive)}</span>` : ""}${p.auto_make ? ` <span class="badge running">auto</span>` : ""}</span></div>
      <p class="muted" style="margin:0 0 10px">${esc(p.niche)} · ${esc((D.formats.find(f => f.id === p.format) || {}).name || p.format)} · ${p.seconds}s · ${p.per_week}/week</p>
      <div class="flchips"><span>${p.counts.proposed} waiting</span><span>${p.counts.approved} approved</span><span>${p.counts.making} being made</span><span>${p.counts.done} made</span>${p.counts.failed ? `<span class="bad">${p.counts.failed} failed</span>` : ""}</div>
      <div class="row" style="margin-top:14px"><a class="btn pri" href="#/faceless/${p.id}">Open</a></div></article>`;
  body.innerHTML = `
    <div class="card flbeta"><b>This is a beta.</b> The studio makes vertical AI Shorts (AI pictures, a narrator, captions, music) from topics that <b>you approve</b>, and nothing is published by itself: videos wait in My videos like any other. YouTube can stop paying channels that post many near-identical AI videos, so keep the topics varied, check every video, and label realistic AI content. There are no stock clips in the beta.</div>
    ${D.owner ? `<section class="card" style="margin:16px 0"><div class="row" style="gap:16px;align-items:center;flex-wrap:wrap"><div style="flex:1;min-width:240px"><b>Who can use the beta</b><div class="muted">Only you can see it now. Open it to every member when you are happy with it.</div></div>
      <select id="fl_mode" class="nopk"><option value="owner" ${D.mode === "owner" ? "selected" : ""}>Only me (the owner)</option><option value="all" ${D.mode === "all" ? "selected" : ""}>Everybody</option></select></div></section>` : ""}
    <div class="flgrid">${D.plans.map(card).join("") || `<section class="card"><p class="muted" style="margin:0">No channel plan yet. Create your first one below.</p></section>`}</div>
    <section class="card" style="margin-top:18px" id="fl_new"><div class="sechead"><h2>New channel plan</h2><span class="muted">${D.plans.length} of ${D.max_plans}</span></div>
      <div class="grid g2" style="gap:0 16px">
        <div><label>Name</label><input id="np_name" maxlength="50" placeholder="e.g. Space Facts Daily"></div>
        <div><label>What is it about? (any topic)</label><input id="np_niche" maxlength="80" placeholder="e.g. space facts, cooking tips, scary stories"></div>
        <div><label>Kind of video</label>${sel("np_format", D.formats.map(f => [f.id, f.name]), "facts")}<div class="help" id="np_fhelp"></div></div>
        <div id="np_genre_box" hidden><label>Story genre</label>${sel("np_genre", D.genres.map(g => [g, genreName[g] || g]), "mystery")}</div>
        <div><label>Tone</label>${sel("np_tone", Object.entries(D.tones).map(([k, v]) => [k, v[0].toUpperCase() + v.slice(1)]), "friendly")}</div>
        <div><label>Picture style</label>${sel("np_style", D.styles.map(s => [s.id, s.name]), "cartoon3d")}</div>
        <div><label>Narrator</label>${sel("np_voice", [["", "Chosen for the video"]].concat(voices.map(v => [v.id, `${v.name} · ${String(v.locale || "").replace("en-", "")}`])), "")}</div>
        <div><label>Length (seconds)</label><input id="np_sec" type="number" min="25" max="60" value="40"></div>
        <div><label>Videos per week</label><input id="np_week" type="number" min="1" max="7" value="2"><div class="help">Used only if you switch on automatic making.</div></div>
      </div>
      <div class="row" style="margin-top:14px"><button class="pri" id="np_go">Create the plan</button></div></section>`;
  const fh = () => { const f = D.formats.find(x => x.id === $("#np_format").value); $("#np_fhelp").textContent = f ? f.about : ""; $("#np_genre_box").hidden = $("#np_format").value !== "story"; };
  $("#np_format").onchange = fh; fh();
  if ($("#fl_mode")) $("#fl_mode").onchange = guard(async () => { await api("/api/admin/faceless/settings", {method: "PUT", body: {mode: $("#fl_mode").value}}); toast($("#fl_mode").value === "all" ? "Members can now use the beta" : "Only you can use the beta"); });
  $("#np_go").onclick = guard(async () => {
    const p = await api("/api/faceless/plans", {method: "POST", body: {name: $("#np_name").value, niche: $("#np_niche").value, format: $("#np_format").value, genre: $("#np_genre").value, tone: $("#np_tone").value, style: $("#np_style").value,
      voice: $("#np_voice").value, seconds: $("#np_sec").value, per_week: $("#np_week").value}});
    location.hash = "#/faceless/" + p.id;
  });
}

async function facelessPlan(pid) {
  $("#main").innerHTML = `<p style="margin:0 0 6px"><a href="#/faceless">← Faceless channels</a></p><div id="fp_body"><p class="muted">Loading…</p></div>`;
  let D = null;
  const load = async () => { const [home, plan] = await Promise.all([api("/api/faceless"), api("/api/faceless/plans/" + pid)]); D = {...home, ...plan}; };
  const draw = guard(async () => {
    const keepOpen = !!(document.getElementById("ps_box") && document.getElementById("ps_box").open);      // the settings stay open after Save
    await load();
    const p = D.plan, T = s => D.topics.filter(t => t.status === s), making = T("making").length;
    const row = (t, btns) => `<div class="fltopic" data-id="${t.id}"><div class="grow"><b>${esc(t.title)}</b>${t.angle ? `<div class="muted">${esc(t.angle)}</div>` : ""}${t.error ? `<div class="flerr">${esc(t.error)}</div>` : ""}</div><div class="flbtn">${btns}</div></div>`;
    const sec = (title, list, btns, note) => list.length ? `<section class="card" style="margin-bottom:16px"><div class="sechead"><h2>${title} <span class="muted" style="font-weight:400">${list.length}</span></h2></div>${note ? `<p class="muted" style="margin:-4px 0 6px">${note}</p>` : ""}${list.map(t => row(t, btns(t))).join("")}</section>` : "";
    const voices = await api("/api/voices").catch(() => []);
    const opt = (list, cur) => list.map(([v, t]) => `<option value="${esc(v)}" ${cur === v ? "selected" : ""}>${esc(t)}</option>`).join("");
    $("#fp_body").innerHTML = `
      <h1>${esc(p.name)} <i class="betatag big">Beta</i></h1>
      <p class="muted" style="margin:-4px 0 14px">${esc(p.niche)} · ${esc((D.formats.find(f => f.id === p.format) || {}).name || p.format)} · ${p.seconds}s ${p.status === "paused" ? '· <span class="badge declined">paused</span>' : ""}</p>
      ${p.sensitive ? `<div class="card sobanner warn" style="margin-bottom:16px"><span class="sodot"></span><div><b>Sensitive subject: ${esc(p.sensitive)}.</b><div class="muted">A wrong claim here can hurt people. The AI is told to give only well-known general information and never advice, and videos are never made by themselves. Read every script and video before it goes anywhere.</div></div></div>` : ""}
      <section class="card" style="margin-bottom:16px"><div class="toolbar" style="margin:0">
        <select id="fp_n" class="nopk" style="max-width:150px"><option value="5">5 topics</option><option value="8" selected>8 topics</option><option value="10">10 topics</option></select><button class="pri" id="fp_suggest">✦ Suggest topics</button>
        <span class="grow"></span><input id="fp_own" maxlength="70" placeholder="Or write your own topic" style="min-width:240px"><button id="fp_add">Add</button></div>
        <div class="muted" id="fp_msg" style="margin-top:8px">Suggesting topics costs about 1 token (free for the owner). Each video costs like a story video: you see the price before it is made.</div></section>
      ${sec("Waiting for your decision", T("proposed"), t => `<button class="pri fl_ok">Approve</button><button class="fl_no">Reject</button>`, "Approve the topics you want. Only approved topics are made.")}
      ${sec("Approved: ready to make", T("approved"), t => `<button class="pri fl_make">Make this video</button><button class="fl_del">Remove</button>`)}
      ${sec("Being made", T("making"), t => `<span class="muted"><span class="spin" style="display:inline-block;vertical-align:middle;width:16px;height:16px;border-width:2px"></span> working…</span><a href="#/stories">Progress</a>`, "This takes a few minutes. You can leave this page.")}
      ${sec("Made", T("done"), t => t.project_id ? `<a class="btn" href="#/projects/${t.project_id}">Open the project</a><a href="#/videos">My videos</a>` : `<a href="#/videos">My videos</a>`, "Check every video before you publish it.")}
      ${sec("Did not work", T("failed"), t => `<button class="pri fl_make">Try again</button><button class="fl_del">Remove</button>`, "Nothing was charged for a video that failed.")}
      ${T("rejected").length ? `<details class="card" style="margin-bottom:16px"><summary><b>Rejected</b> <span class="muted">${T("rejected").length}</span></summary>${T("rejected").map(t => row(t, `<button class="fl_back">Bring back</button><button class="fl_del">Remove</button>`)).join("")}</details>` : ""}
      ${!D.topics.length ? `<section class="card"><p class="muted" style="margin:0">No topics yet. Press <b>Suggest topics</b>, or write your own.</p></section>` : ""}
      <details class="card" id="ps_box" ${keepOpen ? "open" : ""}><summary><b>Plan settings</b></summary><div class="grid g2" style="gap:0 16px;margin-top:12px">
        <div><label>Name</label><input id="ps_name" maxlength="50" value="${esc(p.name)}"></div><div><label>About</label><input id="ps_niche" maxlength="80" value="${esc(p.niche)}"></div>
        <div><label>Kind of video</label><select id="ps_format" class="nopk">${opt(D.formats.map(f => [f.id, f.name]), p.format)}</select></div>
        <div><label>Story genre</label><select id="ps_genre" class="nopk">${opt(D.genres.map(g => [g, g.replace("_", " ")]), p.genre)}</select><div class="help">Used by the Short stories format.</div></div>
        <div><label>Tone</label><select id="ps_tone" class="nopk">${opt(Object.entries(D.tones).map(([k, v]) => [k, v]), p.tone)}</select></div>
        <div><label>Picture style</label><select id="ps_style" class="nopk">${opt(D.styles.map(s => [s.id, s.name]), p.style)}</select></div>
        <div><label>Narrator</label><select id="ps_voice" class="nopk">${opt([["", "Chosen for the video"]].concat(voices.map(v => [v.id, `${v.name} · ${String(v.locale || "").replace("en-", "")}`])), p.voice)}</select></div>
        <div><label>Length (seconds)</label><input id="ps_sec" type="number" min="25" max="60" value="${p.seconds}"></div>
        <div><label>Videos per week</label><input id="ps_week" type="number" min="1" max="7" value="${p.per_week}"></div></div>
        <label class="pjchk" style="margin:14px 0 4px"><input type="checkbox" id="ps_auto" ${p.auto_make ? "checked" : ""} ${p.sensitive ? "disabled" : ""}><span>Make the next approved topic by itself (about ${p.per_week} a week, one at a time)</span></label>
        <div class="help" style="margin:0 0 12px">${p.sensitive ? "Not available for a sensitive subject." : "It stops by itself if you run out of tokens or approved topics. Videos still wait for you before they are published."}</div>
        <div class="row" style="gap:10px"><button class="pri" id="ps_save">Save</button><button id="ps_pause">${p.status === "paused" ? "Resume the plan" : "Pause the plan"}</button><button class="dng" id="ps_del">Delete the plan</button></div></details>`;
    const act = (sel, fn) => document.querySelectorAll(sel).forEach(b => b.onclick = guard(async () => fn(b.closest(".fltopic").dataset.id, b)));
    act(".fl_ok", async id => { await api(`/api/faceless/topics/${id}/status`, {method: "POST", body: {status: "approved"}}); draw(); });
    act(".fl_no", async id => { await api(`/api/faceless/topics/${id}/status`, {method: "POST", body: {status: "rejected"}}); draw(); });
    act(".fl_back", async id => { await api(`/api/faceless/topics/${id}/status`, {method: "POST", body: {status: "proposed"}}); draw(); });
    act(".fl_del", async id => { await api(`/api/faceless/topics/${id}`, {method: "DELETE"}); draw(); });
    act(".fl_make", async (id, b) => {
      if (!confirm("Make this video now? It is made like a story video and costs tokens (free for the owner)." + (p.sensitive ? "\n\nThis is a sensitive subject: read the script and the video carefully before you publish." : ""))) return;
      b.disabled = true; b.textContent = "Starting…";
      try { await api(`/api/faceless/topics/${id}/make`, {method: "POST"}); toast("Started. It takes a few minutes."); } catch (e) { b.disabled = false; throw e; } finally { draw(); }
    });
    $("#fp_suggest").onclick = guard(async () => {
      const b = $("#fp_suggest"); b.disabled = true; b.textContent = "Thinking…"; $("#fp_msg").textContent = "The AI is planning topics. This takes a few seconds.";
      try { const r = await api(`/api/faceless/plans/${pid}/propose`, {method: "POST", body: {n: +$("#fp_n").value}}); toast(`${r.added} topics added`); } finally { draw(); }
    });
    $("#fp_add").onclick = guard(async () => { await api(`/api/faceless/plans/${pid}/topics`, {method: "POST", body: {title: $("#fp_own").value}}); toast("Topic added and approved"); draw(); });
    $("#fp_own").onkeydown = e => { if (e.key === "Enter") $("#fp_add").click(); };
    $("#ps_save").onclick = guard(async () => {
      await api(`/api/faceless/plans/${pid}`, {method: "PATCH", body: {name: $("#ps_name").value, niche: $("#ps_niche").value, format: $("#ps_format").value, genre: $("#ps_genre").value, tone: $("#ps_tone").value, style: $("#ps_style").value, voice: $("#ps_voice").value,
        seconds: $("#ps_sec").value, per_week: $("#ps_week").value, auto_make: $("#ps_auto").checked}}); toast("Saved"); draw();
    });
    $("#ps_pause").onclick = guard(async () => { await api(`/api/faceless/plans/${pid}`, {method: "PATCH", body: {status: p.status === "paused" ? "active" : "paused"}}); draw(); });
    $("#ps_del").onclick = guard(async () => { if (!confirm("Delete this plan and all its topics? Videos already made are kept.")) return; await api(`/api/faceless/plans/${pid}`, {method: "DELETE"}); location.hash = "#/faceless"; });
    stopTimer();
    if (making) timer = setInterval(() => { if ($("#fp_body") && !document.activeElement.matches("input, select, textarea")) draw(); }, 8000);
  });
  await draw();
}
