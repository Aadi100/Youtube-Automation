/* Categories (a video game or any other topic) and their Types. The file and the routes keep their old name "games".
   #/games = the categories, #/games/types = the types, #/games/types/new = the type form open, #/games/add/<type id> = the new category form with a type chosen. */
"use strict";
let CATTYPES = [{id: "game", name: "Video game", description: "A video game: its season, patches, characters and funny moments.", twitch: true, builtin: true, searches: "", hashtags: "", ai_about: "the video game {name}", ai_art: "in the style of the video game {name}"},
  {id: "topic", name: "Any other topic", description: "Anything else: cooking, sport, music, news, science.", twitch: false, builtin: true, searches: "", hashtags: "", ai_about: "{name}", ai_art: "about {name}, in a vivid cinematic photographic style"}];
const typeOf = id => CATTYPES.find(t => t.id === id) || CATTYPES[0];
const gamesTabs = active => `<div class="aitabs" role="tablist">${[["cats", "Categories", "#/games"], ["types", "Types", "#/games/types"]].map(([id, label, href]) => `<a class="${id === active ? "on" : ""}" href="${href}">${label}</a>`).join("")}</div>`;
const tagWord = n => String(n || "").replace(/[^A-Za-z0-9]/g, "");
const tplFill = (tpl, name, typeName) => String(tpl || "").split("{name}").join(name).split("{type}").join(typeName || "");
/* What a new category of this type starts with (the same rule as the server: subject.starter). */
const typeStarter = (t, name) => ({
  searches: String(t.searches || "").split("\n").filter(x => x.trim()).map(x => tplFill(x, name)),
  tags: [...new Set(String(t.hashtags || "").split(",").map(x => tplFill(x.trim(), tagWord(name))).filter(x => /^[A-Za-z0-9_]+$/.test(x)))]
});

/* ------------------------------------------------------------ the category form */
const typeTiles = cur => `<div class="pkgrid typegrid" data-tiles>${CATTYPES.map(t => `<button type="button" class="pk ${t.id === cur ? "on" : ""}" data-kind="${esc(t.id)}"><b>${esc(t.name)}</b><span>${esc(t.description || (t.twitch ? "Twitch and YouTube" : "YouTube"))}</span></button>`).join("")}<a class="pk typenewtile" href="#/games/types/new"><b>＋ New type</b><span>Your own kind of topic</span></a></div>`;
const typeSelect = cur => `<select data-f="kind" class="nopk">${CATTYPES.map(t => `<option value="${esc(t.id)}" ${t.id === cur ? "selected" : ""}>${esc(t.name)}</option>`).join("")}</select>`;
const gameFields = (g, isNew) => `
  <div class="field"><label>Type</label>${isNew ? `${typeTiles(g.kind || "game")}<input type="hidden" data-f="kind" value="${esc(g.kind || "game")}">` : typeSelect(g.kind || "game")}
    <div class="help kindhelp"></div></div>
  <div class="grid g2" style="gap:0 16px">
    <div><label>Category name</label><input data-f="name" maxlength="60" value="${esc(g.name || "")}" placeholder="e.g. Fortnite, Cooking, Space facts"><div class="aifillrow"><button type="button" class="aifill">${g.id ? "Refresh with AI" : "Fill with AI"}</button><span class="muted aimsg"></span></div></div>
    <div><label>Thumbnail label</label><input data-f="thumb_label" maxlength="20" value="${esc(g.thumb_label || "")}" placeholder="short text on thumbnails"></div>
    <div class="twfield"><label>Twitch categories (optional, one per line)</label><textarea data-f="twitch_category" rows="3" style="min-height:74px" placeholder="as shown on twitch.tv/directory. Leave empty if it is not on Twitch">${esc(g.twitch_category || "")}</textarea></div>
    <div><label>YouTube searches (one per line, each one is searched)</label><textarea data-f="youtube_query" rows="3" style="min-height:74px" placeholder="e.g. Fortnite funny moments&#10;Fortnite best clips&#10;Fortnite fails">${esc(g.youtube_query || "")}</textarea></div>
  </div>
  <label>Hashtags (comma separated, no #)</label><input data-f="hashtags" value="${esc((g.hashtags || []).join(", "))}" placeholder="Fortnite, FortniteClips">
  <label>Notes for the AI (optional)</label><textarea data-f="notes" rows="2" maxlength="300" style="min-height:58px" placeholder="e.g. beginners only, no spoilers, keep it family friendly">${esc(g.notes || "")}</textarea>
  <div class="help">Used by the AI for this category's moments, titles and pictures.</div><div class="aisum" hidden></div>`;

