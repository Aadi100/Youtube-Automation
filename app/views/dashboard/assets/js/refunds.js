/* Refund requests (owner): members who say a video or story was not made well, and your answer. A tab of Members. */
"use strict";
function membersTabs(active) {
  return `<div class="aitabs" role="tablist"><a class="${active === "people" ? "on" : ""}" href="#/members">People</a><a class="${active === "refunds" ? "on" : ""}" href="#/refunds" id="rf_tab">Refund requests</a><a class="${active === "access" ? "on" : ""}" href="#/access" id="ac_tab">YouTube requests</a></div>`;
}
async function refunds() {
  let filter = "pending";
  $("#main").innerHTML = `<h1>Members</h1>${membersTabs("refunds")}
    <div class="toolbar"><div class="seg" id="rf_f"><button class="on" data-f="pending">Waiting</button><button data-f="answered">Answered</button></div><span class="grow"></span>
      <label style="margin:0">A member may ask within</label><input type="number" id="rf_days" min="0" max="365" style="width:84px"> <span class="muted">days (0 = refunds off)</span>
      <label style="margin:0">Waiting at once</label><input type="number" id="rf_open" min="1" max="20" style="width:70px"><button id="rf_save">Save</button></div>
    <div id="rf_list"></div>`;
  const n = x => (Math.round(x * 100) / 100).toString();
  const draw = guard(async () => {
    const d = await api(`/api/admin/refunds?status=${filter}`);
    $("#rf_days").value = d.settings.days; $("#rf_open").value = d.settings.max_open;
    $("#rf_tab").innerHTML = `Refund requests${d.waiting ? ` <i>${d.waiting}</i>` : ""}`;
    $("#rf_list").innerHTML = d.requests.length ? d.requests.map(r => `<section class="card rfcard" data-id="${r.id}">
      <div class="sechead"><h2>${esc(r.title)}</h2><span class="muted">${esc(r.member)} · ${esc(r.email)} · ${when(r.created_at)} · ${r.kind === "story" ? "story video" : "video"}</span></div>
      <p><b>${esc(r.category_name)}.</b> ${esc(r.text)}</p>
      <details><summary>What was paid for (${r.paid} tokens)</summary><table>${(r.snapshot.lines || []).map(l => `<tr><td>${esc(l.label)}</td><td class="muted">${l.qty != null && l.unit ? esc(`${l.qty} ${l.unit}`) : ""}</td><td style="text-align:right">${n(l.tokens)}</td></tr>`).join("")}
        <tr><td><b>Total paid</b></td><td></td><td style="text-align:right"><b>${r.paid}</b></td></tr></table></details>
      ${r.status === "pending" ? `<div class="row" style="gap:12px;align-items:flex-end;flex-wrap:wrap;margin-top:12px"><div><label>Tokens to return (asked: ${r.requested})</label><input class="rf_amt" type="number" min="1" max="${r.paid}" value="${r.requested}" style="width:120px"></div>
        <div class="grow"><label>Your words to the member</label><input class="rf_note" maxlength="500" placeholder="Needed if you decline"></div>
        <button class="pri rf_yes">Approve and return the tokens</button><button class="dng rf_no">Decline</button></div>`
        : `<p style="margin:10px 0 0"><span class="badge ${r.status === "approved" ? "uploaded" : "declined"}">${esc(r.status)}</span> ${r.status === "approved" ? `${r.approved} tokens returned. ` : ""}<span class="muted">${esc(r.note || "")}</span></p>`}</section>`).join("")
      : `<section class="card"><p class="muted" style="margin:0">${filter === "pending" ? "No refund requests are waiting." : "No answered requests yet."}</p></section>`;
    document.querySelectorAll(".rfcard").forEach(card => {
      const id = card.dataset.id, decide = guard(async approve => {
        const r = await api(`/api/admin/refunds/${id}/decide`, {method: "POST", body: {approve, amount: card.querySelector(".rf_amt") && card.querySelector(".rf_amt").value, note: card.querySelector(".rf_note").value}});
        toast(approve ? `${r.approved} tokens returned` : "Declined"); draw();
      });
      if (card.querySelector(".rf_yes")) { card.querySelector(".rf_yes").onclick = () => decide(true); card.querySelector(".rf_no").onclick = () => decide(false); }
    });
  });
  $("#rf_f").querySelectorAll("button").forEach(b => b.onclick = () => { filter = b.dataset.f; $("#rf_f").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b)); draw(); });
  $("#rf_save").onclick = guard(async () => { await api("/api/admin/refunds/settings", {method: "PUT", body: {days: +$("#rf_days").value, max_open: +$("#rf_open").value}}); toast("Saved"); draw(); });
  await draw();
}
