"""Creative Commons mode: make a video only from YouTube videos whose owner marked them Creative Commons (CC BY).

On YouTube a creator can license an upload under "Creative Commons Attribution" (CC BY). Anyone may reuse such a video, if they credit the creator.
In this mode the studio
  1. asks YouTube only for videos with that licence (the search filter "Features > Creative Commons"),
  2. uses YouTube only (Twitch clips, live streams and the saved bank are left out: none of them carries this licence),
  3. checks the licence AGAIN on each video it is about to use (YouTube's own data for that video), so a wrong search result never gets through,
  4. writes the licence and the original link into the video's description, next to the creator credit,
  5. counts the licence in the reused-content risk score (a little less risk, not none: the video can still contain someone else's music or footage).
It costs nothing extra. The licence is the creator's permission to reuse the video; it says nothing about material inside it that belongs to somebody else.
"""
import os
from typing import Tuple

LICENSE_NAME = "Creative Commons Attribution (CC BY)"
LICENSE_URL = "https://creativecommons.org/licenses/by/3.0/"
CODE = "cc-by"


def on() -> bool:
    """Is this run in Creative Commons mode? (queue_service sets CLIPSTUDIO_CC for the pipeline process.)"""
    return (os.environ.get("CLIPSTUDIO_CC") or "").strip().lower() in ("1", "true", "yes", "on")


def is_cc(license_text: str) -> bool:
    return "creative commons" in (license_text or "").lower()


def verify(url: str) -> Tuple[bool, str]:
    """(ok, reason): does YouTube itself say this video is licensed Creative Commons? Asked of the video page, not of the search."""
    from app.engine import discovery as D
    try:
        out = D._ytdlp("--skip-download", "--no-playlist", "--print", "%(license)s", url, capture=True, timeout=90)
    except D.yt_access.YouTubeBlocked:
        raise
    except Exception as e:
        return False, f"the licence could not be checked ({str(e)[:80]})"
    lic = (out or "").strip().splitlines()[0].strip() if (out or "").strip() else ""
    if is_cc(lic):
        return True, lic
    return False, "YouTube does not list this video as Creative Commons" + (f" (it says: {lic[:60]})" if lic and lic.upper() != "NA" else "")
