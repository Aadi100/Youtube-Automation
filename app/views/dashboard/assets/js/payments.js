/* Buying tokens. Members: pick a package, pay with the NayaPay QR code, upload the receipt. Owner (Money -> Payments and Packages): check each receipt and approve it. */
"use strict";
const payUsd = n => "$" + Number(n).toFixed(2), payRs = n => "Rs " + Number(n).toLocaleString();
const payBadge = s => `<span class="badge ${({approved: "uploaded", review: "pending", checking: "running", awaiting_receipt: "pending", rejected: "failed", cancelled: "declined", expired: "declined", reversed: "failed"})[s] || ""}">${esc({awaiting_receipt: "not paid yet", review: "waiting for the owner", checking: "reading the receipt"}[s] || s)}</span>`;

/* ------------------------------------------------------------ a member buys tokens */
async function buy() {
  let st = null, active = location.hash.split("/")[2] || "", pollT = null;
  $("#main").innerHTML = `<h1>Buy tokens</h1><p class="lede">Pick a package, pay with the QR code in your NayaPay (or any Raast) app, then upload the receipt. The owner confirms it and the tokens are added to your account.</p><div id="by_body"><p class="muted">Loading…</p></div>`;
  const stop = () => { if (pollT) clearTimeout(pollT); pollT = null; };
  const draw = guard(async () => {
    st = await api("/api/payments/store");
    const open = st.orders.find(o => o.id === active) || null;
    const pk = p => `<div class="card pkg"><div class="pkgn">${esc(p.name)}</div><div class="pkgt">${p.total.toLocaleString()}<span> tokens</span></div>
      ${p.bonus ? `<div class="pkgb">${p.tokens.toLocaleString()} + <b>${p.bonus.toLocaleString()} bonus</b> (+${p.bonus_pct}%)</div>` : `<div class="pkgb muted">${p.tokens.toLocaleString()} tokens</div>`}
      <div class="pkgp"><span>${payUsd(p.usd)}</span><span class="muted">· ${payRs(p.rs)}</span></div><div class="muted" style="font-size:12px;margin-bottom:12px">about $${p.usd_per_token.toFixed(3)} per token</div>
      <button class="pri by_pick" data-id="${p.id}" ${st.ready && !st.owner ? "" : "disabled"}>Buy</button></div>`;
    $("#by_body").innerHTML = `${st.owner ? `<div class="card" style="margin-bottom:14px">You are the owner, so you are never charged. This is how members see this page. Set the packages and the QR code in Money → Packages.</div>` : ""}
      ${!st.ready && !st.owner ? `<div class="card sobanner warn" style="margin-bottom:14px"><span class="sodot"></span><div><b>${esc(st.why)}</b></div></div>` : ""}
      <div class="toolbar"><span class="muted">You have <b>${Number(st.balance).toLocaleString()}</b> tokens. One dollar is about Rs ${Number(st.rate).toLocaleString()}.</span></div>
      <div class="pkgrid">${st.packages.map(pk).join("") || `<p class="muted">No packages yet.</p>`}</div>
      <div id="by_order"></div>
      <section class="card" style="margin-top:18px"><div class="sechead"><h2>My payments</h2></div>${st.orders.length ? `<table><thead><tr><th>Order</th><th>Package</th><th>Tokens</th><th>Price</th><th>Status</th><th></th></tr></thead><tbody>${st.orders.map(o => `
        <tr><td><b>${esc(o.code)}</b><div class="muted">${when(o.created_at)}</div></td><td>${esc(o.package)}</td><td>${o.total.toLocaleString()}${o.bonus ? ` <span class="muted">(${o.bonus} bonus)</span>` : ""}</td><td>${payUsd(o.usd)}<div class="muted">${payRs(o.rs)}</div></td>
        <td>${payBadge(o.status)}${o.note ? `<div class="muted" style="max-width:260px">${esc(o.note)}</div>` : ""}</td>
        <td style="text-align:right;white-space:nowrap">${["awaiting_receipt", "rejected", "review", "checking"].includes(o.status) ? `<button class="by_open" data-id="${o.id}">${o.can_upload ? "Continue" : "Open"}</button>` : ""}${o.can_cancel ? ` <button class="by_cancel" data-id="${o.id}">Cancel</button>` : ""}</td></tr>`).join("")}</tbody></table>` : `<p class="muted" style="margin:0">Nothing bought yet.</p>`}</section>`;
    document.querySelectorAll(".by_pick").forEach(b => b.onclick = guard(async () => { b.disabled = true; const o = await api("/api/payments", {method: "POST", body: {package_id: b.dataset.id}}); active = o.id; history.replaceState(null, "", "#/buy/" + o.id); draw(); }));
    document.querySelectorAll(".by_open").forEach(b => b.onclick = () => { active = b.dataset.id; history.replaceState(null, "", "#/buy/" + active); draw(); scrollTo({top: $("#by_order").offsetTop - 80, behavior: "smooth"}); });
    document.querySelectorAll(".by_cancel").forEach(b => b.onclick = guard(async () => { if (!confirm("Cancel this order?")) return; await api(`/api/payments/${b.dataset.id}/cancel`, {method: "POST"}); if (active === b.dataset.id) active = ""; draw(); }));
    if (open) orderPanel(open);
  });
  const orderPanel = o => {
    const box = $("#by_order");
    const payable = o.status === "awaiting_receipt" || (o.status === "rejected" && o.can_upload);
    box.innerHTML = `<section class="card" style="margin-top:18px"><div class="sechead"><h2>Order ${esc(o.code)}: ${esc(o.package)}</h2><span>${payBadge(o.status)}</span></div>
      <p style="margin:0 0 12px"><b>${o.total.toLocaleString()} tokens</b>${o.bonus ? ` (${o.tokens.toLocaleString()} + ${o.bonus.toLocaleString()} bonus)` : ""} for <b>${payUsd(o.usd)}</b> = <b>${payRs(o.rs)}</b></p>
      ${payable ? `<div class="paysteps"><div><div class="paystep"><b>1</b> Pay <b>${payRs(o.rs)}</b></div><img class="payqr" src="/api/payments/qr?v=${st.qr_version}" alt="Payment QR code">
          <div class="muted" style="margin-top:8px">Scan it with NayaPay, or any app that reads Raast QR codes. Pay <b>exactly ${payRs(o.rs)}</b>.</div>
          ${st.payee_name || st.payee_id ? `<div style="margin-top:8px">Pay to: <b>${esc(st.payee_name)}</b>${st.payee_id ? ` · ${esc(st.payee_id)}` : ""}</div>` : ""}
          ${st.instructions ? `<div class="muted" style="margin-top:8px">${esc(st.instructions)}</div>` : ""}</div>
        <div><div class="paystep"><b>2</b> Upload the receipt</div>
          <p class="muted" style="margin:0 0 10px">A screenshot of the payment receipt from the app. It must show the amount, the transaction number and the date. Upload within ${st.valid_hours} hours of paying.</p>
          <input type="file" id="by_file" accept="image/png,image/jpeg,image/webp"><div id="by_prev" style="margin:10px 0"></div>
          <button class="pri" id="by_up" disabled>Send the receipt</button> <span class="muted" id="by_msg"></span>
          ${o.attempts ? `<div class="muted" style="margin-top:8px">Tries used: ${o.attempts}</div>` : ""}</div></div>`
      : `<p style="margin:0">${esc(o.status_text)}</p>${o.note ? `<p class="muted" style="margin:6px 0 0">${esc(o.note)}</p>` : ""}${o.status === "checking" ? `<div class="muted" style="margin-top:8px" id="by_wait">This takes a few seconds…</div>` : ""}`}
      ${o.status === "rejected" && o.note ? `<p class="muted" style="margin:10px 0 0">Owner's words: ${esc(o.note)}</p>` : ""}</section>`;
    const f = $("#by_file");
    if (f) {
      f.onchange = () => { const x = f.files[0]; $("#by_up").disabled = !x; $("#by_prev").innerHTML = x ? `<img src="${URL.createObjectURL(x)}" style="max-width:100%;max-height:220px;border-radius:10px;border:1px solid var(--line)">` : ""; };
      $("#by_up").onclick = guard(async () => {
        const x = f.files[0]; if (!x) return;
        if (x.size > 8 * 1024 * 1024) throw new Error("The picture must be smaller than 8 MB.");
        $("#by_up").disabled = true; $("#by_msg").textContent = "Sending…";
        try { await api(`/api/payments/${o.id}/receipt`, {method: "POST", body: x, raw: true}); } catch (e) { $("#by_up").disabled = false; $("#by_msg").textContent = ""; throw e; }
        toast("Receipt sent. Reading it…"); await draw(); poll(o.id, 0);
      });
    } else if (o.status === "checking") poll(o.id, 0);
  };
  const poll = (id, n) => { stop(); pollT = setTimeout(async () => {
    if (!$("#by_body") || active !== id) return;
    try { const o = await api(`/api/payments/${id}`); if (o.status !== "checking" || n > 40) { await draw(); return; } } catch (e) {}
    poll(id, n + 1);
  }, 2000); };
  await draw();
  const off = () => { stop(); removeEventListener("hashchange", off); }; addEventListener("hashchange", off);
}

