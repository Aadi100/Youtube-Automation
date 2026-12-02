/* Members (owner): who is in, what they may do, and their limits. */
"use strict";
/* ------------------------------------------------------------ members (owner) */
async function storyRules(rb) {
  const st = await api("/api/stories/settings"); rb.className = "";
  rb.innerHTML = `<div class="audnote">AI video (the characters really move) costs real money for every second of video, so it is off for members until you switch it on. The story video prices are in Money, under Prices (the rows that start with "Story video").</div>
        <div class="row" style="gap:14px;align-items:flex-start;margin:12px 0"><label class="switch"><input type="checkbox" id="sr_vid" ${st.members_video ? "checked" : ""}><span></span></label><div><b>Let members use AI video</b><div class="muted">You can always use it yourself.</div></div></div>
        <div class="pmgrid"><div><label>Story videos a member may make a day</label><input type="number" id="sr_day" min="0" max="50" value="${st.daily_limit}"></div><div><label>AI video scenes a member may make a day</label><input type="number" id="sr_vpd" min="0" max="200" value="${st.video_per_day}"></div>
          <div><label>Most AI video scenes in one story</label><input type="number" id="sr_max" min="0" max="12" value="${st.max_video_scenes}"></div>
          <div><label>Parts discount (% off each part when a story has 2 or more parts)</label><input type="number" id="sr_disc" min="0" max="90" value="${st.parts_discount}"></div>
          <div><label>Most tokens a member may spend on story videos a day (0 = no limit)</label><input type="number" id="sr_tpd" min="0" max="100000" value="${st.tokens_per_day}"></div>
          <div><label>Times a member may make a picture again, for one story</label><input type="number" id="sr_redo" min="0" max="50" value="${st.redo_per_story}"></div></div>
        <div class="row" style="gap:12px;align-items:center;margin-top:10px"><button class="pri" id="sr_save">Save the rules</button><span class="muted" id="sr_msg"></span></div>`;
  $("#sr_save").onclick = guard(async () => { await api("/api/stories/settings", {method: "PUT", body: {members_video: $("#sr_vid").checked, daily_limit: +$("#sr_day").value, video_per_day: +$("#sr_vpd").value, max_video_scenes: +$("#sr_max").value, parts_discount: +$("#sr_disc").value, tokens_per_day: +$("#sr_tpd").value, redo_per_story: +$("#sr_redo").value}}); toast("Saved"); $("#sr_msg").textContent = "Saved"; });
}

