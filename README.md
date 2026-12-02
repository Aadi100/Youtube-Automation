# Clip Studio

Twitch clips -> AI commentary + royalty-free music -> 9:16 Short or 8-10 min compilation -> thumbnail + metadata -> uploaded to the connected YouTube channel as **Unlisted** until you approve it.

## Dashboard
`python worker.py` then open **http://localhost:8765** (needs MongoDB running; data lives in database `clipstudio`).
Menu: **Home** | **Create** (tabs: From clips, A story) | **My videos** | **Schedule** | **Editor** (tabs: Quick cut, Projects) | **Find ideas** | **Other platforms**.
Your name at the bottom opens the account menu: My profile, Settings, Tokens and usage, Log out. The owner also has a **Studio** group: Overview, Members, Money, AI, Emails, Setup.
Settings has three tabs (Videos, Look and voice, Account). "How to search" on Create and in Settings lets you switch **Trending** and **Creative Commons** on, separately or together (none on = Normal search).
Every account connects its own YouTube channel (Settings -> YouTube); the studio uploads to it and the records show "uploaded".

## Games (works for any game)
Add games on the **Games** tab (name, Twitch category, YouTube search terms, hashtags, thumbnail label). Jobs pick one game,
or **Auto** rotates through every enabled game (the one used longest ago goes next). Use **Test sources** to check a game's
Twitch category and YouTube search. Titles, commentary, hashtags and thumbnails use the game's name.

## Live streams + long videos (source "Everything" / "Live streams only")
`live_scanner.py` finds streams that are live now for the game (Twitch needs the Twitch keys; YouTube needs none, node is used as
yt-dlp's JS runtime), records several at once for LIVE_WATCH_MINUTES (default 8, Settings), listens to Twitch chat (anonymous,
read-only) and measures audio loudness, and cuts ~38 s around the strongest moments (chat speed-up + laughs/hype + shouting).
The clip is credited to the streamer + channel and goes through the normal pipeline. With source "all" a Short alternates between a
live moment and a normal clip. Long YouTube videos / past streams (up to 4 h) are used when YouTube has "most replayed" data.
Scheduled runs that find nothing new in 24 h widen the search to 3 and then 7 days.
`python -m app.engine.live_scanner --game roblox --minutes 1 --streams 2 --min-score 0.3` tests it without the pipeline.

## Protection, growth and story videos

