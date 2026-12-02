/* Categories (a video game or any other topic). The file and the routes keep their old name "games". */
"use strict";
/* ------------------------------------------------------------ games */
let CATTYPES = [{id: "game", name: "Video game", twitch: true, builtin: true}, {id: "topic", name: "Any other topic", twitch: false, builtin: true}];
const typeOpts = cur => CATTYPES.map(t => `<option value="${esc(t.id)}" ${(cur || "game") === t.id ? "selected" : ""}>${esc(t.name)}</option>`).join("") + `<option value="__new">＋ Add a new type…</option>`;
const gameFields = g => `
  <div class="grid g2" style="gap:0 16px">
    <div><label>Category name</label><input data-f="name" maxlength="60" value="${esc(g.name || "")}" placeholder="e.g. Fortnite, Cooking, Space facts"><div class="aifillrow"><button type="button" class="aifill">✦ ${g.id ? "Refresh with AI" : "Fill with AI"}</button><span class="muted aimsg"></span></div></div>
    <div><label>Type</label><select data-f="kind" class="nopk">${typeOpts(g.kind)}</select><div class="help">The type tells the AI how to describe this category and how its pictures should look.</div><div class="typenew" hidden></div></div>
    <div><label>Thumbnail label</label><input data-f="thumb_label" maxlength="20" value="${esc(g.thumb_label || "")}" placeholder="short text on thumbnails"></div>
    <div class="twfield"><label>Twitch categories (optional, one per line)</label><textarea data-f="twitch_category" rows="3" style="min-height:74px" placeholder="as shown on twitch.tv/directory. Leave empty if it is not on Twitch">${esc(g.twitch_category || "")}</textarea></div>
    <div><label>YouTube searches (one per line, each one is searched)</label><textarea data-f="youtube_query" rows="3" style="min-height:74px" placeholder="e.g. Fortnite funny moments&#10;Fortnite best clips&#10;Fortnite fails">${esc(g.youtube_query || "")}</textarea></div>
  </div>
  <label>Hashtags (comma separated, no #)</label><input data-f="hashtags" value="${esc((g.hashtags || []).join(", "))}" placeholder="Fortnite, FortniteClips"><div class="aisum" hidden></div>`;