/* ------------------------------------------------------------ the owner: payments and packages */
async function payments() {
  if (ME.role !== "owner") { $("#main").innerHTML = `<h1>Money</h1><div class="card">Only the owner can open this page.</div>`; return; }
  return (location.hash.split("/")[2] || "") === "packages" ? payPackages() : payList();
}

async function payList() {
  let filter = "review";
  $("#main").innerHTML = `<h1>Money</h1>${studioTabs("money", "payments")}
    <div class="toolbar"><div class="seg" id="py_f"><button class="on" data-f="review">Waiting for you</button><button data-f="open">Not paid yet</button><button data-f="answered">Answered</button></div></div><div id="py_list"></div>`;
  const ico = {ok: "✔", warn: "⚠", bad: "✖"};
  const draw = guard(async () => {
    const d = await api(`/api/admin/payments?status=${filter}`);
    $("#py_f").querySelector('[data-f="review"]').textContent = `Waiting for you${d.waiting ? ` (${d.waiting})` : ""}`;
    $("#py_f").querySelector('[data-f="open"]').textContent = `Not paid yet${d.unpaid ? ` (${d.unpaid})` : ""}`;
    $("#py_list").innerHTML = d.orders.length ? d.orders.map(o => {
      const oc = o.ocr || {}, bad = (o.checks || []).filter(c => c.state === "bad").length, warn = (o.checks || []).filter(c => c.state === "warn").length;
      const read = oc.amount !== undefined ? `<table class="pyocr">
        <tr><td class="muted">Amount</td><td>${oc.amount == null ? "-" : payRs(oc.amount)}</td></tr><tr><td class="muted">Transaction</td><td>${esc(oc.txn_shown || "-")}</td></tr>
        <tr><td class="muted">Date and time</td><td>${esc(oc.date_time || "-")} <span class="muted">(Pakistan)</span></td></tr><tr><td class="muted">Sent to</td><td>${esc(oc.receiver_name || "-")}<div class="muted">${esc(oc.receiver_id || "")}</div></td></tr>
        <tr><td class="muted">Sent by</td><td>${esc(oc.sender_name || "-")}</td></tr><tr><td class="muted">App and status</td><td>${esc(oc.app || "-")} · ${esc(oc.status || "-")}</td></tr></table>` : `<p class="muted">The AI has not read this one.</p>`;
      return `<section class="card pycard" data-id="${o.id}">
        <div class="sechead"><h2>${esc(o.member)} · ${esc(o.package)}</h2><span class="muted">${esc(o.email)} · ${esc(o.code)} · ${when(o.created_at)}</span></div>
        <p style="margin:0 0 12px"><b>${o.total.toLocaleString()} tokens</b>${o.bonus ? ` <span class="muted">(${o.tokens.toLocaleString()} + ${o.bonus.toLocaleString()} bonus)</span>` : ""} · <b>${payUsd(o.usd)}</b> · <b>${payRs(o.rs)}</b> ${payBadge(o.status)}
          ${o.attempts > 1 ? `<span class="muted"> · try ${o.attempts}</span>` : ""}</p>
        ${o.has_receipt ? `<div class="pybody"><a href="/api/payments/${o.id}/receipt" target="_blank" rel="noopener"><img class="pyimg" src="/api/payments/${o.id}/receipt" alt="Receipt"></a>
          <div><h3 style="margin:0 0 6px">What the AI read</h3>${read}</div>
          <div><h3 style="margin:0 0 6px">Checks <span class="muted" style="font-weight:400">${bad ? `${bad} failed` : "none failed"}${warn ? `, ${warn} to look at` : ""}</span></h3>${(o.checks || []).length ? (o.checks || []).map(c => `<div class="pychk ${c.state}"><span class="pyic">${ico[c.state]}</span><div><b>${esc(c.label)}</b><div class="muted">${esc(c.detail)}</div></div></div>`).join("") : `<p class="muted">Not checked yet.</p>`}</div></div>`
          : `<p class="muted">No receipt uploaded yet.</p>`}
        ${["review", "checking"].includes(o.status) ? `<div class="row" style="gap:12px;align-items:flex-end;flex-wrap:wrap;margin-top:14px"><div class="grow"><label>Your words to the member</label><input class="py_note" maxlength="500" placeholder="Needed if you reject"></div>
          <button class="pri py_yes">Approve and add ${o.total.toLocaleString()} tokens</button><button class="dng py_no">Reject</button></div>`
          : `<p style="margin:12px 0 0">${o.status === "approved" ? `<button class="py_back">Take the tokens back</button> ` : ""}${o.status === "rejected" && !o.final ? `<button class="py_yes2">Approve anyway</button> ` : ""}<span class="muted">${esc(o.note || "")}${o.decided_at ? ` · ${when(o.decided_at)}` : ""}</span></p>`}
      </section>`;
    }).join("") : `<section class="card"><p class="muted" style="margin:0">${{review: "No payment is waiting for you.", open: "No order is waiting for a receipt.", answered: "No answered payments yet."}[filter]}</p></section>`;
    document.querySelectorAll(".pycard").forEach(card => {
      const id = card.dataset.id, q = s => card.querySelector(s);
      const decide = guard(async (approve, note) => { const r = await api(`/api/admin/payments/${id}/decide`, {method: "POST", body: {approve, note: note !== undefined ? note : q(".py_note").value}}); toast(approve ? `${r.total.toLocaleString()} tokens added` : "Rejected"); draw(); });
      if (q(".py_yes")) { q(".py_yes").onclick = () => confirm("The money is in your account? Approve and add the tokens?") && decide(true); q(".py_no").onclick = () => decide(false); }
      if (q(".py_yes2")) q(".py_yes2").onclick = () => confirm("Approve this payment and add the tokens?") && decide(true, "");
      if (q(".py_back")) q(".py_back").onclick = guard(async () => { const why = prompt("Why are you taking the tokens back?"); if (!why) return; const r = await api(`/api/admin/payments/${id}/reverse`, {method: "POST", body: {note: why}}); toast(`${r.taken} tokens taken back${r.short ? ` (${r.short} were already used)` : ""}`); draw(); });
    });
  });
  $("#py_f").querySelectorAll("button").forEach(b => b.onclick = () => { filter = b.dataset.f; $("#py_f").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b)); draw(); });
  await draw();
  stopTimer();                                                  // new receipts appear by themselves, but never while the owner is typing a note
  timer = setInterval(() => { if (!$("#py_list") || [...document.querySelectorAll(".py_note")].some(i => i.value || i === document.activeElement)) return; draw(); }, 30000);
}