- **Protection and growth** (every member, Settings -> Protection and growth): *Reused-content risk* (engine/risk.py): every video gets a 0-100 score from plain rules (untouched original sound, no commentary or own work on top, one clip only, a very popular source, written permission lowers it) with the reasons and what to do; a high-risk video is held for the member's review instead of being uploaded by itself (switchable). *Creator permissions* (services/permission_service.py): who allowed clipping, the date and the proof, per member; Trending mode prefers these creators. *Commentary styles* (7) and an optional *context card* (who and what you see, first 4 s of a Short). *YouTube results* (services/analytics_service.py): with a separate read-only Analytics permission each video's views, average % watched and 'stayed to watch' (engagedViews / views; the API has no swipe-away number) are read every 6 h and shown next to the video. *Spike alerts* (services/spike_service.py): the worker looks at Twitch every 10 minutes (once per game, shared by members), tells a member when a clip suddenly takes off and, if they chose, makes the Short through the normal job queue (their tokens, a daily limit, Trending mode ranks that clip first).
- **Story videos** (menu: Story videos): the studio ranks story genres by how fast the best Shorts of the last 7 days grow (engine/story_trends.py, one YouTube look shared by everybody and kept 12 h), writes original story ideas from what works, writes the script (or cuts the member's own story into scenes; engine/story_script.py), draws one picture per scene with FLUX in one art style with fixed character looks, makes each scene MOVE (engine/story_media.py: Google Veo through the Gemini key when the owner allows it, otherwise camera movement over the picture, and a scene Veo refuses falls back to camera movement), adds an Kokoro narrator and burned-in captions, and builds a PROJECT in Edit projects (scenes in order, music, YouTube Short preset). Queue in the worker (services/story_service.py): one story per member, tokens reserved at the start and what is not used returned, a failed or cancelled story is free, daily limits and the AI-video switch are the owner's (Settings -> Protection and growth, owner block; prices in Pricing -> Story video). The finished video is marked AI-made; a realistic art style also ticks YouTube's `containsSyntheticMedia` on upload.
- **Story parts and a more real edit**: a story can be written as 2 to 5 parts (story_script.write_series: one story, same characters, each part ends on a hook and says the next part is coming); all parts are checked, paid (reserved) and queued together or not at all, and a series counts as one story for the daily limit. Scenes are shorter (2 to 4 seconds), every scene has a mood (for the emotional voice later), there are more camera moves (handheld, push in left/right), film grain, and the project joins scenes with dissolves, fades and quick slides under the Cinematic look.
- **Emotional narrator and key scenes**: with AZURE_SPEECH_KEY and AZURE_SPEECH_REGION saved (AI, AI keys) the narrator of story videos acts each scene's mood through Azure Speech styles (engine/azure_tts.py; scared = terrified, sad, excited, whispering ...); if Azure is missing or fails the free Kokoro voice is used and the scene notes why (STORY_VOICE_ENGINE=kokoro forces the free voice). AI video (Veo) is used only on the key scenes (story_script.key_scenes): the AI marks 2 or 3, the member can tick or untick 'AI video here' per scene, capped by the owner's 'most AI video scenes in one story'. Wan 2.2 on fal.ai was not added: fal announced its removal on 4 January 2027.
- **One place for each setting.** Prices: Money -> Prices only. Password, devices, notification e-mail address and the YouTube channel: My profile only (Settings links to it). The owner's two usage views are tabs of one page: Tokens and usage -> My usage / Whole studio. Settings sections: Studio defaults (everyone), My preferences, Creators & languages (own choice and the studio default), Clip sources. Create shows the last 5 runs; Schedule shows all.
- **First-visit tour (members only).** A new member sees a spotlight tour once (12 steps: menu, how tokens work with their real balance and the held/returned/failed-is-free rules, connect YouTube, voice and look, what to clip, Make a video, Story videos, My videos, usage, the bell). It moves them to each page, works on phones, can be stopped with Esc or the ✕, and is remembered per account (`tour` = done/skipped in the account's preferences). "Take the tour" in the menu opens it again. The owner does not get it. The steps are in `assets/js/tour.js`.
- **The owner's Studio area.** Five pages in the menu under "Studio (owner)", each with one job: **Overview** (is everything working? a to-do list of what needs you: no worker, disk, failed videos, members waiting, missing keys, failing AI calls, plus members, queue, money and AI at a glance), **Members** (approve, tokens, upload limits, sign-up rule, what members may do themselves, story video limits), **Money** (tabs: Prices, Profit and costs, Story videos), **AI** (tabs: Keys and models, Usage by platform) and **Setup** (clip and sign-in keys, YouTube access, studio defaults, email alerts and templates, music). **Settings** is now only for your own choices (voice, thumbnails, what to clip and where from, protection), the same for the owner and for members. Old addresses (#/users, #/reports, #/aiusage, #/settings/...) still open the right page.
- **AI usage (owner), platform by platform.** The AI -> Usage by platform page has one tab per platform: DeepSeek, Gemini (Google: text, picture review, Gemini pictures and Veo AI video), Claude (Anthropic: text and web search), Cloudflare (FLUX pictures), Azure Speech, Microsoft read-aloud, the free picture service and Your server (Kokoro voice, Whisper captions, the local safety check). "All platforms" shows one card per platform. A platform's own page shows its numbers in its own units (tokens in and out for text AI, pictures, characters, seconds, searches), a table by model (the model that answered, when the studio knows it), a day-by-day chart, what it was used for, usage per member, its failures and refusals with the error text, and its latest calls; every page has a period picker, a member filter and a CSV download (with Platform and Model columns). A call where the platform did not report its tokens is marked "counted by size". Every call is written to `ai_calls` at the moment it is made (web requests, story videos and the video pipeline) and kept for 400 days; calls made before this was added are not in it. The numbers are what each platform reported to the studio, not the invoice, and the page cannot read provider balances or free quotas.
- **More story video money.** Every scene shows its own price while you edit, a story told in parts gets one receipt for the whole story, and the page warns before Start when your balance (or the owner's daily token limit) is too low. Extra prices (Settings -> Pricing & costs): background music (each part, only when the studio has music tracks) and writing each extra part of a story. An AI video scene can be made again (same price as the first time, same daily AI video limit; a failed try costs nothing). Tokens and usage -> Story videos (studio) is the owner's report: tokens charged against the real cost per day, genre and member; the real cost uses two new rates you type in under "Your real costs": one AI video scene, and the narrator with feelings per 1,000 characters. Sound effects are not sold: nothing adds them.
- **Home checklist and tour.** The tour's steps tick by themselves (YouTube connected, voice chosen, first video, first story, My videos) and the last step lists what is left. The Home checklist is hidden until the tour is finished or skipped, then ticks by itself with a link to take the tour again.
- **Story video money.** Every finished (or failed) story shows a receipt: what each part cost (pictures, narrator voice, camera or AI-video scenes, captions, the finished video), the parts discount, tokens held, used and given back. Owner prices (Settings → Pricing): narrator with feelings (Azure) per 1,000 characters, captions, finished video, one picture made again. Owner rules (Settings → Story videos): parts discount %, most tokens a member may spend a day, times a picture may be made again per story. Making one picture again (the ↻ on a scene) works only for camera-movement scenes of a finished story, costs the redo price, and a failed try costs nothing. Music and sound effects are not sold yet because none are added to story videos.
- **Creative Commons mode** (engine/creative_commons.py; Settings -> Creative Commons mode, the Create page and scheduled videos): like Trending mode, a switch that changes how YouTube is searched. On, the studio asks YouTube only for videos licensed Creative Commons (CC BY): the Data API gets `videoLicense=creativeCommon`, the key-free search gets YouTube's own "Features > Creative Commons" filter. It uses YouTube only (no Twitch clips, live streams or saved moments), checks the licence again on each video it is about to use (yt-dlp `license`, never trusted from the search), skips and records the ones that fail, and writes `License: Creative Commons Attribution (CC BY)` with the original link next to the creator credit in the description. The reused-content risk score counts the licence (a little less risk, with a note that the video can still contain someone else's music or footage). No extra cost and no owner switch: each account chooses its own default, a single video can override it, and scheduled videos follow the default.
- **Narrator voice** (engine/kokoro_tts.py): Kokoro-82M runs on the server (Apache 2.0, free, commercial use allowed). Its files (about 120 MB) download once into models/kokoro/ on first use. It replaced edge-tts, an unofficial Microsoft connection that is refused (NoAudioReceived) and not allowed commercially; Shorts commentary uses Kokoro first and falls back to edge-tts only while ALLOW_EDGE_TTS=1 (set 0 to turn the fallback off). Saved Microsoft voice names map to a Kokoro voice.
- **Edit projects (timeline editor)**: a member puts several clips on a timeline, trims, splits, reorders, adds text and captions, and makes one video. Every project and render belongs to one member; saving is version-checked (two tabs never overwrite each other); renders go through a shared database queue that the *worker* service runs (EDITOR_RENDERERS at a time, default 1; EDITOR_THREADS ffmpeg threads each, default 2; one waiting/running render per member; 40 waiting at most); a member's editor uploads are limited by EDITOR_QUOTA_GB (default 6). Audio: every clip has its own volume (0-200%) and fades, and a project has one music track (a studio library track or the member's own upload, 60 MB max) with volume, fades, start point, loop and 'lower the music under speech' (ducking); the music is mixed in after the clips are joined, so the picture is never re-encoded. Motion: every clip can be sped up or slowed down (0.25x-4x, picture and sound together), given a slow zoom in / out or a punch-in around a chosen point, and come in with a transition (fade, dissolve, slide, wipe, circle open). Transitions overlap neighbouring clips a little and need one extra re-encode of the joined video, so they cost more server time than plain cuts; a project without transitions is still joined without re-encoding. Look: every clip has a colour look (warm, cool, vivid, black and white, vintage, cinematic, bright) with its own brightness / contrast / colour strength, up to 8 stickers or logos from the member's own pictures (cleaned and re-saved as PNG, 8 MB and 4096 px at most, counted in the editor storage limit, never visible to other members), and styled text (templates: Classic, Bold pop, Boxed, Neon, Big title, Lower third; plus bold, italic, capitals, outline, box behind, fade or pop animation). All of it is drawn in the same pass that renders the clip, so it costs no extra encode. Export: the member chooses where the video is going (YouTube Short, TikTok, Instagram Reel, Facebook Reel, YouTube video, Instagram feed): the preset sets the picture shape and the longest length (checked when the render is asked for, so a video that is too long or the wrong shape is never queued), and a quality (Draft = half size and fast, Standard, High). When it is ready the page offers My videos and, for a Short, the 'Other platforms' page for TikTok / Instagram / Facebook posting.

## AI saver (off until you switch it on) and thumbnail levels

Switch it on in Settings -> AI saver (every member and the owner choose for their own videos; it is off by default). When it is on, every AI call follows the same rules (`app/engine/ai_saver.py`): small answer limits per task, a token budget for each video (`AI_JOB_BUDGET`, default 60,000),
pictures read at low resolution (`AI_MEDIA_RESOLUTION`, default low: the safety review costs about a quarter of the tokens for the same answer),
and a cache (`ai_cache`, 30 days) so the same clip or video is never analysed twice. Money -> Profit and costs -> "AI tokens saved" shows the effect.
The safety check is never skipped, only made cheaper.

Thumbnails have two levels (Create -> Do it yourself, or Settings -> My preferences): **Better** (a free AI picture behind the real frame; the headline is added by the studio) and
**Best** (Gemini looks at the best frames and plans the thumbnail, then **FLUX.1 [schnell]** draws the finished thumbnail with its headline in the picture). Best needs the Gemini key
and a Cloudflare account ID and API token (AI -> AI keys; Cloudflare Workers AI gives about 170 thumbnails a day for free, then about $0.0006 each). If Gemini or FLUX
cannot do it, the thumbnail is made the Better way and billed as Better. Two optional settings (Setup -> Studio defaults): `THUMB_TEXT` (`flux` writes the headline in the picture,
`code` lets the studio write it on top of FLUX's picture) and `THUMB_REVIEW` (`on`: Gemini checks each Best thumbnail once). The owner switches Best on for members under Users.
The best frame and the kind of video are found by code (no tokens), and `python -m app.engine.playbook build` studies popular YouTube thumbnails and stores the measurements in `state/playbook.json`.

## Credits
Every description lists each featured creator with their **channel link** and the **original video link** (also shortened
into the Twitch helper text). Credit is good practice, not a legal shield - see "Copyright" below.

## Email approval (Setup -> Email alerts)
Fill SMTP host/port/user/password + "send to", click **Send test email**. After each YouTube upload you get an email with
**Approve & publish**; clicking it opens a confirmation page and, when confirmed, the studio makes the video Public
(status-only change: title/description untouched).
Scheduled runs that fail are emailed too. The Approve link opens the studio at the address in "Address used in the Approve link" (the site's own address on a server).
You can also publish from the Videos tab.


### Emails page (owner only)

Studio -> Emails lists every email the studio tried to send, newest first: when, to whom, what kind, and whether it was **sent** or **failed** (with the reason, for example a wrong mail password). Filter by failed or sent, kind and time, or search an address or subject. **Read** shows the email as it was sent. **Resend** (or **Send again**) sends the same email to the same address again; **Send all failed again** retries everything that failed in the last 7 days. A resend is never charged to a member. The **Templates** tab on the same page changes how the emails look; the **Mail server** tab opens Setup -> Email alerts. Emails are kept for 90 days. The Overview shows a to-do when emails failed.

## Schedule (dashboard -> Schedule tab)
Set the daily times (and time zone) for Shorts and Compilations on the **Schedule** tab; defaults are Shorts 00:30/06:30/12:30/18:30
and Compilation 02:00 (Asia/Karachi). The studio's own scheduler checks every few minutes whether a slot is due, so changes apply within minutes
(a slot is retried for 30 min if something is already rendering). A Short takes ~6-8 min to render.

## Publishing
- **YouTube: automatic** to the channel each account connected (uploads Unlisted, then Public when you approve).
- **Twitch: manual, made quick.** Twitch has no upload API, so the **Twitch helper** tab gives each finished video a
  Download / Show-in-folder button, a ready title + description to copy, a link to the Twitch dashboard, and a
  "Mark as uploaded" button so the dashboard tracks both platforms.
- Twitch is also a clip *source* (Create tab -> "Find clips on").

## One-time setup
1. `pip install -r requirements.txt` (ffmpeg must be installed)
2. Start the studio once (`python worker.py`) and enter your keys under **Setup -> Clips and sign-in** (Twitch, YouTube, Google) and **AI -> AI keys** (Gemini, DeepSeek, Claude ...) (Twitch keys are free at dev.twitch.tv/console, `GEMINI_API_KEY`, `CONTACT_EMAIL` ...). They are saved to a private `.env` file next to `worker.py`.
   Add the games you cover on the **Games** tab (each with its Twitch category and YouTube search words).
3. Put royalty-free tracks (YouTube Audio Library etc.) in `music/`.
4. Connect your YouTube channel: Settings -> YouTube.
5. Start the worker and leave it running: `python worker.py`

## Audio modes (`--audio-mode`)
| mode | what happens | Content ID risk |
|---|---|---|
| `replace` (default) | original audio muted; AI commentary voiceover + music; captions = commentary | lowest |
| `bed` | original ducked under music | streamer voice / game radio still audible |
| `original` | untouched | high |
`replace` falls back to `bed` if there is no Gemini key, and to `original` if `music/` is empty.

## CLI
```
python -m app.engine.pipeline --mode auto-short                      # download top clip, render, write outputs/last_run.json
python -m app.engine.pipeline --mode auto-compilation --title "Best Gaming Moments"
python -m app.engine.pipeline --mode short --input inputs/clip.mp4 --layout split --cam-crop "0:0:640:360"
python -m app.engine.pipeline --mode compilation --input-dir inputs  # files named "Streamer - Title.mp4"
python -m app.engine.discovery --count 6                             # just download clips
```

## Project structure (MVC, Flask + MongoEngine)
```
worker.py                  entry point: python worker.py [--role web|worker|all]
app/
  __init__.py              create_app(): the Flask application factory
  models/        (M)       MongoEngine documents + data access: accounts.py, content.py (games, clips, videos, jobs, claims),
                           system.py, billing.py, youtube.py, base.py (connection, base class)
  views/         (V)       dashboard/index.html (the page shell) with assets/css/ (base.css ... calm.css: the LAST file is the look of the whole dashboard) and assets/js/ (core.js, shell.js, then one file per page, routes.js last), templates/ (Jinja pages, e.g. the email approval page), serializers.py (JSON)
  controllers/   (C)       Flask blueprints, one per area: auth, admin, video, job, game, clip, schedule, settings, youtube, approve, refund, system
  services/                business logic: queue_service, upload_service, schedule_service, maintenance_service, auth_service,
                           token_service, youtube_service, notify_service, storage_service, backup_service
  engine/                  the video pipeline: pipeline, discovery, live_scanner, moment_ai, llm, audio_shield, video_processor, subtitles,
                           thumbnail_generator, ai_metadata, safety, region, clipcfg ...
  http.py / runtime.py     shared Flask helpers / process-wide settings;  utils/ = .env file, process control, path safety
deploy/                    setup for a VPS (gunicorn + worker services, nginx + certbot, nightly backup); wsgi.py = the gunicorn entry
```

Keep Unlisted until Content ID has finished checking, then switch to Public.

## Money (owner)

One tab for the money side: what one studio token is worth, what each platform charges you per model (a catalogue of Claude, Gemini text and image, DeepSeek and the search
services, read from their price pages on the date shown; every number is editable), what members pay in tokens, and what a typical Short / compilation earns you.
Prices are set in one place only, Money -> Prices, which also holds the real costs behind the Profit and costs tab (`token_service`). "Fill in the prices" turns your costs and a margin into token prices
using how your AI tokens split between input and output. Code: `app/services/price_catalog.py`, `app/services/price_service.py`, endpoints `/api/admin/price/*`.

## Creators & languages (every account)

Settings -> Creators & languages: every account (owner and members) chooses which creators' clips it wants: the country they live in and the language of their streams, or All.
The owner starts with All; a member starts with the studio's list (Setup -> Studio defaults, "New accounts start with"). The choice is stored with the account's "What to clip"
settings and used by the clip search of that account's own runs (`app/engine/audience.py`, read by `discovery.py`, `live_scanner.py` and `region.py` through CLIPSTUDIO_USER_ID).
Members see plain wording only: receipts, usage and thumbnail levels name what was done, never which AI service or model did it.

## Refund requests

A member can ask for tokens back on a video or a story that was not made correctly: **My videos -> open the video -> Ask for a refund** (the story receipt is shown there too). They choose what is wrong, write it in their own words and say how many tokens they want back (at most what was paid).
The request goes to the owner under **Studio -> Members -> Refund requests** (the number waiting is shown, and on the Overview to-do list). The owner can approve all of it, approve part of it, or decline with a reason.
Approved tokens go back to the member with a line in their token history, and the member is told in the bell. Rules (the owner sets them on the refund page): the item must be the member's own and paid, asked within N days (default 14), once per item,
at most N requests waiting at a time (default 3). Failed stories are still refunded automatically. Code: `app/services/refund_service.py`, `app/controllers/refund_controller.py`, model `RefundRequest` in `models/billing.py`, endpoints `/api/refunds*` and `/api/admin/refunds*`.

## Buying tokens (NayaPay QR) and Payments (owner)

Members buy tokens on **Tokens and usage -> Buy tokens** (`#/buy`). A package has tokens, optional **bonus tokens**, and a price in **dollars** (the real price, about $0.03 a token) shown next to the **rupee** price
(dollars x the owner's "Rupees for one dollar", rounded to the nearest Rs 10). The member picks a package, pays that exact amount by scanning the owner's NayaPay QR code, and uploads a screenshot of the receipt.

**Nothing is added automatically.** The receipt is read by Gemini (`app/engine/receipt_reader.py`, model choosable in AI -> AI models, "Payment receipt reading"; the AI only reads and never decides) and checked in code
(`payment_service.run_checks`): it is a clear receipt, the amount is right, it was sent to the owner's account (masked numbers like `0300*****67` are matched), it says successful, it was paid after the order and within N hours,
the transaction number was never used, the picture was never used, and no sign of editing. An exact repeat of an approved payment (same transaction number or same picture) is rejected at once. Everything else goes to the owner under
**Money -> Payments -> Waiting for you**: the receipt next to what the AI read and the green / yellow / red checks, then **Approve** (adds tokens + bonus once, written in the token history) or **Reject** with a reason (the member may upload a better
receipt, up to N tries). An approved payment can be taken back. If the AI is unavailable the receipt still goes to the owner with a warning. Receipt pictures are private (the member and the owner) and deleted after 90 days; the transaction number and
picture fingerprint stay, so a receipt can never be reused.

**Tokens you buy expire** (default 60 days after the owner approves the payment; Money -> Packages -> "Bought tokens expire after", 0 = never). Each approved payment makes a *lot* (`TokenLot`, `app/services/token_lots.py`): spending takes from the lot that ends first, tokens given back (refunds, the unused part of a reserve) go back into the lots they came from, and free tokens (welcome gift, owner grants) never expire. The member is told 7 days before and again when it happens; the maintenance worker removes what is left of an ended lot and writes "Tokens expired" in the token history. Members see how many expire and when on Buy tokens and Tokens and usage.

**Money -> Packages** holds the payment setup (QR picture, account name and ID that receipts are checked against, rate, how long a receipt is valid, limits, a note) and the package list. Members can buy only when a QR code, the receiver and at least one package are set.
Whop will be a second `method` on the same orders (its confirmation replaces the receipt check). Code: `app/services/payment_service.py`, `app/controllers/payment_controller.py`, model `PaymentOrder`, endpoints `/api/payments*` and `/api/admin/payments*`.

## Free version banner and YouTube requests

Members who have never had a payment approved are on the **free version** (the welcome tokens from Money -> Prices, `signup_bonus`, are their free tokens). They see a banner on every page, "You are on the free version. Upgrade ...", with an Upgrade button to Buy tokens; it can be hidden for the session and is not shown on the Buy page. The first approved payment removes it for good. The owner never sees it (`token_service.is_free`, flag `free` on `/api/tokens`).

**Members -> YouTube requests** (owner) has one switch: *Members must be approved before they can connect YouTube*. Off (default): nothing changes. On: a member cannot connect their channel until the owner approves a request they send from My profile -> Connections (`/api/youtube/connect` refuses them). The owner answers by hand with Approve, or Reject with a reason, and can take an approval back; the member is told in the bell and by email. Members who already have a channel connected, and the owner, are not locked out, and everything else in the studio keeps working. Separate from "New sign-ups" (Members -> People). Code: `app/services/access_service.py`, `app/controllers/access_controller.py`, model `AccessRequest`, endpoints `/api/access/youtube*` and `/api/admin/access*`.

## Categories (a game or any topic)

The studio is no longer only for games. **Categories** (the old Games page, same data) holds what you cover: each category is a **video game** or **any other topic** (cooking, space, fitness, music, news ...), set with the *Type* field. A game keeps its game-specific wording (pictures in the look of the game, "the video game X" in the AI prompts); a topic is never called a game (`app/engine/subject.py`, used by the thumbnail pictures, the moment picking, Trending and the thumbnail prompt writer). A topic is often not on Twitch, so its Twitch category can stay empty: that source is skipped and YouTube is searched. Older categories have no type and count as games. The data collection, the routes (`#/games`, `/api/games`) and the Game model keep their names so nothing existing breaks. The sign-in page, the home page, Create, Schedule, Overview and the menu say "category".

**Your own types.** Besides the built-in *Video game* and *Any other topic*, a person can add types (Type list -> "Add a new type..."; **Manage types** edits or deletes them): a name, how an AI prompt should describe a category of that type (`{name}` = the category, e.g. "a cooking channel about {name}"), how its pictures should look, and whether it has Twitch categories (a type without them hides the Twitch field and skips Twitch). Types are personal, up to 20 each; a type that categories use cannot be deleted. Fill with AI chooses among the person's types. Code: `app/engine/subject.py`, model `CategoryType`, endpoints `/api/category-types*`.

## Faceless channels (BETA)

**Faceless** in the menu (tagged Beta; owner only until the owner switches "Who can use the beta" to Everybody on that page). A *channel plan* is one niche (any topic) and one kind of video (Amazing facts, Short stories, Explainers, Tips) with a tone, a picture style, a narrator, a length and videos per week; up to 5 per person. The AI **suggests topics** (about 1 token per batch, price `faceless_topics`; free for the owner), you **approve or reject** each one or write your own (your own is approved at once), and **Make this video** writes a script with the AI (`faceless_service.write_text`) and hands it to the story-video pipeline: scenes, AI pictures, narrator, captions, music, rendered as a vertical Short, paid like any story video. The result is an Edit project plus a rendered video in My videos, published through the usual flow; nothing publishes by itself, and the realistic picture style ticks YouTube's AI label as for story videos. Optional **make the next approved topic by itself** (one at a time, at the plan's pace, hourly check in the maintenance worker) stops by itself when tokens or approved topics run out; it is never available for **sensitive niches** (health, money, law, news and politics): their scripts are told to give only general information and never advice, and every video needs a human decision. Beta limits: Shorts up to about 60 seconds, AI pictures only (no stock footage yet), no learning from results yet. YouTube can stop paying channels that post many near-identical AI videos, so keep topics varied and check each video. Code: `app/services/faceless_service.py`, `app/controllers/faceless_controller.py`, models `ChannelPlan` and `PlanTopic`, endpoints `/api/faceless*`.

## Fill a category with AI (Categories page)

On **Games -> Add a game** the member types only the game name and presses **Fill with AI**. The studio researches the game on the web (the AI chosen for the research page, "AI for clipping research", or the next one that is ready; with none ready it answers from what the AI knows and says so) and fills the thumbnail label, the exact Twitch categories, 4 to 6 YouTube searches and the hashtags, plus one line on what is current (season, update). Nothing is saved until the member presses Add game. Every field is cleaned in code (no links, handles or duplicates, length limits), and when the Twitch keys are saved each category name is checked against Twitch so a name Twitch does not have is left out. The same button on a game's **Edit settings** says **Refresh with AI**; it only fills the form and changes nothing until Save, and never runs by itself. A fill that worked costs a member 0.1 token (price `game_fill` in Money -> Prices; fractions are collected, so 10 fills cost 1 token); a failed fill and the owner are free. Code: `app/engine/game_ai.py`, `app/controllers/game_controller.py` (`/api/games/ai-fill`, polled because the research can take a minute).

## Packages from GitHub (requirements.txt)

Some of the AI work is done by small separate packages, each in its own repository and installed by `pip install -r requirements.txt` (the server needs `git`):

| Package | Used for |
|---|---|
| [llm-router](https://github.com/Aadi100/llm-router) | every Gemini and DeepSeek call (backup models, retries, token counts, low-resolution pictures, Gemini safety refusals) |
| [video-title-writer](https://github.com/Aadi100/video-title-writer) | titles, descriptions, tags and thumbnail words (`app/engine/ai_metadata.py`) |
| [clip-moment-finder](https://github.com/Aadi100/clip-moment-finder) | picking the best moments of a long video (`app/engine/moment_ai.py`) |

The AI calls still go through `app/engine/llm.py`, so the owner's AI choices, the token budget and the receipts work as before.
Three more packages exist for other projects and are not used here: [video-safety-check](https://github.com/Aadi100/video-safety-check), [story-script-writer](https://github.com/Aadi100/story-script-writer) and [thumbnail-design](https://github.com/Aadi100/thumbnail-design).
Each repository is also a Claude Code plugin (skills and agents). After a package changes on GitHub, run `git pull`, `sudo bash deploy/update.sh` and `sudo systemctl restart clipstudio-worker` to pick up the new version.