/* The Type select: show or hide the Twitch field for the chosen type, and add a new type without leaving the form. */
const typeOf = id => CATTYPES.find(t => t.id === id) || CATTYPES[0];
function typeFormHtml(t) {
  return `<div class="tfrm"><label>Type name</label><input class="tf_name" maxlength="30" value="${esc(t.name || "")}" placeholder="e.g. Cooking, News, Fitness">
    <label>How should the AI describe a category of this type?</label><input class="tf_about" maxlength="120" value="${esc(t.ai_about || "")}" placeholder="e.g. a cooking channel about {name}"><div class="help">{name} is replaced by the category. Leave empty for the default.</div>
    <label>How should its pictures look?</label><input class="tf_art" maxlength="160" value="${esc(t.ai_art || "")}" placeholder="e.g. about {name}, bright food photography"><div class="help">Leave empty for a vivid cinematic photo style.</div>
    <label class="pjchk" style="margin:8px 0"><input type="checkbox" class="tf_tw" ${t.twitch ? "checked" : ""}><span>Categories of this type can be found on Twitch</span></label></div>`;
}
const readType = box => ({name: box.querySelector(".tf_name").value, ai_about: box.querySelector(".tf_about").value, ai_art: box.querySelector(".tf_art").value, twitch: box.querySelector(".tf_tw").checked});
function wireKind(root) {
  const sel = root.querySelector("[data-f=kind]"); if (!sel) return;
  const tw = root.querySelector(".twfield"), box = root.querySelector(".typenew");
  const sync = () => { const t = typeOf(sel.value); if (tw) tw.hidden = !t.twitch && !root.querySelector("[data-f=twitch_category]").value.trim(); };
  sel.dataset.last = sel.value; sync();
  sel.addEventListener("change", guard(async () => {
    if (sel.value !== "__new") { sel.dataset.last = sel.value; box.hidden = true; sync(); return; }
    box.hidden = false; box.innerHTML = typeFormHtml({}) + `<div class="row" style="gap:8px"><button type="button" class="pri tf_save">Save type</button><button type="button" class="tf_cancel">Cancel</button></div>`;
    box.querySelector(".tf_cancel").onclick = () => { box.hidden = true; sel.value = sel.dataset.last; sync(); };
    box.querySelector(".tf_save").onclick = guard(async () => {
      const t = await api("/api/category-types", {method: "POST", body: readType(box)});
      CATTYPES.push(t); document.querySelectorAll("select[data-f=kind]").forEach(s => { const cur = s.value; s.innerHTML = typeOpts(cur === "__new" ? s.dataset.last : cur); });
      sel.value = t.id; sel.dataset.last = t.id; box.hidden = true; sync(); toast("Type added");
    });
  }));
  root._syncTwitch = sync;
}
/* "Fill with AI": the studio researches the game name on the web and fills in the fields below it. Nothing is saved until the member presses Add or Save. */
function wireAi(root) {
  const btn = root.querySelector(".aifill"); if (!btn) return;
  const msg = root.querySelector(".aimsg"), sum = root.querySelector(".aisum");
  btn.onclick = guard(async () => {
    const name = root.querySelector("[data-f=name]").value.trim();
    if (name.length < 2) throw new Error("Type the name of the game first.");
    const label0 = btn.textContent; btn.disabled = true; btn.textContent = "Researching the game…"; msg.textContent = "Searching the web for what is current. This can take up to a minute.";
    try {
      const {id} = await api("/api/games/ai-fill", {method: "POST", body: {name}});
      let r = {status: "running"};
      for (let i = 0; i < 60 && r.status === "running"; i++) { await new Promise(s => setTimeout(s, 2000)); if (!root.isConnected) return; r = await api("/api/games/ai-fill/" + id); }
      if (r.status === "running") throw new Error("This is taking too long. Try again in a moment.");
      if (r.status === "error") throw new Error(r.error || "The AI could not fill this in.");
      const d = r.result, set = (f, v) => { const el = root.querySelector(`[data-f=${f}]`); if (el) { el.value = v; el.classList.add("aifilled"); } };
      set("thumb_label", d.thumb_label); set("twitch_category", d.twitch_categories.join("\n")); set("youtube_query", d.youtube_searches.join("\n")); set("hashtags", d.hashtags.join(", ")); if (d.kind) { set("kind", d.kind); if (root._syncTwitch) root._syncTwitch(); }
      sum.hidden = false;
      sum.innerHTML = `<b>✦ ${esc(d.ai)} suggested these.</b> ${d.trending ? esc(d.trending) : ""}<div class="muted" style="margin-top:6px">${d.notes.map(esc).join(" ")}${d.game && d.game.toLowerCase() !== name.toLowerCase() ? ` Official name: ${esc(d.game)}.` : ""} Read them, change anything, then ${root.querySelector("[data-a=save]") ? "press Save" : "press Add category"}.</div>`;
      toast("Filled in. Check it, then save.");
    } finally { btn.disabled = false; btn.textContent = label0; msg.textContent = ""; }
  });
}
const readFields = root => { const o = {}; root.querySelectorAll("[data-f]").forEach(i => o[i.dataset.f] = i.value); return o; };