/* The type choice (tiles or a select): show the type's help, show or hide the Twitch field, and show what the empty fields will start with. */
function wireKind(root) {
  const hid = root.querySelector("input[data-f=kind]"), sel = root.querySelector("select[data-f=kind]"), tiles = root.querySelector("[data-tiles]");
  if (!hid && !sel) return;
  const nameEl = root.querySelector("[data-f=name]"), tw = root.querySelector(".twfield"), help = root.querySelector(".kindhelp");
  const cur = () => (hid || sel).value;
  const sync = () => {
    const t = typeOf(cur()), nm = nameEl.value.trim() || "Your category", st = typeStarter(t, nm), twIn = root.querySelector("[data-f=twitch_category]");
    if (tiles) tiles.querySelectorAll("[data-kind]").forEach(b => b.classList.toggle("on", b.dataset.kind === t.id));
    if (tw) tw.hidden = !t.twitch && !twIn.value.trim();
    if (help) help.textContent = t.builtin ? (t.description || "") : `${t.description ? t.description + " " : ""}${t.twitch ? "Its categories can be found on Twitch." : "YouTube only."}`;
    const yq = root.querySelector("[data-f=youtube_query]"), ht = root.querySelector("[data-f=hashtags]");
    if (st.searches.length && yq) yq.placeholder = st.searches.join("\n");
    if (st.tags.length && ht) ht.placeholder = st.tags.join(", ");
  };
  if (tiles) tiles.addEventListener("click", e => { const b = e.target.closest("[data-kind]"); if (b) { hid.value = b.dataset.kind; sync(); } });
  if (sel) sel.addEventListener("change", sync);
  nameEl.addEventListener("input", sync);
  root._setKind = id => { if (hid) hid.value = id; if (sel) sel.value = id; sync(); };
  root._syncTwitch = sync; sync();
}

/* "Fill with AI": the studio researches the game name on the web and fills in the fields below it. Nothing is saved until the member presses Add or Save. */
function wireAi(root) {
  const btn = root.querySelector(".aifill"); if (!btn) return;
  const msg = root.querySelector(".aimsg"), sum = root.querySelector(".aisum");
  btn.onclick = guard(async () => {
    const name = root.querySelector("[data-f=name]").value.trim();
    if (name.length < 2) throw new Error("Type the name of the category first.");
    const label0 = btn.textContent; btn.disabled = true; btn.textContent = "Researching…"; msg.textContent = "Searching the web. This can take up to a minute.";
    try {
      const {id} = await api("/api/games/ai-fill", {method: "POST", body: {name}});
      let r = {status: "running"};
      for (let i = 0; i < 60 && r.status === "running"; i++) { await new Promise(s => setTimeout(s, 2000)); if (!root.isConnected) return; r = await api("/api/games/ai-fill/" + id); }
      if (r.status === "running") throw new Error("This is taking too long. Try again in a moment.");
      if (r.status === "error") throw new Error(r.error || "The AI could not fill this in.");
      const d = r.result, set = (f, v) => { const el = root.querySelector(`[data-f=${f}]`); if (el) { el.value = v; el.classList.add("aifilled"); } };
      set("thumb_label", d.thumb_label); set("twitch_category", d.twitch_categories.join("\n")); set("youtube_query", d.youtube_searches.join("\n")); set("hashtags", d.hashtags.join(", "));
      if (d.kind && root._setKind) root._setKind(d.kind);
      sum.hidden = false;
      sum.innerHTML = `<b>Suggested by ${esc(d.ai)}.</b> ${d.trending ? esc(d.trending) : ""}<div class="muted" style="margin-top:6px">${d.notes.map(esc).join(" ")}${d.game && d.game.toLowerCase() !== name.toLowerCase() ? ` Official name: ${esc(d.game)}.` : ""} Check them, then ${root.querySelector("[data-a=save]") ? "Save" : "Add category"}.</div>`;
      toast("Filled in. Check it, then save.");
    } finally { btn.disabled = false; btn.textContent = label0; msg.textContent = ""; }
  });
}
const readFields = root => { const o = {}; root.querySelectorAll("[data-f]").forEach(i => o[i.dataset.f] = i.value); return o; };
const loadTypes = async () => { try { CATTYPES = await api("/api/category-types"); } catch (e) {} };

