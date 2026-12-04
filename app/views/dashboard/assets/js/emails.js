/* Emails (owner): every email the studio sent or failed to send, with a button to send it again, and the templates that decide how they look. */
"use strict";
function emailTabs(active) {
  const t = [["log", "Sent and failed", "#/emails"], ["templates", "Templates", "#/emails/templates"], ["server", "Mail server", "#/setup/mail"]];
  return `<div class="aitabs" role="tablist">${t.map(([id, label, href]) => `<a class="${id === active ? "on" : ""}" href="${href}">${label}</a>`).join("")}</div>`;
}

async function emails() {
  if (ME.role !== "owner") { $("#main").innerHTML = `<h1>Emails</h1><div class="card">Only the owner can open this page.</div>`; return; }
  if ((location.hash.split("/")[2] || "") === "templates") return emailTemplatesPage();
  const f = {status: "", kind: "", q: "", days: 30, page: 1};
  $("#main").innerHTML = `<h1>Emails</h1>${emailTabs("log")}<div id="em_note"></div>
    <div class="toolbar"><div class="seg" id="em_s"><button data-s="" class="on">All</button><button data-s="failed">Failed</button><button data-s="sent">Sent</button></div>
      <input type="search" id="em_q" placeholder="Search an address or a subject">
      <select id="em_k"><option value="">Every kind</option></select>
      <select id="em_d"><option value="7">Last 7 days</option><option value="30" selected>Last 30 days</option><option value="90">Last 90 days</option></select>
      <span class="grow"></span><button id="em_all" hidden>Send all failed again</button></div>
    <div id="em_list"></div>`;
  const row = r => `<tr class="emrow" data-id="${r.id}"><td class="muted" style="white-space:nowrap">${when(r.t)}</td>
      <td>${esc(r.to)}${r.member ? `<div class="muted">${esc(r.member)}</div>` : ""}</td>
      <td><b>${esc(r.subject)}</b><div class="muted">${esc(r.kind_name)}${r.resent_of ? " · sent again" : ""}</div></td>
      <td>${r.ok ? `<span class="badge uploaded">Sent</span>` : `<span class="badge failed">Failed</span>`}${!r.ok && r.resent_ok ? ` <span class="badge uploaded">Sent again</span>` : ""}
        ${r.error ? `<div class="muted" style="max-width:280px">${esc(r.error)}</div>` : ""}</td>
      <td style="white-space:nowrap;text-align:right"><button class="em_view">Read</button> <button class="em_again ${r.ok ? "" : "pri"}">${r.ok ? "Send again" : "Resend"}</button></td></tr>`;
  const draw = guard(async () => {
    const qs = new URLSearchParams({status: f.status, kind: f.kind, q: f.q, days: f.days, page: f.page});
    const d = await api("/api/admin/emails?" + qs);
    $("#em_note").innerHTML = d.configured ? "" : `<div class="card sobanner warn" style="margin-bottom:14px"><span class="sodot"></span><div><b>Email is not set up</b><div class="muted">Nothing can be sent until you add the mail server. <a href="#/setup/mail">Open Mail server</a></div></div></div>`;
    const kinds = $("#em_k"); if (kinds.options.length === 1) d.kinds.forEach(k => kinds.add(new Option(k.name, k.id)));
    $("#em_s").querySelectorAll("button").forEach(b => { b.classList.toggle("on", b.dataset.s === f.status); if (b.dataset.s === "failed") b.textContent = `Failed${d.failed ? " (" + d.failed + ")" : ""}`; if (b.dataset.s === "sent") b.textContent = `Sent (${d.sent})`; });
    $("#em_all").hidden = !d.to_resend; $("#em_all").textContent = `Send all failed again (${d.to_resend})`;
    $("#em_list").innerHTML = d.rows.length
      ? `<section class="card"><table><thead><tr><th>When</th><th>To</th><th>Email</th><th>Result</th><th></th></tr></thead><tbody>${d.rows.map(row).join("")}</tbody></table></section>
         <div class="row" style="gap:12px;align-items:center;margin-top:12px"><button id="em_prev" ${d.page <= 1 ? "disabled" : ""}>Newer</button><span class="muted">Page ${d.page} of ${d.pages} · ${d.total} email${d.total === 1 ? "" : "s"}</span><button id="em_next" ${d.page >= d.pages ? "disabled" : ""}>Older</button></div>`
      : `<section class="card"><p class="muted" style="margin:0">${f.status || f.q || f.kind ? "No email matches this." : "No email has been sent in this time. Emails appear here as soon as the studio sends one."}</p></section>`;
    if ($("#em_prev")) { $("#em_prev").onclick = () => { f.page--; draw(); }; $("#em_next").onclick = () => { f.page++; draw(); }; }
    document.querySelectorAll(".emrow").forEach(tr => {
      const id = tr.dataset.id;
      tr.querySelector(".em_again").onclick = guard(async e => {
        const b = e.target; if (b.disabled) return;
        const ok = tr.querySelector(".badge.uploaded") && !tr.querySelector(".badge.failed");
        if (ok && !confirm("This email already arrived. Send it again to the same address?")) return;
        b.disabled = true; b.textContent = "Sending…";
        try { const r = await api(`/api/admin/emails/${id}/resend`, {method: "POST"}); toast(r.message || "Sent"); } catch (err) { toast(err.message, true); }
        draw();
      });
      tr.querySelector(".em_view").onclick = guard(async () => {
        const open = tr.nextElementSibling && tr.nextElementSibling.classList.contains("emview");
        document.querySelectorAll(".emview").forEach(x => x.remove()); if (open) return;
        const m = await api(`/api/admin/emails/${id}`);
        const view = document.createElement("tr"); view.className = "emview";
        view.innerHTML = `<td colspan="5"><div class="muted" style="margin-bottom:6px">To: <b>${esc(m.to)}</b> · Subject: <b>${esc(m.subject)}</b></div>
          ${m.html ? `<iframe sandbox="" style="width:100%;height:320px;border:1px solid var(--line);border-radius:10px;background:#fff"></iframe>` : `<pre style="white-space:pre-wrap;margin:0;font:inherit"></pre>`}
          ${m.has_image ? `<div class="muted" style="margin-top:6px">The thumbnail picture is attached when it is sent.</div>` : ""}</td>`;
        tr.after(view);
        if (m.html) view.querySelector("iframe").srcdoc = m.html; else view.querySelector("pre").textContent = m.text;
      });
    });
  });
  let t = null;
  $("#em_q").oninput = () => { clearTimeout(t); t = setTimeout(() => { f.q = $("#em_q").value.trim(); f.page = 1; draw(); }, 300); };
  $("#em_k").onchange = () => { f.kind = $("#em_k").value; f.page = 1; draw(); };
  $("#em_d").onchange = () => { f.days = +$("#em_d").value; f.page = 1; draw(); };
  $("#em_s").querySelectorAll("button").forEach(b => b.onclick = () => { f.status = b.dataset.s; f.page = 1; draw(); });
  $("#em_all").onclick = guard(async () => {
    if (!confirm("Send every email that failed in the last 7 days again?")) return;
    $("#em_all").disabled = true;
    try { const r = await api("/api/admin/emails/resend-failed", {method: "POST"}); toast(`${r.sent} of ${r.tried} sent${r.failed ? `, ${r.failed} failed again` : ""}`, !!r.failed && !r.sent); } finally { $("#em_all").disabled = false; }
    draw();
  });
  await draw();
}