async function games() {
  $("#main").innerHTML = `<h1>Categories</h1><p style="margin:0 0 12px"><a href="#/create">← Back to Create</a></p>
    <div class="toolbar"><button class="pri" id="newbtn">${svg("create")}<span>Add a category</span></button><button id="typesbtn" type="button">Manage types</button></div>
    <div class="card" id="typescard" hidden style="margin-bottom:18px"><h2>Your types</h2><p class="muted" style="margin-top:0">The built-in types are Video game and Any other topic. Add your own, for example Cooking or News. A type says how the AI describes its categories and how their pictures look.</p><div id="typelist"></div></div>
    <div class="card" id="newcard" hidden style="margin-bottom:18px"><h2>Add a category</h2><div id="newg">${gameFields({})}</div>
      <div class="row" style="margin-top:16px"><button class="pri" id="addg">Add category</button><button id="cancelnew">Cancel</button>
      <span class="muted">Leave the other fields blank to fill them in automatically from the name, or press Fill with AI.</span></div></div>
    <div class="gcards" id="glist"></div>`;
  try { CATTYPES = await api("/api/category-types"); } catch (e) {}
  $("#newg").innerHTML = gameFields({});
  wireAi($("#newg")); wireKind($("#newg"));
  $("#newbtn").onclick = () => { $("#newcard").hidden = false; $("#newg [data-f=name]").focus(); };
  $("#typesbtn").onclick = () => { $("#typescard").hidden = !$("#typescard").hidden; drawTypes(); };
  $("#cancelnew").onclick = () => { $("#newcard").hidden = true; };
  const load = guard(async () => {
    const list = await api("/api/games");
    $("#glist").innerHTML = list.length ? list.map(g => `<article class="gcard ${g.enabled ? "" : "off"}" data-id="${esc(g.id)}">
        <header><div class="gicon">${esc((g.name || "?")[0].toUpperCase())}</div><div class="gt"><b>${esc(g.name)}</b><div class="muted">${(g.kind || "game") !== "game" ? typeOf(g.kind).name + " · " : ""}${g.videos} videos · ${g.clips} clips</div></div>
          <label class="switch" title="${g.enabled ? "Enabled" : "Disabled"}"><input type="checkbox" data-f-en ${g.enabled ? "checked" : ""}><span></span></label></header>
        <dl class="gmeta"><div><dt>Twitch categories</dt><dd>${esc((g.twitch_category || "-").split("\n").join(" · "))}</dd></div><div><dt>YouTube searches</dt><dd>${esc((g.youtube_query || "-").split("\n").join(" · "))}</dd></div></dl>
        <div class="chips">${(g.hashtags || []).map(t => `<span class="chip">#${esc(t)}</span>`).join("") || '<span class="muted">No hashtags</span>'}</div>
        <details class="more"><summary>Edit settings</summary>${gameFields(g)}
          <div class="row"><button class="pri" data-a="save">Save</button><button data-a="test">Test sources</button><button class="dng" data-a="del">Delete</button></div></details>
        <div class="muted" data-out></div></article>`).join("")
      : emptyState("games", "No categories yet", "Add your first category (a game or any topic) to start making videos.");
    $("#glist").querySelectorAll(".gcard[data-id]").forEach(card => {
      const id = card.dataset.id, out = card.querySelector("[data-out]");
      wireAi(card); wireKind(card);
      card.querySelector("[data-f-en]").onchange = guard(async e => { await api(`/api/games/${id}`, {method: "PATCH", body: {enabled: e.target.checked}}); toast(e.target.checked ? "Category enabled" : "Category disabled"); load(); });
      card.querySelector("[data-a=save]").onclick = guard(async () => { await api(`/api/games/${id}`, {method: "PATCH", body: readFields(card)}); toast("Saved"); load(); });
      card.querySelector("[data-a=del]").onclick = guard(async () => {
        if (!confirm("Delete this category? Its existing videos and clips are kept.")) return;
        await api(`/api/games/${id}`, {method: "DELETE"}); toast("Deleted"); load();
      });
      card.querySelector("[data-a=test]").onclick = guard(async () => {
        out.textContent = "Testing (can take ~10 seconds)…";
        await api(`/api/games/${id}`, {method: "PATCH", body: readFields(card)});
        const r = await api(`/api/games/${id}/test`, {method: "POST"});
        const mark = x => `<span style="color:var(--${x.ok ? "ok" : "warn"})">${x.ok ? "✔" : "!"}</span>`;
        out.innerHTML = `${mark(r.twitch)} Twitch: ${esc(r.twitch.message)}<br>${mark(r.youtube)} YouTube: ${esc(r.youtube.message)}`;
      });
    });
  });
  $("#addg").onclick = guard(async () => { await api("/api/games", {method: "POST", body: readFields($("#newg"))}); toast("Category added"); games(); });
  await load();
}


/* Manage types: edit or delete the types you added */
function drawTypes() {
  const mine = CATTYPES.filter(t => !t.builtin), box = document.getElementById("typelist"); if (!box) return;
  box.innerHTML = mine.length ? mine.map(t => `<details class="more" data-t="${esc(t.id)}"><summary><b>${esc(t.name)}</b><span class="muted">${t.twitch ? "on Twitch" : "not on Twitch"}</span></summary>${typeFormHtml(t)}
      <div class="row" style="gap:8px"><button class="pri tt_save">Save</button><button class="dng tt_del">Delete</button></div></details>`).join("") : `<p class="muted" style="margin:0">You have not added a type yet. Choose "＋ Add a new type…" in the Type list of a category.</p>`;
  box.querySelectorAll("details[data-t]").forEach(d => {
    const id = d.dataset.t;
    d.querySelector(".tt_save").onclick = guard(async () => { const t = await api(`/api/category-types/${id}`, {method: "PATCH", body: readType(d)}); CATTYPES = CATTYPES.map(x => x.id === id ? t : x); toast("Saved"); drawTypes(); });
    d.querySelector(".tt_del").onclick = guard(async () => { if (!confirm("Delete this type?")) return; await api(`/api/category-types/${id}`, {method: "DELETE"}); CATTYPES = CATTYPES.filter(x => x.id !== id); toast("Deleted"); drawTypes(); });
  });
}