/* ------------------------------------------------------------ the Categories tab */
async function games() {
  const seg = location.hash.split("/");
  if ((seg[2] || "") === "types") return typesPage(seg[3] === "new");
  $("#main").innerHTML = `<h1>Categories</h1>${gamesTabs("cats")}
    <div class="toolbar"><button class="pri" id="newbtn">${svg("create")}<span>Add a category</span></button><a class="btn" href="#/games/types">Manage types</a></div>
    <div class="card" id="newcard" hidden style="margin-bottom:18px"><h2>Add a category</h2><div id="newg"></div>
      <div class="row" style="margin-top:16px"><button class="pri" id="addg">Add category</button><button id="cancelnew">Cancel</button>
      <span class="muted">Empty fields start from the type.</span></div></div>
    <div class="gcards" id="glist"></div>`;
  await loadTypes();
  const preset = seg[2] === "add" && seg[3] && CATTYPES.some(t => t.id === seg[3]) ? seg[3] : "game";
  $("#newg").innerHTML = gameFields({kind: preset}, true);
  wireAi($("#newg")); wireKind($("#newg"));
  const openNew = () => { $("#newcard").hidden = false; $("#newg [data-f=name]").focus(); };
  $("#newbtn").onclick = openNew; if (seg[2] === "add") openNew();
  $("#cancelnew").onclick = () => { $("#newcard").hidden = true; };
  const load = guard(async () => {
    const list = await api("/api/games");
    $("#glist").innerHTML = list.length ? list.map(g => `<article class="gcard ${g.enabled ? "" : "off"}" data-id="${esc(g.id)}">
        <header><div class="gicon">${esc((g.name || "?")[0].toUpperCase())}</div><div class="gt"><b>${esc(g.name)}</b><div class="muted">${esc(typeOf(g.kind || "game").name)} · ${g.videos} videos · ${g.clips} clips</div></div>
          <label class="switch" title="${g.enabled ? "Enabled" : "Disabled"}"><input type="checkbox" data-f-en ${g.enabled ? "checked" : ""}><span></span></label></header>
        <dl class="gmeta"><div><dt>Twitch categories</dt><dd>${esc((g.twitch_category || "-").split("\n").join(" · "))}</dd></div><div><dt>YouTube searches</dt><dd>${esc((g.youtube_query || "-").split("\n").join(" · "))}</dd></div>${g.notes ? `<div><dt>Notes for the AI</dt><dd>${esc(g.notes)}</dd></div>` : ""}</dl>
        <div class="chips">${(g.hashtags || []).map(t => `<span class="chip">#${esc(t)}</span>`).join("") || '<span class="muted">No hashtags</span>'}</div>
        <details class="more"><summary>Edit settings</summary>${gameFields(g, false)}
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
  $("#addg").onclick = guard(async () => { await api("/api/games", {method: "POST", body: readFields($("#newg"))}); toast("Category added"); location.hash = "#/games"; games(); });
  await load();
}

/* ------------------------------------------------------------ the Types tab */
async function typesPage(openNew) {
  $("#main").innerHTML = `<h1>Categories</h1>${gamesTabs("types")}
    <p class="secdesc" style="margin:0 0 14px">A type groups categories of the same kind, like Cooking or Football. It sets the starting searches and hashtags, and how the AI words and draws them.</p>
    <div class="toolbar"><button class="pri" id="tnew">＋ Add a type</button><a class="btn" href="#/games">Back to categories</a></div>
    <div class="card" id="tform" hidden style="margin-bottom:18px"></div>
    <div class="pkgrid typecards" id="tlist"></div>`;
  await loadTypes();
  const sample = "Pasta";
  const prevHtml = (t, nm) => {
    const st = typeStarter(t, nm), about = tplFill(t.ai_about || "{name} ({type} content)", nm, t.name || "Type"), art = tplFill(t.ai_art || "about {name}, in a vivid cinematic photographic style", nm, t.name || "Type");
    return `<dl class="gmeta tprev"><div><dt>The AI calls it</dt><dd>${esc(about)}</dd></div><div><dt>Picture style</dt><dd>${esc(art)}</dd></div>
      <div><dt>YouTube searches it starts with</dt><dd>${esc(st.searches.join(" · ") || "(none: a plain default is used)")}</dd></div><div><dt>Hashtags it starts with</dt><dd>${esc(st.tags.map(x => "#" + x).join(" ") || "(none: the name is used)")}</dd></div></dl>`;
  };
  const form = (t) => {
    const box = $("#tform"); box.hidden = false;
    box.innerHTML = `<h2>${t.id ? "Edit the type" : "Add a type"}</h2>
      <div class="grid g2" style="gap:0 16px"><div><label>Name</label><input class="tf_name" maxlength="30" value="${esc(t.name || "")}" placeholder="e.g. Cooking, Football, News"></div>
        <div style="display:flex;align-items:flex-end"><label class="pjchk" style="margin:0 0 10px"><input type="checkbox" class="tf_tw" ${t.twitch ? "checked" : ""}><span>Its categories can be found on Twitch</span></label></div></div>
      <label>What is it about? (optional)</label><textarea class="tf_desc" rows="2" maxlength="200" style="min-height:58px" placeholder="e.g. Home cooking videos: quick recipes, tips and kitchen tricks">${esc(t.description || "")}</textarea>
      <div class="aifillrow"><button type="button" class="aifill tf_ai">Make with AI</button><span class="muted aimsg tf_msg">Fills the form from the name. Costs 0.1 token.</span></div>
      <label>YouTube searches a new category starts with</label><textarea class="tf_search" rows="4" maxlength="500" style="min-height:90px" placeholder="{name} best moments&#10;{name} tips and tricks&#10;{name} for beginners">${esc(t.searches || "")}</textarea>
      <div class="help">One per line, up to 6. Each needs <code>{name}</code>, for example "{name} best moments".</div>
      <label>Hashtags a new category starts with</label><input class="tf_tags" maxlength="200" value="${esc(t.hashtags || "")}" placeholder="{name}, {name}Recipes, Cooking"><div class="help">Comma separated, no #. <code>{name}</code> is allowed.</div>
      <details class="more"><summary>Advanced: how the AI sees this type</summary>
        <label>How should the AI describe a category of this type?</label><input class="tf_about" maxlength="120" value="${esc(t.ai_about || "")}" placeholder="e.g. the cooking topic {name}"><div class="help">How the AI names a category of this type. <code>{name}</code> is the category. Empty: "{name} ({type} content)".</div>
        <label>How should its pictures look?</label><input class="tf_art" maxlength="160" value="${esc(t.ai_art || "")}" placeholder="e.g. about {name}, bright food photography"><div class="help">For thumbnails and story pictures. Empty: cinematic photo style.</div></details>
      <h3 style="margin:16px 0 6px;font-size:14.5px">Preview</h3><div class="row" style="gap:10px;margin-bottom:6px"><label style="margin:0">Try it with a category called</label><input class="tf_sample" maxlength="40" value="${sample}" style="max-width:200px"></div>
      <div class="tf_prev"></div>
      <div class="row" style="margin-top:14px;gap:10px"><button class="pri tf_save">${t.id ? "Save the type" : "Add the type"}</button><button class="tf_cancel">Cancel</button></div>`;
    const q = s => box.querySelector(s);
    const read = () => ({name: q(".tf_name").value, description: q(".tf_desc").value, twitch: q(".tf_tw").checked, searches: q(".tf_search").value, hashtags: q(".tf_tags").value, ai_about: q(".tf_about").value, ai_art: q(".tf_art").value});
    const prev = () => { q(".tf_prev").innerHTML = prevHtml(read(), q(".tf_sample").value.trim() || sample); };
    box.querySelectorAll("input,textarea").forEach(i => i.addEventListener("input", prev)); prev();
    q(".tf_cancel").onclick = () => { box.hidden = true; if (location.hash.endsWith("/new")) history.replaceState(null, "", "#/games/types"); };
    q(".tf_ai").onclick = guard(async () => {
      const b = q(".tf_ai"), msg = q(".tf_msg"), nm = q(".tf_name").value.trim();
      if (nm.length < 2) throw new Error("Type a name for the type first.");
      const label0 = b.textContent; b.disabled = true; b.textContent = "Writing…"; msg.textContent = "";
      try {
        const r = await api("/api/category-types/ai", {method: "POST", body: {name: nm, description: q(".tf_desc").value}});
        const set = (s, v) => { const el = q(s); el.value = v; el.classList.add("aifilled"); };
        set(".tf_desc", r.description); set(".tf_about", r.ai_about); set(".tf_art", r.ai_art); set(".tf_search", r.searches); set(".tf_tags", r.hashtags); q(".tf_tw").checked = !!r.twitch;
        if (r.ai_about || r.ai_art) q(".more").open = true;
        prev(); msg.textContent = "Filled in. Check it, then save."; if (typeof refreshTokens === "function") refreshTokens();
      } finally { b.disabled = false; b.textContent = label0; }
    });
    q(".tf_save").onclick = guard(async () => {
      const body = read();
      if (t.id) await api(`/api/category-types/${t.id}`, {method: "PATCH", body}); else await api("/api/category-types", {method: "POST", body});
      toast(t.id ? "Type saved" : "Type added"); box.hidden = true; if (location.hash.endsWith("/new")) history.replaceState(null, "", "#/games/types"); await loadTypes(); draw();
    });
    box.scrollIntoView({behavior: "smooth", block: "start"}); q(".tf_name").focus();
  };
  const draw = () => {
    $("#tlist").innerHTML = CATTYPES.map(t => `<div class="pk typecard" data-id="${esc(t.id)}"><b>${esc(t.name)}</b><span>${esc(t.description || (t.builtin ? "" : "No description"))}</span>
      <div class="chips" style="margin:8px 0"><span class="chip">${t.builtin ? "Built in" : "Yours"}</span><span class="chip">${t.twitch ? "Twitch + YouTube" : "YouTube only"}</span><span class="chip">${t.uses || 0} categor${(t.uses || 0) === 1 ? "y" : "ies"}</span>${(t.searches || "").split("\n").filter(Boolean).length ? `<span class="chip">${t.searches.split("\n").filter(Boolean).length} starting searches</span>` : ""}</div>
      <div class="row" style="gap:8px"><a class="btn" href="#/games/add/${esc(t.id)}">Add a category</a>${t.builtin ? "" : `<button type="button" data-e="${esc(t.id)}">Edit</button><button type="button" class="dng" data-d="${esc(t.id)}" ${t.uses ? `disabled title="Change the type of its categories first"` : ""}>Delete</button>`}</div></div>`).join("");
    $("#tlist").querySelectorAll("[data-e]").forEach(b => b.onclick = () => form(typeOf(b.dataset.e)));
    $("#tlist").querySelectorAll("[data-d]").forEach(b => b.onclick = guard(async () => {
      if (!confirm("Delete this type?")) return;
      await api(`/api/category-types/${b.dataset.d}`, {method: "DELETE"}); toast("Type deleted"); await loadTypes(); draw();
    }));
  };
  $("#tnew").onclick = () => form({});
  draw(); if (openNew) form({});
}
