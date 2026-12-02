"""AI moment picker - our own version of the logic used by open-source clippers (OpenShorts, AI-Youtube-Shorts-Generator,
the n8n "Vizard" template), built on Gemini so it costs nothing extra:

  1. get a transcript with timestamps (YouTube's own auto-captions: no heavy transcription; or Whisper for live clips),
  2. long videos are split into 20-minute chunks with 60 s overlap,
  3. the LLM scores candidate moments 0-100 on hook, humour/surprise, emotional peak, conflict, quotable line and payoff,
     and returns a hook line + reason + a "safe" flag (sexual material is rejected),
  4. overlapping picks are merged (keep the higher score), moments under MIN_SCORE are dropped, the best N are kept.
Every function fails soft: no key / quota / bad JSON -> the caller falls back to its normal behaviour.
"""
import json
import re
import tempfile
import time
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from clip_moment_finder import MomentFinder

from app.engine import clipcfg, subject

MIN_SCORE = 60            # moments below this are not worth a Short
CHUNK_S, OVERLAP_S = 1200, 60
MAX_CHUNKS = 5            # at most this many chunks per video
TIME_BUDGET_S = 150       # give up on one video's analysis after this many seconds
RUN_BUDGET_S = 420        # ...and stop analysing new videos once this much time was spent in one run
_spent = 0.0



def _log(msg: str) -> None:
    print(f"[Moments] {msg}".encode("ascii", "replace").decode("ascii"), flush=True)


def _gemini_json(prompt: str, timeout: int = 90, task: str = "scoring"):
    from app.engine import llm
    return json.loads(llm.generate(task, prompt, json_mode=True, timeout=timeout))


# ------------------------------------------------------------------ scoring ready-made clips (live moments)
def score_clips(items: List[Tuple[str, str, str]], game_name: str) -> Dict[str, Dict]:
    """items: [(id, title, transcript)] -> {id: {score, hook, reason, safe}}. Empty dict if the AI is unavailable."""
    from app.engine import subject
    if not items:
        return {}
    listing = "\n".join(f'- id "{i}": title "{t[:90]}"; spoken words: "{(tr or "(no speech detected)")[:500]}"' for i, t, tr in items)
    prompt = (f"You pick clips for a YouTube Shorts channel about {subject.about(game_name)}. Score each candidate clip (about 40 seconds) "
              f"from 0 to 100 for how likely it is to perform as a Short. {clipcfg.criteria_text()} "
              "If there is no speech, judge from the title and give 50 when unsure. Be critical: most clips should score 40-75. "
              'Reply with JSON only: a list of {"id": string, "score": integer, "hook": "max 8 words", "reason": "max 14 words", "safe": boolean}. '
              "safe=false for anything sexual or nude or suggestive, hateful, or graphically violent.\n" + listing)
    try:
        data = _gemini_json(prompt)
    except Exception as e:
        _log(f"scoring skipped: {e}")
        return {}
    out = {}
    for d in data if isinstance(data, list) else []:
        try:
            out[str(d["id"])] = {"score": max(0, min(100, int(d.get("score", 50)))), "hook": str(d.get("hook", ""))[:80],
                                 "reason": str(d.get("reason", ""))[:120], "safe": bool(d.get("safe", True))}
        except (KeyError, ValueError, TypeError):
            continue
    return out


# ------------------------------------------------------------------ long videos: captions -> best moments
_CAP_CACHE: Dict[str, List[Dict]] = {}


def fetch_captions(url: str) -> List[Dict]:
    """YouTube auto-captions as [{start, end, text}] (seconds). [] if the video has none. The last few are remembered for this run."""
    key = re.sub(r"[?&](si|t|feature)=[^&]*", "", url)
    if key in _CAP_CACHE:
        return _CAP_CACHE[key]
    segs = _fetch_captions(url)
    if segs:                                 # an empty answer may only be a temporary refusal (HTTP 429): never remembered
        if len(_CAP_CACHE) >= 6:
            _CAP_CACHE.pop(next(iter(_CAP_CACHE)))
        _CAP_CACHE[key] = segs
    return segs