/* ---- Templates: how the emails members receive look and read */
async function emailTemplatesPage() {
  $("#main").innerHTML = `<h1>Emails</h1>${emailTabs("templates")}
    <section class="card"><div class="sechead"><h2>Email templates</h2></div><p class="secdesc">Change how the emails members receive look and read: the subject, heading, message, button and footer. Use one template for all emails, or give a kind of email its own.</p><div id="tplcfg" class="muted">Loading…</div></section>`;
  const box = $("#tplcfg");
  const o = await api("/api/email-templates");
  if (!box.isConnected) return;
  box.classList.remove("muted");
  const q = s => box.querySelector(s);
  box.innerHTML = `
    <div class="field"><label>Which email</label><select id="tpl_s"><option value="default">All emails (the standard template)</option>${o.kinds.map(k => `<option value="${esc(k.id)}">Only: ${esc(k.name)}</option>`).join("")}</select>
      <div class="help">Change the wording for all emails, or give one kind of email its own wording. A field you leave empty uses the standard template.</div></div>
    <div class="field"><label for="tpl_idea">Make it with AI</label><input id="tpl_idea" maxlength="400" placeholder="Optional: what you want, e.g. friendly and excited, short, thank the member">
      <div class="aifillrow"><button type="button" class="aifill" id="tpl_ai">✦ Make with AI</button><span class="muted aimsg" id="tpl_aimsg"></span></div>
      <div class="help">The AI writes the subject, heading, message, button and footer for the email chosen above. Check it in the preview, then press Save.</div></div>
    <div class="help" style="margin:8px 0 14px">Words you can use (they are filled in when the email is sent): ${o.placeholders.map(p => `<code>${esc(p)}</code>`).join(" ")}. Every member who gets an email pays a small token fee, set in Money → Prices.</div>
    <div id="tpl_f"></div>
    <div class="row" style="margin-top:14px;gap:10px;flex-wrap:wrap"><button class="pri" id="tpl_sv">Save this template</button><button id="tpl_rs">Back to the standard wording</button><button id="tpl_t">Send me a test email</button><span class="muted" id="tpl_r"></span></div>
    <h3 style="margin:18px 0 6px">Preview</h3><div class="help" id="tpl_sub" style="margin-bottom:6px"></div>
    <iframe id="tpl_pv" sandbox="" style="width:100%;height:300px;border:1px solid var(--line);border-radius:10px;background:#fff"></iframe>`;
  const scope = () => q("#tpl_s").value;
  const mine = () => scope() === "default" ? (o.default || {}) : ((o.by_kind || {})[scope()] || {});
  const paint = () => {
    const inherit = scope() === "default" ? o.standard : {...o.standard, ...(o.default || {})};
    q("#tpl_f").innerHTML = o.fields.map(x => `<div class="field"><label>${esc(x.label)}</label>${x.big
      ? `<textarea data-tf="${x.k}" rows="3" maxlength="${x.max}" placeholder="${esc(inherit[x.k] || "")}">${esc(mine()[x.k] || "")}</textarea>`
      : `<input data-tf="${x.k}" maxlength="${x.max}" value="${esc(mine()[x.k] || "")}" placeholder="${esc(inherit[x.k] || "")}">`}<div class="help">${esc(x.help)}</div></div>`).join("");
    q("#tpl_f").querySelectorAll("[data-tf]").forEach(i => i.oninput = preview);
    preview();
  };
  const fields = () => { const r = {}; q("#tpl_f").querySelectorAll("[data-tf]").forEach(i => r[i.dataset.tf] = i.value); return r; };
  let timer = null;
  const preview = () => { clearTimeout(timer); timer = setTimeout(async () => {
    try { const r = await api("/api/email-templates/preview", {method: "POST", body: {scope: scope(), fields: fields()}}); q("#tpl_sub").innerHTML = "Subject: <b>" + esc(r.subject) + "</b>"; q("#tpl_pv").srcdoc = r.html; }
    catch (e) { q("#tpl_sub").textContent = e.message; }
  }, 250); };
  q("#tpl_s").onchange = paint;
  q("#tpl_ai").onclick = async () => {
    const b = q("#tpl_ai"), msg = q("#tpl_aimsg");
    b.disabled = true; b.textContent = "✦ Writing…"; msg.textContent = "";
    try {
      const r = await api("/api/email-templates/ai", {method: "POST", body: {scope: scope(), idea: q("#tpl_idea").value}});
      q("#tpl_f").querySelectorAll("[data-tf]").forEach(i => { if (r.fields[i.dataset.tf] !== undefined) i.value = r.fields[i.dataset.tf]; });
      preview(); msg.textContent = "Done. Check the preview, then press Save.";
    } catch (e) { msg.textContent = e.message; }
    finally { b.disabled = false; b.textContent = "✦ Make with AI"; }
  };
  q("#tpl_sv").onclick = guard(async () => { const r = await api("/api/email-templates", {method: "PUT", body: {scope: scope(), fields: fields()}}); Object.assign(o, r); toast("Template saved"); paint(); });
  q("#tpl_rs").onclick = guard(async () => { const r = await api("/api/email-templates?scope=" + encodeURIComponent(scope()), {method: "DELETE"}); Object.assign(o, r); toast("Back to the standard wording"); paint(); });
  q("#tpl_t").onclick = guard(async () => {
    q("#tpl_r").textContent = "Sending…";
    try { const r = await api("/api/email-templates/test", {method: "POST", body: {scope: scope(), fields: fields()}}); q("#tpl_r").innerHTML = `<span style="color:var(--ok)">✔</span> ${esc(r.message)} <a href="#/emails">See it in the list</a>`; }
    catch (e) { q("#tpl_r").innerHTML = `<span style="color:var(--bad)">✖</span> ${esc(e.message)}`; }
  });
  paint();
}
