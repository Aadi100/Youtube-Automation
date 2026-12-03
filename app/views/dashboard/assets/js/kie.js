/* Video maker (BETA, owner only): pick a kie.ai model, write a prompt, get a video. The list below the form follows every video until it is ready. */
"use strict";
function addKieMenu() {
  api("/api/kie").then(d => {
    if (!d.allowed || document.querySelector('#nav a[data-r="kie"]')) return;
    const anchor = document.querySelector('#nav a[data-r="faceless"]') || document.querySelector('#nav a[data-r="social"]'); if (!anchor) return;
    anchor.insertAdjacentHTML("afterend", `<a href="#/kie" data-r="kie">${svg("kie")}<span>Video maker <i class="betatag">Beta</i></span></a>`);
  }).catch(() => {});
}

async function kie() {
  $("#main").innerHTML = `<div id="kie_page"><p class="muted">Loading…</p></div>`;
  const C = await api("/api/kie");
  if (!C.allowed) { $("#kie_page").innerHTML = `<div class="coalert">The Video maker is in beta and only open for the owner for now.</div>`; return; }
  const opt = (list, cur, fmt) => list.map(v => `<option value="${esc(String(v))}" ${String(v) === String(cur) ? "selected" : ""}>${esc(fmt ? fmt(v) : String(v))}</option>`).join("");
  $("#kie_page").innerHTML = `<section class="fxhead"><div class="fxheadl"><span class="fxic big"><svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3.5" y="5" width="17" height="14" rx="3"/><path d="M10 9.2v5.6l5-2.8z"/></svg></span><div><h1>Video maker <i class="betatag big">Beta</i></h1>
      <p>Choose a model, write what you want to see, and kie.ai makes the video.</p></div></div></section>
    ${C.has_key ? "" : `<div class="coalert"><b>No kie.ai key yet.</b> Add it in <a href="#/setup">Setup</a> (Video maker). Then come back.</div>`}
    <section class="card fxform"><div class="grid g2" style="gap:0 18px"><div><label for="k_model">Model</label><select id="k_model" class="nopk">${C.models.map(m => `<option value="${esc(m.id)}">${esc(m.name)}</option>`).join("")}</select><div class="help" id="k_about"></div></div>
      <div id="k_custombox" hidden><label for="k_custom">Model id</label><input id="k_custom" maxlength="80" placeholder="for example ltx-2.5-fast"></div></div>
      <label for="k_prompt">What should the video show?</label><textarea id="k_prompt" rows="4" maxlength="2000" placeholder="A cinematic drone shot flying over a coastal city at sunset"></textarea>
      <div class="grid g3" style="gap:0 18px"><div><label for="k_aspect">Shape</label><select id="k_aspect" class="nopk">${opt(C.aspects, "16:9", v => v === "16:9" ? "16:9 wide" : v === "9:16" ? "9:16 tall (Shorts)" : "1:1 square")}</select></div>
        <div><label for="k_dur">Length</label><select id="k_dur" class="nopk">${opt(C.durations, 5, v => v + " seconds")}</select></div><div><label for="k_res">Quality</label><select id="k_res" class="nopk">${opt(C.resolutions, "720p")}</select></div></div>
      <div class="row" style="gap:10px;margin-top:14px"><button class="pri" id="k_make" ${C.has_key ? "" : "disabled"}>Make the video</button><span class="muted">It takes a few minutes. You can leave this page.</span></div></section>
    <div class="sechead" style="margin-top:22px"><h2>Your videos</h2><span class="muted">newest first</span></div><div id="k_list"></div>`;
  const about = () => { const m = C.models.find(x => x.id === $("#k_model").value); $("#k_about").textContent = m ? m.about : ""; $("#k_custombox").hidden = $("#k_model").value !== "other"; };
  $("#k_model").onchange = about; about();
  try { const last = localStorage.getItem("kie_last"); if (last) { const o = JSON.parse(last); if (o.model && [...$("#k_model").options].some(x => x.value === o.model)) $("#k_model").value = o.model; ["aspect", "dur", "res"].forEach(k => { if (o[k]) $("#k_" + k).value = o[k]; }); about(); } } catch (e) {}
  let timer = null;
  const card = j => {
    const o = j.options || {}, active = ["waiting", "queuing", "generating"].includes(j.status);
    const badge = `<span class="badge ${{success: "uploaded", fail: "failed", generating: "running"}[j.status] || "pending"}">${esc(j.label)}</span>`;
    const media = j.has_file ? `<video controls preload="metadata" playsinline src="/api/kie/jobs/${j.id}/file" style="width:100%;max-height:420px;border-radius:12px;background:#000"></video>`
      : j.status === "success" && j.url ? `<a class="btn pri" href="${esc(j.url)}" target="_blank" rel="noopener noreferrer">Open the video ↗</a>` : active ? `<div class="fxrun"><span class="spin"></span><span>${esc(j.label)}… this can take several minutes</span></div>` : "";
    return `<article class="card fxform" data-id="${j.id}"><div class="fxttl"><b>${esc(j.model_name)}</b> ${badge}</div><p style="margin:6px 0 10px">${esc(j.prompt)}</p>
      <div class="fxmeta"><span class="fxpill th">${esc(o.aspect_ratio || "")}</span><span class="fxpill th">${esc(o.duration || "")} s</span><span class="fxpill th">${esc(o.resolution || "")}</span>${j.credits ? `<span class="fxpill th" title="What kie.ai charged for this video">${j.credits} credits</span>` : ""}${j.created_at ? `<span class="muted">${esc(when(j.created_at))}</span>` : ""}</div>
      ${j.error ? `<div class="flerr" style="margin-top:8px">${esc(j.error)}</div>` : ""}<div style="margin-top:10px">${media}</div>
      <div class="row" style="gap:10px;margin-top:10px">${j.has_file ? `<a class="btn" href="/api/kie/jobs/${j.id}/file?download=1">Download</a>` : ""}${active ? "" : `<button class="k_del">Delete</button>`}</div></article>`;
  };
  const load = guard(async () => {
    if (!document.getElementById("k_list")) return;
    const r = await api("/api/kie/jobs"), box = $("#k_list");
    const playing = [...box.querySelectorAll("video")].some(v => !v.paused);
    if (!(playing && !r.jobs.some(j => ["waiting", "queuing", "generating"].includes(j.status)))) box.innerHTML = r.jobs.map(card).join("") || `<div class="fxempty"><b>No videos yet</b><span>Write a prompt above and press <b>Make the video</b>.</span></div>`;
    box.querySelectorAll(".k_del").forEach(b => b.onclick = guard(async () => { if (!confirm("Delete this video?")) return; await api("/api/kie/jobs/" + b.closest("[data-id]").dataset.id, {method: "DELETE"}); load(); }));
    clearTimeout(timer);
    if (r.jobs.some(j => ["waiting", "queuing", "generating"].includes(j.status)) && location.hash.startsWith("#/kie")) timer = setTimeout(load, 5000);
  });
  $("#k_make").onclick = guard(async () => {
    const b = $("#k_make"); b.disabled = true; b.textContent = "Sending…";
    const body = {model: $("#k_model").value, custom: $("#k_custom").value, prompt: $("#k_prompt").value, aspect_ratio: $("#k_aspect").value, duration: +$("#k_dur").value, resolution: $("#k_res").value};
    try { await api("/api/kie/jobs", {method: "POST", body}); try { localStorage.setItem("kie_last", JSON.stringify({model: body.model, aspect: body.aspect_ratio, dur: body.duration, res: body.resolution})); } catch (e) {} toast("Sent to kie.ai"); } finally { b.disabled = false; b.textContent = "Make the video"; }
    load();
  });
  load();
}
