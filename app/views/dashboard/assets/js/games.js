/* Categories (a video game or any other topic). The file and the routes keep their old name "games". */
"use strict";
/* ------------------------------------------------------------ games */
const gameFields = g => `
  <div class="grid g2" style="gap:0 16px">
    <div><label>Category name</label><input data-f="name" maxlength="60" value="${esc(g.name || "")}" placeholder="e.g. Fortnite, Cooking, Space facts"><div class="aifillrow"><button type="button" class="aifill">✦ ${g.id ? "Refresh with AI" : "Fill with AI"}</button><span class="muted aimsg"></span></div></div>
    <div><label>Type</label><select data-f="kind" class="nopk"><option value="game" ${(g.kind || "game") === "game" ? "selected" : ""}>Video game</option><option value="topic" ${g.kind === "topic" ? "selected" : ""}>Any other topic</option></select><div class="help">A game gets pictures in the look of that game. A topic gets pictures about the topic.</div></div>
    <div><label>Thumbnail label</label><input data-f="thumb_label" maxlength="20" value="${esc(g.thumb_label || "")}" placeholder="short text on thumbnails"></div>
    <div><label>Twitch categories (optional, one per line)</label><textarea data-f="twitch_category" rows="3" style="min-height:74px" placeholder="as shown on twitch.tv/directory. Leave empty if it is not on Twitch">${esc(g.twitch_category || "")}</textarea></div>
    <div><label>YouTube searches (one per line, each one is searched)</label><textarea data-f="youtube_query" rows="3" style="min-height:74px" placeholder="e.g. Fortnite funny moments&#10;Fortnite best clips&#10;Fortnite fails">${esc(g.youtube_query || "")}</textarea></div>
  </div>
  <label>Hashtags (comma separated, no #)</label><input data-f="hashtags" value="${esc((g.hashtags || []).join(", "))}" placeholder="Fortnite, FortniteClips"><div class="aisum" hidden></div>`;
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
      set("thumb_label", d.thumb_label); set("twitch_category", d.twitch_categories.join("\n")); set("youtube_query", d.youtube_searches.join("\n")); set("hashtags", d.hashtags.join(", ")); if (d.kind) set("kind", d.kind);
      sum.hidden = false;
      sum.innerHTML = `<b>✦ ${esc(d.ai)} suggested these.</b> ${d.trending ? esc(d.trending) : ""}<div class="muted" style="margin-top:6px">${d.notes.map(esc).join(" ")}${d.game && d.game.toLowerCase() !== name.toLowerCase() ? ` Official name: ${esc(d.game)}.` : ""} Read them, change anything, then ${root.querySelector("[data-a=save]") ? "press Save" : "press Add category"}.</div>`;
      toast("Filled in. Check it, then save.");
    } finally { btn.disabled = false; btn.textContent = label0; msg.textContent = ""; }
  });
}
const readFields = root => { const o = {}; root.querySelectorAll("[data-f]").forEach(i => o[i.dataset.f] = i.value); return o; };

async function games() {
  $("#main").innerHTML = `<h1>Categories</h1><p style="margin:0 0 12px"><a href="#/create">← Back to Create</a></p>
    <div class="toolbar"><button class="pri" id="newbtn">${svg("create")}<span>Add a category</span></button></div>
    <div class="card" id="newcard" hidden style="margin-bottom:18px"><h2>Add a category</h2><div id="newg">${gameFields({})}</div>
      <div class="row" style="margin-top:16px"><button class="pri" id="addg">Add category</button><button id="cancelnew">Cancel</button>
      <span class="muted">Leave the other fields blank to fill them in automatically from the name, or press Fill with AI.</span></div></div>
    <div class="gcards" id="glist"></div>`;
  wireAi($("#newg"));
  $("#newbtn").onclick = () => { $("#newcard").hidden = false; $("#newg [data-f=name]").focus(); };
  $("#cancelnew").onclick = () => { $("#newcard").hidden = true; };
  const load = guard(async () => {
    const list = await api("/api/games");
    $("#glist").innerHTML = list.length ? list.map(g => `<article class="gcard ${g.enabled ? "" : "off"}" data-id="${esc(g.id)}">
        <header><div class="gicon">${esc((g.name || "?")[0].toUpperCase())}</div><div class="gt"><b>${esc(g.name)}</b><div class="muted">${g.kind === "topic" ? "Topic · " : ""}${g.videos} videos · ${g.clips} clips</div></div>
          <label class="switch" title="${g.enabled ? "Enabled" : "Disabled"}"><input type="checkbox" data-f-en ${g.enabled ? "checked" : ""}><span></span></label></header>
        <dl class="gmeta"><div><dt>Twitch categories</dt><dd>${esc((g.twitch_category || "-").split("\n").join(" · "))}</dd></div><div><dt>YouTube searches</dt><dd>${esc((g.youtube_query || "-").split("\n").join(" · "))}</dd></div></dl>
        <div class="chips">${(g.hashtags || []).map(t => `<span class="chip">#${esc(t)}</span>`).join("") || '<span class="muted">No hashtags</span>'}</div>
        <details class="more"><summary>Edit settings</summary>${gameFields(g)}
          <div class="row"><button class="pri" data-a="save">Save</button><button data-a="test">Test sources</button><button class="dng" data-a="del">Delete</button></div></details>
        <div class="muted" data-out></div></article>`).join("")
      : emptyState("games", "No categories yet", "Add your first category (a game or any topic) to start making videos.");
    $("#glist").querySelectorAll(".gcard[data-id]").forEach(card => {
      const id = card.dataset.id, out = card.querySelector("[data-out]");
      wireAi(card);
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