def _fetch_captions(url: str) -> List[Dict]:
    from app.engine import discovery as D
    with tempfile.TemporaryDirectory() as td:
        try:
            D._ytdlp("--js-runtimes", "node", "--skip-download", "--write-auto-subs", "--write-subs", "--sub-langs", "en.*,en",
                     "--sub-format", "json3", "--no-playlist", "-o", str(Path(td) / "cap"), url)
        except Exception as e:
            _log(f"no captions ({str(e)[:80]})")
            return []
        files = sorted(Path(td).glob("cap*.json3"))
        if not files:
            return []
        data = json.loads(files[0].read_text(encoding="utf-8"))
    segs = []
    for ev in data.get("events", []):
        text = "".join(s.get("utf8", "") for s in ev.get("segs", []) or []).replace("\n", " ").strip()
        if text:
            st = ev.get("tStartMs", 0) / 1000
            segs.append({"start": st, "end": st + ev.get("dDurationMs", 2000) / 1000, "text": text})
    return segs


def _mmss(t: float) -> str:
    return f"{int(t // 60):02d}:{int(t % 60):02d}"


def _moments_llm(prompt: str, *, system=None, images=None, json: bool = False, max_tokens=None, temperature=None) -> str:
    """The package's AI call, sent through Clip Studio's own router (the owner's AI choice for 'moments', token budget, usage records)."""
    from app.engine import llm
    return llm.generate("moments", (system + chr(10) * 2 if system else "") + prompt, json_mode=json, timeout=75)


def rank_transcript(segs: List[Dict], duration: float, want: int, game_name: str, min_score: int = MIN_SCORE,
                    events: Optional[List[Tuple[float, str]]] = None) -> List[Dict]:
    """Best moments of a long video: [{start, end, score, hook, reason}] sorted by score.
    The reading, checking and cleaning of the moments is done by the clip-moment-finder package (github.com/Aadi100/clip-moment-finder);
    this function gives it the member's own rules (what makes a good clip, the minimum score) and the sound hints."""
    if min_score == MIN_SCORE:
        min_score = clipcfg.load()["min_score"]
    if not segs:
        return []
    criteria = f"This is for a YouTube Shorts channel about {subject.about(game_name)}. Judge the viral potential. {clipcfg.criteria_text()}"
    finder = MomentFinder(_moments_llm, window_seconds=CHUNK_S, overlap_seconds=OVERLAP_S, max_windows=MAX_CHUNKS, criteria=criteria,
                          workers=3, time_budget=TIME_BUDGET_S, top_up=False)      # only moments the AI picked: the callers have their own plan B
    found = finder.find(segs, duration, count=want, min_seconds=20, max_seconds=58, hints=events, min_score=min_score)
    if finder.last_error:
        _log(f"moments: {finder.last_error}")
    return [{"start": m.start, "end": m.end, "score": m.score, "hook": m.hook, "reason": m.reason} for m in found]


def pick_windows(url: str, duration: float, game_name: str, n: int = 4, events: Optional[List[Tuple[float, str]]] = None) -> List[Dict]:
    """The best n moments of a long YouTube video without 'most replayed' data: [{start, end, score, hook, reason}]."""
    global _spent
    if _spent > RUN_BUDGET_S:
        _log("analysis time budget for this run is used up - skipping the AI pick")
        return []
    from app.engine import ai_saver
    ckey = ai_saver.key_of("moments", re.sub(r"[?&](si|t|feature)=[^&]*", "", url), int(duration // 30), n, clipcfg.criteria_text(), [(round(a), b) for a, b in (events or [])])
    hit = ai_saver.cache_get("moments", ckey)
    if hit is not None:
        _log(f"moments of this video were found before: reusing them ({len(hit)})")
        return hit
    t0 = time.time()
    segs = fetch_captions(url)
    if not segs:
        _spent += time.time() - t0
        return []
    before_tokens = ai_saver.spent()
    best = rank_transcript(segs, duration, n, game_name, events=events)
    _spent += time.time() - t0
    for m in best:
        m["start"], m["end"] = round(m["start"], 1), round(min(m["end"], duration), 1)
        _log(f"moment {_mmss(m['start'])}-{_mmss(m['end'])} score {m['score']}: {m['hook']}")
    if best:
        ai_saver.cache_put("moments", ckey, best, max(1500, ai_saver.spent() - before_tokens))
    return best

