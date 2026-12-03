/* The sidebar, page subtitles, the page router (nav) and the live job pill. */
"use strict";
/* ------------------------------------------------------------ shell: sidebar, subtitles, status */
const ICON = {
  overview: '<rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/>',
  create: '<circle cx="12" cy="12" r="9"/><path d="M12 8v8M8 12h8"/>',
  videos: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M10 9.5v5l4.5-2.5z"/>',
  clips: '<path d="M4 7h16M4 12h16M4 17h10"/>',
  editor: '<circle cx="6" cy="6.5" r="2.5"/><circle cx="6" cy="17.5" r="2.5"/><path d="M8 8l12 9M8 16l12-9"/>',
  games: '<rect x="2.5" y="7" width="19" height="11" rx="4"/><path d="M7 12h4M9 10v4M15.5 11.5h.01M18 13h.01"/>',
  schedule: '<rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M8 3v4M16 3v4M3.5 10h17"/>',
  twitch: '<path d="M4 4h16v10l-4 4h-4l-3 3v-3H4z"/><path d="M12 8v4M16 8v4"/>',
  settings: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  key: '<circle cx="8" cy="15" r="4"/><path d="M11 12l9-9M16 7l3 3"/>',
  globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3.2 3 14.8 0 18M12 3c-3 3.2-3 14.8 0 18"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2.5"/><path d="M3.5 7l8.5 6 8.5-6"/>',
  music: '<path d="M9 18V6l11-2v12"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="17.5" cy="16" r="2.5"/>',
  moon: '<path d="M20 14.5A8 8 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5z"/>',
  stories: '<rect x="3" y="4" width="18" height="14" rx="2"/><path d="M7 9h6M7 13h10"/><path d="M8 21h8"/>',
  permissions: '<path d="M12 3l8 3v5c0 4.5-3.2 8.2-8 10-4.8-1.8-8-5.5-8-10V6z"/><path d="M8.5 12l2.5 2.5L15.5 9.5"/>',
  projects: '<rect x="3" y="4" width="18" height="11" rx="2"/><path d="M3 19h5M11 19h4M18 19h3"/><path d="M10 7.5v4l3.5-2z"/>',
  social: '<circle cx="6" cy="12" r="2.6"/><circle cx="18" cy="6" r="2.6"/><circle cx="18" cy="18" r="2.6"/><path d="M8.3 10.8l7.4-3.6M8.3 13.2l7.4 3.6"/>',
  more: '<circle cx="5.5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="18.5" cy="12" r="1.6"/>',
};
const svg = (n) => `<svg viewBox="0 0 24 24" aria-hidden="true">${ICON[n]}</svg>`;
let ME = null;
/* The banner for members who have never bought tokens: they are on the free version. */
function paintFreeBar() {
  const el = document.getElementById("freebar"); if (!el) return;
  let hidden = false; try { hidden = sessionStorage.getItem("freebar") === "1"; } catch (e) {}
  const on = !!(ME && ME.role !== "owner" && typeof TOK !== "undefined" && TOK && TOK.free && !hidden && !location.hash.startsWith("#/buy"));
  el.hidden = !on;
  if (!on) return;
  el.innerHTML = `<div class="fbtxt"><b>You are on the free version.</b> Upgrade to get more tokens and make more videos.</div><a class="btn pri" href="#/buy">Upgrade</a><button type="button" class="fbx" id="fb_x" aria-label="Hide for now" title="Hide for now">×</button>`;
  document.getElementById("fb_x").onclick = () => { try { sessionStorage.setItem("freebar", "1"); } catch (e) {} paintFreeBar(); };
}
addEventListener("hashchange", () => paintFreeBar());
Object.assign(ICON, {aiusage: '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 2v3M15 2v3M9 19v3M15 19v3M2 9h3M2 15h3M19 9h3M19 15h3"/><path d="M10 10h4v4h-4z"/>', usage: '<circle cx="12" cy="12" r="8"/><path d="M12 7.5v9"/><path d="M14.5 9.5h-3.2a1.6 1.6 0 0 0 0 3.2h1.4a1.6 1.6 0 0 1 0 3.2H9.5"/>', reports: '<path d="M4 20V4"/><path d="M4 20h16"/><rect x="7" y="11" width="3" height="6"/><rect x="12" y="7" width="3" height="10"/><rect x="17" y="13" width="3" height="4"/>', users: '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c.6-3.6 3.2-5.5 6.5-5.5s5.9 1.9 6.5 5.5"/><circle cx="17" cy="9" r="2.5"/><path d="M17.5 14.5c2.2.3 3.6 1.8 4 4.5"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c.8-4.2 4-6.5 8-6.5s7.2 2.3 8 6.5"/>', logout: '<path d="M9 4H5v16h4M16 8l4 4-4 4M20 12H9"/>'});
Object.assign(ICON, {kie: '<rect x="3.5" y="5" width="17" height="14" rx="3"/><path d="M10 9.2v5.6l5-2.8z"/>', faceless: '<circle cx="12" cy="9" r="4.5"/><path d="M5 21c1-4 3.5-6 7-6s6 2 7 6"/><path d="M4 4l16 16"/>', studio: ICON.overview, members: ICON.users, money: ICON.usage, ai: ICON.aiusage, emails: ICON.mail, setup: ICON.settings});
function buildShell() {
  const owner = ME.role === "owner";
  const NAV = [["", [["overview", "Home"], ["create", "Create"], ["videos", "My videos"], ["games", "Categories"], ["schedule", "Schedule"], ["editor", "Editor"], ["research", "Find ideas"], ["social", "Other platforms"]]]]
    .concat(owner ? [["Studio (owner)", [["studio", "Overview"], ["members", "Members"], ["money", "Money"], ["ai", "AI"], ["emails", "Emails"], ["setup", "Setup"]]]] : []);
  const navLink = ([r, t]) => `<a href="#/${r}" data-r="${r}">${svg(r)}<span>${t}</span></a>`;
  const navHtml = NAV.map(([g, items, fold]) => fold
    ? `<details class="navmore" id="navmore"><summary>${svg("more")}<span>${g}</span></summary>${items.map(navLink).join("")}</details>`
    : (g ? `<div class="navgroup">${g}</div>` : "") + items.map(navLink).join("")).join("");
  const initials = (ME.name || ME.email).split(/\s+/).map(w => w[0]).join("").slice(0, 2).toUpperCase();
  $("#nav").innerHTML = `<div class="brand"><div class="logo">${svg("videos")}</div><div>CLIP <span>STUDIO</span></div><button class="bell" id="bell" title="Notifications" aria-label="Notifications">${svg("bell")}<i id="bellc" hidden>0</i></button><button class="menubtn" id="menubtn" aria-label="Menu" aria-expanded="false"><svg viewBox="0 0 24 24"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button></div>` +
    `<div class="navlinks">` + navHtml + `</div>` +
    `<div class="sp"></div><div class="sidefoot"><div class="pill" id="jobpill"><span class="d"></span><span id="jobtxt">Idle</span></div>
     <button id="themebtn" title="Switch light / dark">${svg("moon")}<span>Light / dark</span></button>
     ${owner ? "" : `<button id="tourbtn" title="A short walk through the studio">${svg("overview")}<span>Take the tour</span></button>`}
     <div class="usermenu" id="usermenu" hidden><a href="#/profile">${svg("user")}<span>My profile</span></a><a href="#/settings">${svg("settings")}<span>Settings</span></a><a href="#/usage">${svg("usage")}<span>Tokens and usage</span></a><button id="logoutbtn" type="button">${svg("logout")}<span>Log out</span></button></div>
     <div class="userchip" id="userchip" role="button" tabindex="0" aria-haspopup="true" title="Your account">${avatarMini(initials).replace(/^<a /, "<span ").replace(/<\/a>$/, "</span>").replace(' href="#/profile"', "")}<div class="who"><b>${esc(ME.name)}</b><span id="whoSub">${owner ? "Owner" : "Member"}</span></div><span class="chev">${svg("more")}</span></div></div>`;
  $("#bell").onclick = toggleNotifPanel; setBadge(NOTIF.unread);
  const navEl = $("#nav"), mb = $("#menubtn");
  const closeMenu = () => { navEl.classList.remove("open"); mb.setAttribute("aria-expanded", "false"); };
  mb.onclick = () => { const o = navEl.classList.toggle("open"); mb.setAttribute("aria-expanded", o ? "true" : "false"); };
  navEl.addEventListener("click", e => { if (e.target.closest("a")) closeMenu(); });
  if ($("#tourbtn")) $("#tourbtn").onclick = () => { closeMenu(); startTour(true); };
  window.addEventListener("hashchange", closeMenu);
  $("#jobpill").style.cursor = "pointer"; $("#jobpill").title = "Click to see what is running"; $("#jobpill").onclick = () => openProgress();
  $("#themebtn").onclick = () => {
    const dark = (document.documentElement.dataset.theme || "dark") === "dark";
    document.documentElement.dataset.theme = dark ? "light" : "dark";
    try { localStorage.setItem("theme", document.documentElement.dataset.theme); } catch (e) {}
  };
  const um = $("#usermenu"), chip = $("#userchip");
  chip.onclick = () => { um.hidden = !um.hidden; chip.setAttribute("aria-expanded", um.hidden ? "false" : "true"); };
  chip.onkeydown = e => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); chip.click(); } };
  um.addEventListener("click", e => { if (e.target.closest("a")) um.hidden = true; });
  addEventListener("hashchange", () => { um.hidden = true; });
  $("#logoutbtn").onclick = async () => { try { await api("/api/auth/logout", {method: "POST"}); } catch (e) {} location.hash = ""; location.reload(); };
  try { const t = localStorage.getItem("theme"); if (t) document.documentElement.dataset.theme = t; } catch (e) {}
}
const SUBS = {
  research: "Claude searches the web for creators that allow clipping, clipping programmes and campaigns, what they want, and whether you can earn on your own channel. Every answer comes with proof.",
  notifications: "What happened with your videos, uploads and tokens.",
  editor: "Cut a stream replay, a YouTube video or your own file, choose the screen shape, add captions and text, and save it to your Videos.",
  overview: "",
  games: "Add every category you want to cover (a game or any other topic), each with its own clip sources and branding. Runs pick one category, or take turns through all enabled categories (Auto).",
  create: "Pick what to make, where the clips come from, and press Start. You can watch it being made.",
  videos: "Every video made for you. Open one to watch it, change it, approve it or throw it away.",
  stories: "Make short story videos: the studio finds what is trending, writes (or uses your) story, draws the scenes, adds a narrator and builds a project you can edit.",
  projects: "Put several clips on a timeline, trim and reorder them, add text, and make one finished video. Your work saves by itself.",
  social: "Post your videos on TikTok, Instagram, Facebook and Twitch. Your Shorts are already vertical, so they fit the first three; any video can go on Twitch. Each platform gets its own caption. Download the video, open the platform, paste and post. Nothing needs to be connected.",
  schedule: "Let the studio make videos for you at times you choose, with no clicking.",
  settings: "Your own choices: your voice, how your thumbnails look, what to clip and where from.",
  games: "",
  studio: "Is everything working? What needs you, and how the studio is doing.",
  members: "Approve people, give them tokens, set their limits and what they may do themselves.",
  money: "What members pay, what the services cost you, and what is left over.",
  ai: "The AI keys, which AI does which job, and what each AI really did.",
  setup: "Connecting the studio to the outside: clip sources, YouTube sign-in, email and music.",
  users: "",
  aiusage: "What the AI services really did: tokens in and out, pictures, characters and seconds, in each service's own numbers.",
  reports: "What the studio used, what it cost you in real dollars, what members were billed, and what is left over.",
  usage: "Tokens are what you pay with. Here is what you have left and what each video used.",
};
async function pollJobPill() {
  try {
    const jobs = await api("/api/jobs"); const r = jobs.find(j => j.status === "running");
    $("#jobpill").classList.toggle("live", !!r);
    $("#jobtxt").textContent = r ? `Working: ${r.mode.replace("auto-", "")}` : "Idle";
  } catch (e) {}
}

