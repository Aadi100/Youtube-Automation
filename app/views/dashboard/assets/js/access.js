/* YouTube requests (owner): members who ask to connect their YouTube channel while approval is switched on. A tab of Members. */
"use strict";
async function access() {
  if (ME.role !== "owner") { $("#main").innerHTML = `<h1>Members</h1><div class="card">Only the owner can open this page.</div>`; return; }
  let filter = "pending";
  $("#main").innerHTML = `<h1>Members</h1>${membersTabs("access")}
    <section class="card" style="margin-bottom:18px"><div class="row" style="gap:16px;align-items:center;flex-wrap:wrap"><div style="flex:1;min-width:260px"><b>Members must be approved before they can connect YouTube</b>
      <div class="muted">Off: every member can connect their channel at once. On: a member sends a request here and cannot connect until you approve it. Members who already connected a channel are not affected. Everything else in the studio works for everybody.</div></div>
      <select id="ac_gate" class="nopk"><option value="0">Off: connect freely</option><option value="1">On: I approve each member</option></select></div></section>
    <div class="toolbar"><div class="seg" id="ac_f"><button class="on" data-f="pending">Waiting</button><button data-f="answered">Answered</button></div></div><div id="ac_list"></div>`;
  const draw = guard(async () => {
    const d = await api(`/api/admin/access?status=${filter}`);
    $("#ac_gate").value = d.gate ? "1" : "0";
    $("#ac_tab").innerHTML = `YouTube requests${d.waiting ? ` <i>${d.waiting}</i>` : ""}`;
    $("#ac_list").innerHTML = d.requests.length ? d.requests.map(r => `<section class="card rfcard" data-id="${r.id}">
      <div class="sechead"><h2>${esc(r.member)}</h2><span class="muted">${esc(r.email)} · ${when(r.created_at)}</span></div>
      <p style="margin:0 0 6px"><span class="badge ${r.paid ? "uploaded" : "pending"}">${r.paid ? "Paid member" : "Free version"}</span> <span class="muted">${Number(r.tokens).toLocaleString()} tokens${r.connected ? " · a channel is already connected" : ""}</span></p>
      ${r.status === "pending" ? `<div class="row" style="gap:12px;align-items:flex-end;flex-wrap:wrap;margin-top:12px"><div class="grow"><label>Your words to the member</label><input class="ac_note" maxlength="500" placeholder="Needed if you reject"></div>
        <button class="pri ac_yes">Approve</button><button class="dng ac_no">Reject</button></div>`
        : `<p style="margin:10px 0 0"><span class="badge ${r.status === "approved" ? "uploaded" : "declined"}">${esc(r.status)}</span> <span class="muted">${esc(r.note || "")} · ${when(r.decided_at)}</span> ${r.status === "approved" ? `<button class="ac_back">Take the approval back</button>` : ""}</p>`}</section>`).join("")
      : `<section class="card"><p class="muted" style="margin:0">${filter === "pending" ? "No request is waiting." : "No answered requests yet."}</p></section>`;
    document.querySelectorAll("#ac_list .rfcard").forEach(card => {
      const id = card.dataset.id, q = s => card.querySelector(s);
      const decide = guard(async approve => { await api(`/api/admin/access/${id}/decide`, {method: "POST", body: {approve, note: q(".ac_note").value}}); toast(approve ? "Approved" : "Rejected"); draw(); });
      if (q(".ac_yes")) { q(".ac_yes").onclick = () => decide(true); q(".ac_no").onclick = () => decide(false); }
      if (q(".ac_back")) q(".ac_back").onclick = guard(async () => { const why = prompt("Why do you take the approval back?"); if (!why) return; await api(`/api/admin/access/${id}/revoke`, {method: "POST", body: {note: why}}); toast("Taken back"); draw(); });
    });
  });
  $("#ac_gate").onchange = guard(async () => { await api("/api/admin/access/settings", {method: "PUT", body: {yt_approval: $("#ac_gate").value === "1"}}); toast($("#ac_gate").value === "1" ? "Members now need your approval to connect YouTube" : "Members can connect YouTube freely"); });
  $("#ac_f").querySelectorAll("button").forEach(b => b.onclick = () => { filter = b.dataset.f; $("#ac_f").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b)); draw(); });
  await draw();
}