async function users() {
  $("#main").innerHTML = `<h1>Members</h1>${membersTabs("people")}<div id="u_wait"></div>
    <div class="toolbar"><input type="search" id="usearch" placeholder="Search name or email" style="max-width:280px"><span class="grow"></span><label style="margin:0">New sign-ups</label><select id="smode"><option value="approval">Need my approval</option><option value="open">Open: active at once</option><option value="closed">Closed: nobody can sign up</option></select></div>
    <details class="card crt-more" style="margin-bottom:18px"><summary><b>Limits and rules</b><span class="muted">what members may do themselves, story video limits</span></summary>
      <div class="cols2" style="padding:18px 20px"><section id="udiy"></section><section><div class="sechead"><h2>Story video limits</h2></div><div id="storyrules" class="muted">Loading…</div></section></div></details>
    <div class="card" id="ulist"></div><div class="row" id="upager" style="margin-top:14px;justify-content:center"></div>`;
  api("/api/admin/access?status=pending").then(d => { if (d.waiting && $("#ac_tab")) $("#ac_tab").innerHTML = `YouTube requests <i>${d.waiting}</i>`; }).catch(() => {});
  api("/api/admin/refunds?status=pending").then(d => { if (d.waiting && $("#rf_tab")) $("#rf_tab").innerHTML = `Refund requests <i>${d.waiting}</i>`; }).catch(() => {});
  storyRules($("#storyrules")).catch(e => { $("#storyrules").textContent = e.message; });
  let page = 1;
  const load = guard(async () => {
    const q = $("#usearch") ? $("#usearch").value.trim() : "";
    const d = await api(`/api/admin/users?page=${page}&q=${encodeURIComponent(q)}`);
    $("#smode").value = d.signup;
    $("#u_wait").innerHTML = d.pending ? `<div class="card sobanner warn"><span class="sodot"></span><div><b>${d.pending} ${d.pending === 1 ? "person is" : "people are"} waiting for your approval</b><div class="muted">Press Approve next to their name.</div></div></div>` : "";
    const dd = await api("/api/admin/diy");
    $("#udiy").innerHTML = `<div class="sechead"><h2>What members may do themselves</h2><span class="muted">Each thing a member does by hand is something the AI is not charged for. The content-safety check can never be skipped.</span></div>
      ${Object.entries(dd.labels).map(([k, l]) => `<label style="display:flex;gap:10px;align-items:center;margin:8px 0"><input type="checkbox" data-df="${k}" ${dd.flags[k] ? "checked" : ""}> ${esc(l)}</label>`).join("")}`;
    document.querySelectorAll("[data-df]").forEach(c => c.onchange = guard(async () => { await api("/api/admin/diy", {method: "PUT", body: {[c.dataset.df]: c.checked}}); DIY = null; toast("Saved"); }));
    const pill = u => `<span class="badge ${u.status === "active" ? "uploaded" : u.status === "pending" ? "pending" : "declined"}">${esc(u.status)}</span>`;
    $("#ulist").innerHTML = `<table><tr><th>Name</th><th>Email</th><th>Role</th><th>Status</th><th>Tokens</th><th>Uploads/day</th><th>YouTube</th><th>Videos</th><th>Last login</th><th></th></tr>${d.users.map(u => `
      <tr><td><b>${esc(u.name)}</b></td><td>${esc(u.email)}</td><td>${u.role === "owner" ? '<span class="chip acc">Owner</span>' : "Member"}</td><td>${pill(u)}</td><td>${u.role === "owner" ? "free" : u.tokens}</td><td>${u.role === "owner" ? '<span class="muted">no limit</span>' : `<input type="number" min="0" max="1000" style="width:64px" data-lim="${u.id}" value="${u.upload_limit ?? ""}" placeholder="${u.upload_limit_now}" title="Empty = the default"> <span class="muted">${u.uploads_today} today</span>`}</td><td>${u.youtube ? esc(u.youtube) : '<span class="muted">not connected</span>'}</td><td>${u.videos}</td>
      <td class="muted">${when(u.last_login)}</td><td style="white-space:nowrap;text-align:right">${u.role === "owner" ? "" :
        (u.status !== "active" ? `<button class="pri" data-st="${u.id}:active">Approve</button> ` : `<button data-tok="${u.id}">+ Tokens</button> <button data-st="${u.id}:disabled">Disable</button> `) + `<button class="dng" data-del="${u.id}">Delete</button>`}</td></tr>`).join("")}</table>`;
    $("#upager").innerHTML = d.pages > 1 ? `<button id="pg_prev" ${d.page <= 1 ? "disabled" : ""}>Previous</button><span class="muted">Page ${d.page} of ${d.pages} · ${d.total} accounts</span><button id="pg_next" ${d.page >= d.pages ? "disabled" : ""}>Next</button>` : `<span class="muted">${d.total} account(s)</span>`;
    if ($("#pg_prev")) $("#pg_prev").onclick = () => { page--; load(); };
    if ($("#pg_next")) $("#pg_next").onclick = () => { page++; load(); };
    document.querySelectorAll("[data-st]").forEach(b => b.onclick = guard(async () => { const [id, st] = b.dataset.st.split(":"); await api(`/api/admin/users/${id}/status`, {method: "POST", body: {status: st}}); toast("Updated"); load(); }));
    document.querySelectorAll("[data-tok]").forEach(b => b.onclick = guard(async () => {
      const n = prompt("How many tokens to add? (use a negative number to remove)", "100"); if (n === null) return;
      await api(`/api/admin/users/${b.dataset.tok}/tokens`, {method: "POST", body: {delta: parseInt(n, 10)}}); toast("Tokens updated"); load();
    }));
    document.querySelectorAll("[data-lim]").forEach(i => i.onchange = guard(async () => { await api(`/api/admin/users/${i.dataset.lim}/limit`, {method: "POST", body: {upload_limit: i.value === "" ? null : +i.value}}); toast("Upload limit saved"); load(); }));
    document.querySelectorAll("[data-del]").forEach(b => b.onclick = guard(async () => { if (!confirm("Delete this account and all of their categories, clips and jobs? This cannot be undone.")) return; await api(`/api/admin/users/${b.dataset.del}`, {method: "DELETE"}); toast("Deleted"); load(); }));
  });
  let tm = null;
  $("#usearch").oninput = () => { clearTimeout(tm); tm = setTimeout(() => { page = 1; load(); }, 300); };
  $("#smode").onchange = guard(async () => { await api("/api/admin/signup", {method: "PUT", body: {mode: $("#smode").value}}); toast("Saved"); load(); });
  await load();
}