/* reload by itself when the dashboard was updated, so an old tab never keeps running old code */
let uiVersion = null;
async function checkUiVersion() {
  try {
    const v = (await api("/api/ui-version")).v;
    if (uiVersion === null) uiVersion = v;
    else if (v !== uiVersion && !$("#drawer").classList.contains("open")) location.reload();
  } catch (e) {}
}



/* Two tab strips that join pages: Create (clips or a story) and Editor (quick cut or projects). */
function createTabs(active) {
  return `<div class="aitabs" role="tablist"><a class="${active === "clips" ? "on" : ""}" href="#/create">From clips</a><a class="${active === "story" ? "on" : ""}" href="#/stories">A story</a></div>`;
}
function editorTabs(active) {
  return `<div class="aitabs" role="tablist"><a class="${active === "quick" ? "on" : ""}" href="#/editor">Quick cut</a><a class="${active === "projects" ? "on" : ""}" href="#/projects">Projects</a></div>`;
}

function nav() {
  stopTimer();
  const r = (location.hash.replace("#/", "") || "overview").split("/")[0];
  const at = {reports: "money", aiusage: "ai", users: "members", refunds: "members", access: "members", payments: "money", buy: "usage", stories: "create", projects: "editor", twitch: "social"}[r] || r;
  document.querySelectorAll("nav a").forEach(a => a.classList.toggle("on", a.dataset.r === at));
  const chip = document.getElementById("userchip"); if (chip) chip.classList.toggle("on", ["settings", "profile", "usage", "buy"].includes(r));
  const fold = document.getElementById("navmore"); if (fold && fold.querySelector(`a[data-r="${r}"]`)) fold.open = true;
  const run = (routes[r] || overview)();
  if (r === "progress") setTimeout(() => openProgress(), 400);
  const h1 = $("#main h1"); if (h1 && !$("#main .lede") && SUBS[r] && !["studio", "members", "money", "ai", "setup", "emails", "payments", "access", "buy", "reports", "aiusage", "users", "refunds"].includes(r)) h1.insertAdjacentHTML("afterend", `<p class="lede">${SUBS[r]}</p>`);
  run.catch(e => { $("#main").innerHTML = `<div class="card">Error: ${esc(e.message)}</div>`; });
}
addEventListener("hashchange", nav);
