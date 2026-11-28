/* AI usage (owner): what each AI platform really did, in that platform's own numbers. */
"use strict";
/* ------------------------------------------------------------ AI usage (owner), one platform at a time */
async function aiusage() {
  let days = 7, user = "";
  const want = location.hash.split("/")[2] || "";                  // #/aiusage/deepseek opens that platform
  const num = n => Number(n || 0).toLocaleString();
  const min = s => num(Math.round(s / 60 * 10) / 10);
  const UNIT = {image: "Pictures made", voice: "Characters spoken", video: "AI video seconds", captions: "Minutes of speech", search: "Web searches", safety: "Clips checked"};
  const KIND = {text: "Text AI", image: "Pictures", voice: "Voice", video: "AI video", captions: "Captions", search: "Web search", safety: "Safety check"};
  $("#main").innerHTML = `<h1>AI</h1>${studioTabs("ai", "usage")}
    <div class="aitabs" id="ai_tabs" role="tablist"></div>
    <div class="toolbar"><label style="margin:0">Period</label>
      <select id="aiu_days">${[[1, "Last 24 hours"], [7, "Last 7 days"], [30, "Last 30 days"], [90, "Last 90 days"], [365, "Last year"]].map(([v, l]) => `<option value="${v}" ${v === days ? "selected" : ""}>${l}</option>`).join("")}</select>
      <label style="margin:0">Member</label><select id="aiu_user"><option value="">Everyone</option></select>
      <span class="grow"></span><a class="btn" id="aiu_csv" href="#">Download CSV</a></div>
    <div class="audnote">These are the real numbers each AI platform reported to the studio: tokens in and out, pictures, characters, seconds. They are not studio tokens and not dollars. They should be close to each provider's own dashboard, but they are not the invoice. A call marked <b>counted by size</b> is one where the platform did not report its tokens, so the studio counted about 4 characters per token.</div>
    <div id="ai_body"></div>`;
  let data = null;
  const head = cols => `<tr>${cols.map(c => `<th>${c}</th>`).join("")}</tr>`;
  const est = r => r.estimated ? ` <span class="muted" title="The platform did not report its tokens, so they were counted by size">(${num(r.estimated)} counted by size)</span>` : "";
  const sizeOf = (kind, v) => kind === "captions" ? `${min(v)} min` : `${num(v)}`;
  const callRow = c => `<tr><td class="muted">${when(c.t)}</td><td>${esc(c.member)}</td><td>${esc(c.name)}${c.model ? ` <span class="muted">${esc(c.model)}</span>` : ""}</td><td>${esc(c.task || "-")}</td>
    <td>${c.kind === "text" ? `${num(c.tokens_in)} in / ${num(c.tokens_out)} out${c.estimated ? ' <span class="muted">(by size)</span>' : ""}` : `${num(c.units)} ${esc(c.unit)}`}</td>
    <td>${c.ok ? '<span class="badge uploaded">ok</span>' : `<span class="badge declined" title="${esc(c.error)}">failed</span> <span class="muted">${esc((c.error || "").slice(0, 70))}</span>`}</td></tr>`;
  const callsTable = list => list.length ? `<table>${head(["When", "Member", "Service", "For", "Size", "Result"])}${list.map(callRow).join("")}</table>` : `<p class="muted">Nothing yet.</p>`;

  const tabs = () => {
    const cur = data.platform || "";
    $("#ai_tabs").innerHTML = `<a class="${cur === "" ? "on" : ""}" href="#/aiusage">All platforms</a>` + data.platforms.map(p => `<a class="${cur === p.id ? "on" : ""} ${p.has_data ? "" : "idle"}" href="#/aiusage/${p.id}" title="${esc(p.about)}">${esc(p.name)}${p.has_data ? `<i>${num(p.calls)}</i>` : ""}</a>`).join("");
  };

  const overview = () => {
    const d = data, used = d.platforms.filter(p => p.has_data), idle = d.platforms.filter(p => !p.has_data);
    $("#ai_body").innerHTML = (used.length ? `<div class="aicards">${used.map(p => `<a class="card aipl" href="#/aiusage/${p.id}"><div class="aiplh"><b>${esc(p.name)}</b><span class="muted">${num(p.calls)} call${p.calls === 1 ? "" : "s"}${p.failed ? ` · <span style="color:var(--bad)">${num(p.failed)} failed</span>` : ""}</span></div>
        <div class="aiplv">${p.lines.map(l => `<div><div class="n">${num(l.value)}</div><div class="l">${esc(l.label)}</div></div>`).join("")}</div><div class="muted aiplabout">${esc(p.about)}</div></a>`).join("")}</div>`
      : `<section class="card"><p class="muted" style="margin:0">No AI calls were recorded in this period. The page started counting when it was added, so older work is not here.</p></section>`) +
      (idle.length ? `<p class="muted" style="margin:14px 0 18px">Nothing used in this period: ${idle.map(p => `<a href="#/aiusage/${p.id}">${esc(p.name)}</a>`).join(", ")}.</p>` : "") +
      `<section class="card"><div class="sechead"><h2>Latest calls, all platforms</h2><span class="muted">Newest first. Open a platform for its own numbers.</span></div>${callsTable(d.recent)}</section>`;
  };

  const platformPage = () => {
    const d = data, x = d.detail, p = x.platform;
    const k = (n, l, sub) => `<div class="card kpi"><div><div class="n">${n}</div><div class="l">${l}${sub ? `<br><span class="muted">${sub}</span>` : ""}</div></div></div>`;
    const kpis = x.rows.flatMap(r => r.kind === "text"
      ? [k(num(r.tokens_in), `${esc(r.name)}: input tokens`, `${num(r.calls - r.failed)} answered, ${num(r.failed)} failed`), k(num(r.tokens_out), "Output tokens", `about ${num(r.avg_in)} in / ${num(r.avg_out)} out per call`)]
      : [k(sizeOf(r.kind, r.units), `${esc(r.name)}: ${(UNIT[r.kind] || "units").toLowerCase()}`, `${num(r.calls - r.failed)} done${r.failed ? `, ${num(r.failed)} refused or failed` : ""}`)]);
    const kinds = [...new Set(x.rows.map(r => r.kind))];
    const perKind = kinds.map(kind => {
      const rows = x.rows.filter(r => r.kind === kind);
      const cols = kind === "text" ? ["Service", "Calls", "Failed", "Input tokens", "Output tokens", "Total", "Average per call (in / out)"] : ["Service", "Calls", "Failed", UNIT[kind] || "Units", "Failed tries (units)"];
      const body = rows.map(r => kind === "text" ? `<tr><td><b>${esc(r.name)}</b></td><td>${num(r.calls)}${est(r)}</td><td>${num(r.failed)}</td><td>${num(r.tokens_in)}</td><td>${num(r.tokens_out)}</td><td>${num(r.tokens_in + r.tokens_out)}</td><td class="muted">${num(r.avg_in)} / ${num(r.avg_out)}</td></tr>`
        : `<tr><td><b>${esc(r.name)}</b></td><td>${num(r.calls)}</td><td>${num(r.failed)}</td><td>${sizeOf(kind, r.units)}</td><td>${r.failed_units ? num(r.failed_units) : '<span class="muted">-</span>'}</td></tr>`).join("");
      return `<h3 style="margin:14px 0 6px">${KIND[kind] || kind}</h3><table>${head(cols)}${body}</table>`;
    }).join("");
    const modelRows = x.models.length ? `<table>${head(["Service", "Model", "Calls", "Failed", "Input tokens", "Output tokens", "Pictures / characters / seconds"])}${x.models.map(m => `<tr><td>${esc(m.name)}</td><td>${m.model.startsWith("(") ? `<span class="muted">${esc(m.model)}</span>` : `<b>${esc(m.model)}</b>`}</td><td>${num(m.calls)}</td><td>${num(m.failed)}</td><td>${m.kind === "text" ? num(m.tokens_in) : '<span class="muted">-</span>'}</td><td>${m.kind === "text" ? num(m.tokens_out) : '<span class="muted">-</span>'}</td><td>${m.kind === "text" ? '<span class="muted">-</span>' : sizeOf(m.kind, m.units)}</td></tr>`).join("")}</table><p class="muted" style="margin:8px 0 0">"(not recorded)" are calls made before the studio saved the model name, or by a part of the studio that does not know it.</p>` : `<p class="muted">Nothing yet.</p>`;
    const memRows = x.by_member.length ? `<table>${head(["Member", "Calls", "Failed", "Input tokens", "Output tokens", "Pictures / characters / seconds"])}${x.by_member.map(m => `<tr><td><b>${esc(m.name)}</b>${m.role === "owner" ? ' <span class="muted">(owner)</span>' : ""}</td><td>${num(m.calls)}</td><td>${num(m.failed)}</td><td>${num(m.tokens_in)}</td><td>${num(m.tokens_out)}</td><td>${m.units ? num(m.units) : '<span class="muted">-</span>'}</td></tr>`).join("")}</table>` : `<p class="muted">Nothing yet.</p>`;
    const taskRows = x.by_task.length ? `<table>${head(["For", "Service", "Calls", "Failed", "Input tokens", "Output tokens", "Pictures / characters / seconds"])}${x.by_task.map(t => `<tr><td>${esc(t.task)}</td><td>${esc(t.name)}</td><td>${num(t.calls)}</td><td>${num(t.failed)}</td><td>${t.kind === "text" ? num(t.tokens_in) : '<span class="muted">-</span>'}</td><td>${t.kind === "text" ? num(t.tokens_out) : '<span class="muted">-</span>'}</td><td>${t.kind === "text" ? '<span class="muted">-</span>' : sizeOf(t.kind, t.units)}</td></tr>`).join("")}</table>` : `<p class="muted">Nothing yet.</p>`;
    $("#ai_body").innerHTML = `<section class="card aihead"><h2 style="margin:0">${esc(p.name)}</h2><div class="muted">${esc(p.about)}</div></section>
      ${x.rows.length ? `<div class="kpis">${kpis.join("")}</div><section class="card" style="margin-bottom:18px"><div class="sechead"><h2>Totals</h2></div>${perKind}</section>` : `<section class="card" style="margin-bottom:18px"><p class="muted" style="margin:0">${esc(p.name)} was not used in this period.</p></section>`}
      <section class="card" style="margin-bottom:18px"><div class="sechead"><h2>By model</h2><span class="muted">Which model answered.</span></div>${modelRows}</section>
      <section class="card" style="margin-bottom:18px"><div class="sechead"><h2>Day by day</h2><select id="aiu_svc"></select></div><div id="aiu_chart"></div></section>
      <section class="card" style="margin-bottom:18px"><div class="sechead"><h2>What it was used for</h2></div>${taskRows}</section>
      <section class="card" style="margin-bottom:18px"><div class="sechead"><h2>By member</h2></div>${memRows}</section>
      <section class="card" style="margin-bottom:18px"><div class="sechead"><h2>Failures and refusals</h2><span class="muted">The latest calls ${esc(p.name)} did not answer or refused.</span></div>${x.failures.length ? callsTable(x.failures) : `<p class="muted">No failed calls in this period.</p>`}</section>
      <section class="card"><div class="sechead"><h2>Latest calls</h2></div>${callsTable(d.recent)}</section>`;
    const sel = $("#aiu_svc"), keys = Object.keys(x.per_day).sort();
    const nameOf = key => { const [kind, svc] = key.split(":"), r = x.rows.find(r => r.kind === kind && r.service === svc); return r ? r.name : key; };
    sel.innerHTML = keys.map(key => `<option value="${key}">${esc(nameOf(key))}</option>`).join("") || `<option value="">No data</option>`;
    const chart = () => {
      const key = sel.value, series = x.per_day[key]; if (!series) { $("#aiu_chart").innerHTML = `<p class="muted">Nothing to draw yet.</p>`; return; }
      const kind = key.split(":")[0], isText = kind === "text";
      const val = v => isText ? v.tokens_in + v.tokens_out : kind === "captions" ? Math.round(v.units / 60 * 10) / 10 : v.units;
      const unit = isText ? "tokens (in + out)" : ({image: "pictures", voice: "characters", video: "seconds", captions: "minutes", search: "searches", safety: "clips"})[kind];
      const span = Math.min(d.days, 90), out = [];
      for (let i = span - 1; i >= 0; i--) { const dt = new Date(Date.now() - i * 864e5).toISOString().slice(0, 10); out.push([dt, series[dt] ? val(series[dt]) : 0, series[dt] ? series[dt].calls : 0]); }
      const max = Math.max(1, ...out.map(o => o[1]));
      $("#aiu_chart").innerHTML = `<div class="aibars" role="img" aria-label="Usage per day">${out.map(([dt, v, c]) => `<i style="height:${Math.max(v ? 4 : 1, Math.round(100 * v / max))}%" title="${dt}: ${num(v)} ${unit}, ${c} call${c === 1 ? "" : "s"}"></i>`).join("")}</div>
        <div class="row muted" style="justify-content:space-between;margin-top:6px"><span>${out[0][0]}</span><span>Tallest day: ${num(max)} ${unit}</span><span>${out[out.length - 1][0]} (today)</span></div>`;
    };
    sel.onchange = chart; chart();
  };

  const load = guard(async () => {
    days = +$("#aiu_days").value; user = $("#aiu_user").value;
    const q = `days=${days}${user ? "&user=" + encodeURIComponent(user) : ""}`;
    data = await api(`/api/admin/ai-usage?${q}${want ? "&platform=" + encodeURIComponent(want) : ""}`);
    const u = $("#aiu_user"); if (u.options.length <= 1) { data.users.forEach(x => u.insertAdjacentHTML("beforeend", `<option value="${esc(x.id)}">${esc(x.name)}</option>`)); u.value = user; }
    $("#aiu_csv").href = `/api/admin/ai-usage.csv?${q}`;
    tabs();
    data.detail ? platformPage() : overview();
  });
  $("#aiu_days").onchange = load; $("#aiu_user").onchange = load;
  await load();
}