async function payPackages() {
  $("#main").innerHTML = `<h1>Money</h1>${studioTabs("money", "packages")}<div id="pk_body"><p class="muted">Loading…</p></div>`;
  let d = await api("/api/admin/payments/setup"), rows = d.packages.map(p => ({...p}));
  const rsOf = (usd, rate) => Math.max(10, Math.round(usd * rate / 10) * 10);
  const paint = () => {
    const s = d.settings;
    $("#pk_body").innerHTML = `<section class="card" style="margin-bottom:18px"><div class="sechead"><h2>Payment setup</h2><span class="muted">${s.has_qr ? "Members can buy." : "Add your QR code and who receives the money, so members can buy."}</span></div>
      <div class="pyset"><div><label>Your payment QR code (NayaPay)</label>${s.has_qr ? `<img class="payqr" src="/api/payments/qr?v=${s.qr_version}" alt="QR">` : `<p class="muted" style="margin:0 0 8px">No QR code yet.</p>`}
          <div class="row" style="gap:10px;margin-top:8px"><input type="file" id="pk_qr" accept="image/png,image/jpeg,image/webp"><button id="pk_qr_up">Upload</button>${s.has_qr ? `<button class="dng" id="pk_qr_rm">Remove</button>` : ""}</div></div>
        <div class="fields">
          <div><label>Account name on NayaPay</label><input id="pk_name" value="${esc(s.payee_name)}" maxlength="80" placeholder="Abdul Hadi Khan"><div class="help">Shown to members. A receipt is checked against it.</div></div>
          <div><label>NayaPay ID or phone number</label><input id="pk_id" value="${esc(s.payee_id)}" maxlength="60" placeholder="0300 1234567"><div class="help">Receipts often hide the middle digits: the visible start and end must fit.</div></div>
          <div><label>Rupees for one dollar</label><input id="pk_rate" type="number" step="0.01" min="1" value="${s.rate}"><div class="help">Rupee prices are the dollar price times this, rounded to the nearest Rs 10. Change it when the rate moves.</div></div>
          <div><label>A receipt is valid for (hours)</label><input id="pk_hours" type="number" min="1" max="720" value="${s.valid_hours}"><div class="help">How long after the order a payment may be made.</div></div>
          <div><label>Unfinished orders per member</label><input id="pk_open" type="number" min="1" max="20" value="${s.max_open}"></div>
          <div><label>Receipt tries per order</label><input id="pk_tries" type="number" min="1" max="10" value="${s.max_attempts}"></div>
          <div style="grid-column:1/-1"><label>A note shown on the payment step (optional)</label><input id="pk_ins" value="${esc(s.instructions)}" maxlength="600" placeholder="Write your order number in the payment note."></div></div></div></section>
      <section class="card"><div class="sechead"><h2>Packages</h2><span class="muted">Dollars are the real price. One token is worth about <b id="pk_tokusd"></b>.</span></div>
        <table class="pktable"><thead><tr><th>Name</th><th>Tokens</th><th>Bonus tokens</th><th>Price ($)</th><th>Price (Rs)</th><th>Per token</th><th>On sale</th><th></th></tr></thead><tbody id="pk_rows"></tbody></table>
        <div class="row" style="gap:10px;margin-top:14px"><button id="pk_add">Add a package</button><button class="pri" id="pk_save">Save everything</button><span class="muted" id="pk_msg"></span></div></section>`;
    const body = $("#pk_rows");
    const rate = () => +$("#pk_rate").value || s.rate;
    const redraw = () => {
      body.innerHTML = rows.map((r, i) => `<tr data-i="${i}"><td><input class="pr_name" value="${esc(r.name)}" maxlength="40" style="min-width:120px"></td><td><input class="pr_tokens" type="number" min="1" value="${r.tokens}" style="width:96px"></td>
        <td><input class="pr_bonus" type="number" min="0" value="${r.bonus || 0}" style="width:96px"></td><td><input class="pr_usd" type="number" min="0.5" step="0.01" value="${r.usd}" style="width:96px"></td>
        <td class="pr_rs"></td><td class="pr_per muted"></td><td><input class="pr_on" type="checkbox" ${r.on ? "checked" : ""}></td><td><button class="dng pr_del">Remove</button></td></tr>`).join("");
      body.querySelectorAll("tr").forEach(tr => {
        const i = +tr.dataset.i, upd = () => {
          const r = rows[i]; r.name = tr.querySelector(".pr_name").value; r.tokens = +tr.querySelector(".pr_tokens").value || 0; r.bonus = +tr.querySelector(".pr_bonus").value || 0; r.usd = +tr.querySelector(".pr_usd").value || 0; r.on = tr.querySelector(".pr_on").checked;
          tr.querySelector(".pr_rs").textContent = r.usd ? payRs(rsOf(r.usd, rate())) : "-";
          const tot = r.tokens + r.bonus; tr.querySelector(".pr_per").textContent = tot && r.usd ? "$" + (r.usd / tot).toFixed(4) : "-";
          const all = rows.filter(x => x.tokens && x.usd).map(x => x.usd / (x.tokens + x.bonus)); $("#pk_tokusd").textContent = all.length ? "$" + (all.reduce((a, b) => a + b, 0) / all.length).toFixed(3) : "-";
        };
        tr.querySelectorAll("input").forEach(x => x.oninput = upd); upd();
        tr.querySelector(".pr_del").onclick = () => { rows.splice(i, 1); redraw(); };
      });
    };
    redraw();
    $("#pk_rate").oninput = () => body.querySelectorAll("tr").forEach(tr => tr.querySelector(".pr_usd").dispatchEvent(new Event("input")));
    $("#pk_add").onclick = () => { if (rows.length >= 12) return toast("Up to 12 packages.", true); rows.push({id: "", name: "New package", tokens: 100, bonus: 0, usd: 3, on: false}); redraw(); };
    $("#pk_qr_up").onclick = guard(async () => { const f = $("#pk_qr").files[0]; if (!f) throw new Error("Choose the QR picture first."); d = await api("/api/admin/payments/qr", {method: "POST", body: f, raw: true}); toast("QR code saved"); rows = d.packages.map(p => ({...p})); paint(); });
    if ($("#pk_qr_rm")) $("#pk_qr_rm").onclick = guard(async () => { if (!confirm("Remove the QR code? Members cannot buy until you add one.")) return; d = await api("/api/admin/payments/qr", {method: "DELETE"}); paint(); });
    $("#pk_save").onclick = guard(async () => {
      const g = id => $(id).value;
      d = await api("/api/admin/payments/setup", {method: "PUT", body: {settings: {payee_name: g("#pk_name"), payee_id: g("#pk_id"), rate: g("#pk_rate"), valid_hours: g("#pk_hours"), max_open: g("#pk_open"), max_attempts: g("#pk_tries"), instructions: g("#pk_ins")},
        packages: rows.map(r => ({id: r.id, name: r.name, tokens: r.tokens, bonus: r.bonus, usd: r.usd, on: r.on}))}});
      rows = d.packages.map(p => ({...p})); toast("Saved"); paint();
    });
  };
  paint();
}
