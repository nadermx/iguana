#!/usr/bin/env python3
"""Post a video to the club's Facebook Page, Instagram (as a Reel) and YouTube from the command line.

Operator tool, like scripts/meta-social.py (whose Graph helpers and Meta token it reuses) and scripts/google-auth.py
(whose google.json and refresh token it reuses). It runs wherever those credentials live: the dev box, or the
/chat/ agent's account on the VPS. No token is ever printed.

    scripts/social-video.py whoami
        can we reach the Page, Instagram and the YouTube channel
    scripts/social-video.py post --video <url-or-file> --caption-file caption.txt [--title "..."] \\
                                 [--to facebook,instagram,youtube] [--privacy public] [--confirm]
        without --confirm it only checks and prints what would go out (exit 2); with it, it publishes

The video: Meta fetches it from a public https address (a /site-videos/ web copy from /videos/ is exactly that),
so Facebook and Instagram need a URL. YouTube takes the bytes: a local file, or the URL downloaded first.

Captions are the brand's voice and carry no em or en dashes (checked). Instagram links are not clickable, so put
"link in bio" there rather than a URL. The YouTube title defaults to the caption's first line.

TikTok is not here yet: posting needs TikTok's Content Posting API, a different app from the Marketing API one
(docs/tiktok.md).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import mimetypes
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ms = _load("meta_social", "meta-social.py")
ga = _load("google_auth", "google-auth.py")

PLATFORMS = ("facebook", "instagram", "youtube")
YOUTUBE_UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
YOUTUBE_API = "https://www.googleapis.com/youtube/v3"
YOUTUBE_COMEDY = "23"
LIMITS = {"instagram": 2200, "facebook": 63206, "youtube": 5000}
YOUTUBE_TITLE_MAX = 100
DASHES = ("\u2014", "\u2013")


class PostError(Exception):
    pass


# ---------------------------------------------------------------------------------------------------------------
# Checks (pure, tested offline)


def parse_targets(value: str) -> list[str]:
    targets = [t.strip().lower() for t in value.split(",") if t.strip()]
    aliases = {"fb": "facebook", "ig": "instagram", "yt": "youtube", "all": None}
    out: list[str] = []
    for t in targets:
        t = aliases.get(t, t)
        if t is None:
            return list(PLATFORMS)
        if t not in PLATFORMS:
            raise SystemExit(f"unknown platform {t!r}; use {', '.join(PLATFORMS)}")
        if t not in out:
            out.append(t)
    return out


def default_title(caption: str) -> str:
    first = next((line.strip() for line in caption.splitlines() if line.strip()), "Iguana Comedy")
    return first[:YOUTUBE_TITLE_MAX].rstrip()


def text_problems(caption: str, title: str, targets: list[str]) -> list[str]:
    problems = []
    if not caption.strip():
        problems.append("the caption is empty")
    for label, text in (("caption", caption), ("title", title)):
        if any(d in text for d in DASHES):
            problems.append(f"the {label} has an em or en dash; rewrite the sentence")
    for platform in targets:
        if len(caption) > LIMITS[platform]:
            problems.append(f"{platform}: caption is {len(caption)} characters, the limit is {LIMITS[platform]}")
    if "instagram" in targets and "http" in caption:
        problems.append("instagram: links in a caption are not clickable; say \"link in bio\" instead")
    if "youtube" in targets:
        if len(title) > YOUTUBE_TITLE_MAX:
            problems.append(f"youtube: title is {len(title)} characters, the limit is {YOUTUBE_TITLE_MAX}")
        if "<" in title or ">" in title:
            problems.append("youtube: the title may not contain < or >")
    return problems


def source_problems(video: str, targets: list[str]) -> list[str]:
    is_url = video.startswith(("http://", "https://"))
    problems = []
    if not is_url and not pathlib.Path(video).is_file():
        problems.append(f"{video} is neither an https address nor a file here")
    if not is_url and set(targets) & {"facebook", "instagram"}:
        problems.append("facebook/instagram fetch the video themselves: give a public https address "
                        "(the /site-videos/ copy from /videos/), not a local file")
    if video.startswith("http://"):
        problems.append("use https: Meta refuses plain http video addresses")
    return problems


def probe(video: str) -> dict:
    """Duration, size and orientation via ffprobe, which reads files and URLs alike. Empty when unavailable."""
    if not shutil.which("ffprobe"):
        return {}
    try:
        out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                              "stream=width,height:format=duration,size", "-of", "json", video],
                             capture_output=True, text=True, timeout=60).stdout
        data = json.loads(out or "{}")
    except (OSError, subprocess.SubprocessError, ValueError):
        return {}
    stream = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}
    try:
        return {"width": int(stream.get("width") or 0), "height": int(stream.get("height") or 0),
                "seconds": float(fmt.get("duration") or 0), "bytes": int(fmt.get("size") or 0)}
    except ValueError:
        return {}


def media_notes(info: dict, targets: list[str]) -> list[str]:
    """Warnings, not blocks: the platforms decide, these only say what to expect."""
    notes = []
    if not info:
        return ["could not read the video's length or shape (no ffprobe, or the address did not answer)"]
    w, h, s = info.get("width", 0), info.get("height", 0), info.get("seconds", 0)
    notes.append(f"video: {w}x{h}, {s:.0f}s, {info.get('bytes', 0) / 1e6:.1f} MB")
    if "instagram" in targets and s and not 3 <= s <= 900:
        notes.append("instagram: Reels published through the API must run 3 seconds to 15 minutes")
    if "instagram" in targets and w and h and w > h:
        notes.append("instagram: a landscape video shows letterboxed in Reels; 9:16 fills the screen")
    if "youtube" in targets and s and s <= 180 and h > w:
        notes.append("youtube: vertical and 3 minutes or less, so YouTube will treat it as a Short")
    return notes


# ---------------------------------------------------------------------------------------------------------------
# Publishing


def publish_facebook(video_url: str, caption: str, title: str) -> str:
    pt = ms.page_token()
    result = ms.post(f"{ms.PAGE_ID}/videos", pt, file_url=video_url, description=caption, title=title,
                     published="true")
    video_id = result.get("id")
    if not video_id:
        raise PostError("Facebook did not return a video id")
    link = None
    try:
        link = ms.get(video_id, pt, fields="permalink_url").get("permalink_url")
    except ms.GraphError:
        pass
    if link and link.startswith("/"):
        link = "https://www.facebook.com" + link
    return f"video {video_id}, {link or 'link once Facebook finishes processing'}"


def publish_instagram(video_url: str, caption: str, wait_seconds: int = 600) -> str:
    container = ms.post(f"{ms.INSTAGRAM_ID}/media", media_type="REELS", video_url=video_url, caption=caption,
                        share_to_feed="true").get("id")
    if not container:
        raise PostError("Instagram did not return a media container id")
    print(f"instagram container {container} created, waiting for Instagram to process the video")
    deadline = time.monotonic() + wait_seconds
    while True:
        state = ms.get(container, fields="status_code,status")
        code = state.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise PostError(f"Instagram container {container} is {code}: {state.get('status')}")
        if time.monotonic() > deadline:
            raise PostError(f"Instagram container {container} still {code} after {wait_seconds}s; nothing published")
        time.sleep(10)
    media_id = ms.post(f"{ms.INSTAGRAM_ID}/media_publish", creation_id=container).get("id")
    link = ms.get(media_id, fields="permalink").get("permalink") if media_id else None
    return f"reel {media_id}, {link}"


def youtube_token() -> str:
    try:
        creds = ga.load(ga.CREDENTIALS)
    except OSError as exc:
        raise PostError(f"cannot read {ga.CREDENTIALS}: {exc}") from None
    if not creds.get("refresh_token"):
        raise PostError("no Google refresh token yet: finish scripts/google-auth.py first (docs/google.md)")
    try:
        return ga.access_token(creds)
    except urllib.error.HTTPError as exc:
        raise PostError(f"Google refused the refresh token ({exc.code}); run google-auth.py status") from None


def youtube_metadata(caption: str, title: str, privacy: str) -> dict:
    return {
        "snippet": {"title": title, "description": caption, "categoryId": YOUTUBE_COMEDY,
                    "defaultLanguage": "es", "tags": ["Iguana Comedy", "stand up", "Playa del Carmen", "comedia"]},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False, "embeddable": True},
    }


def _local_copy(video: str, workdir: pathlib.Path) -> pathlib.Path:
    if not video.startswith(("http://", "https://")):
        return pathlib.Path(video)
    target = workdir / ("video" + (pathlib.Path(urllib.parse.urlparse(video).path).suffix or ".mp4"))
    print(f"youtube   downloading {video} for the upload")
    with urllib.request.urlopen(video, timeout=120) as response, open(target, "wb") as fh:
        shutil.copyfileobj(response, fh, 1 << 20)
    return target


def publish_youtube(video: str, caption: str, title: str, privacy: str) -> str:
    access = youtube_token()
    with tempfile.TemporaryDirectory(prefix="iguana-yt-") as tmp:
        path = _local_copy(video, pathlib.Path(tmp))
        size = path.stat().st_size
        kind = mimetypes.guess_type(path.name)[0] or "video/mp4"
        start = urllib.request.Request(
            f"{YOUTUBE_UPLOAD}?uploadType=resumable&part=snippet,status",
            data=json.dumps(youtube_metadata(caption, title, privacy)).encode(), method="POST",
            headers={"Authorization": f"Bearer {access}", "Content-Type": "application/json; charset=UTF-8",
                     "X-Upload-Content-Length": str(size), "X-Upload-Content-Type": kind})
        try:
            with urllib.request.urlopen(start, timeout=60) as response:
                session = response.headers["Location"]
            with open(path, "rb") as fh:
                upload = urllib.request.Request(session, data=fh, method="PUT",
                                                headers={"Content-Length": str(size), "Content-Type": kind})
                with urllib.request.urlopen(upload, timeout=3600) as response:
                    result = json.load(response)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:400]
            raise PostError(f"YouTube refused the upload ({exc.code}): {detail}") from None
    video_id = result.get("id")
    if not video_id:
        raise PostError("YouTube did not return a video id")
    return f"video {video_id} ({privacy}), https://youtu.be/{video_id}"


# ---------------------------------------------------------------------------------------------------------------
# Commands


def cmd_whoami(_args) -> None:
    try:
        pt = ms.page_token()
        page = ms.get(ms.PAGE_ID, pt, fields="name")
        print(f"facebook  OK: Page {page.get('name')} ({ms.PAGE_ID})")
    except (ms.GraphError, SystemExit) as exc:
        print(f"facebook  NO: {exc}")
    try:
        ig = ms.get(ms.INSTAGRAM_ID, fields="username")
        print(f"instagram OK: @{ig.get('username')} ({ms.INSTAGRAM_ID})")
    except (ms.GraphError, SystemExit) as exc:
        print(f"instagram NO: {exc}")
    try:
        access = youtube_token()
        request = urllib.request.Request(f"{YOUTUBE_API}/channels?part=snippet&mine=true",
                                         headers={"Authorization": f"Bearer {access}"})
        with urllib.request.urlopen(request, timeout=30) as response:
            items = json.load(response).get("items", [])
        names = ", ".join(f"{i['snippet']['title']} ({i['id']})" for i in items) or "the token reaches no channel"
        print(f"youtube   OK: {names}")
    except (PostError, urllib.error.URLError) as exc:
        print(f"youtube   NO: {exc}")
    print("tiktok    NO: needs TikTok's Content Posting API app (docs/tiktok.md)")


def cmd_post(args) -> None:
    targets = parse_targets(args.to)
    caption = pathlib.Path(args.caption_file).read_text().strip() if args.caption_file else (args.caption or "")
    title = (args.title or default_title(caption)).strip()
    blocked = text_problems(caption, title, targets) + source_problems(args.video, targets)
    print(f"video:    {args.video}\nto:       {', '.join(targets)}")
    if "youtube" in targets or "facebook" in targets:
        print(f"title:    {title}")
    if "youtube" in targets:
        print(f"youtube:  {args.privacy}")
    print(f"caption:\n{caption}\n")
    for note in media_notes(probe(args.video), targets):
        print(f"note: {note}")
    for problem in blocked:
        print(f"BLOCKED: {problem}")
    if not args.confirm:
        print("\nNOT POSTED: this was a check. Re-run with --confirm to publish.", file=sys.stderr)
        sys.exit(2)
    if blocked:
        sys.exit("\nnot posted: fix the BLOCKED items above first")
    done = []
    for platform in targets:
        try:
            if platform == "facebook":
                line = publish_facebook(args.video, caption, title)
            elif platform == "instagram":
                line = publish_instagram(args.video, caption)
            else:
                line = publish_youtube(args.video, caption, title, args.privacy)
        except (PostError, ms.GraphError, urllib.error.URLError, OSError) as exc:
            already = f" ({', '.join(done)} WAS already published: do not re-run those)" if done else ""
            sys.exit(f"{platform} FAILED: {exc}{already}")
        print(f"{platform:9s} published: {line}")
        done.append(platform)


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("whoami", help="check the Page, Instagram and YouTube are reachable").set_defaults(func=cmd_whoami)
    p = sub.add_parser("post", help="check, and with --confirm publish, one video")
    p.add_argument("--video", required=True, help="public https address (Meta needs one) or a local file")
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--caption-file")
    group.add_argument("--caption")
    p.add_argument("--title", help="YouTube and Facebook title; defaults to the caption's first line")
    p.add_argument("--to", default="facebook,instagram,youtube", help="comma list: facebook, instagram, youtube")
    p.add_argument("--privacy", choices=("public", "unlisted", "private"), default="public", help="YouTube only")
    p.add_argument("--confirm", action="store_true", help="actually publish")
    p.set_defaults(func=cmd_post)
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
