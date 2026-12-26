"""Translate raw yt-dlp/system errors into clear, beginner-friendly messages."""

from __future__ import annotations


def friendly_error_message(raw_error: str) -> str:
    text = (raw_error or "").strip()
    if not text:
        return "An unknown error occurred. Please check the link and try again."

    lower = text.lower()

    if "drm" in lower or "widevine" in lower or "playready" in lower or "fairplay" in lower:
        return "This content is DRM-protected. StreamFetch does not bypass DRM or copy protections."
    if "unsupported url" in lower:
        return "This link is not supported by yt-dlp. Make sure it points to a supported video or audio page."
    if "is not a valid url" in lower or "invalid url" in lower:
        return "The link does not look like a valid web address (must start with http:// or https://)."
    if "private video" in lower:
        return "This video is private and cannot be downloaded without authorization."
    if "members-only" in lower or "join this channel" in lower or "subscription" in lower:
        return "This video requires a membership or subscription. StreamFetch does not bypass access restrictions."
    if "sign in to confirm your age" in lower or "age-restricted" in lower or "confirm your age" in lower:
        return "This video is age-restricted and requires signing in to view."
    if "video unavailable" in lower or "has been removed" in lower or "deleted" in lower:
        return "This video is unavailable, deleted, or has been removed by the uploader."
    if "not available in your country" in lower or "geo-restricted" in lower or "blocked it in your country" in lower:
        return "This video is restricted in your region."
    if "copyright" in lower and ("claim" in lower or "blocked" in lower or "removed" in lower):
        return "This video is blocked or unavailable due to a copyright restriction."
    if "ffmpeg" in lower and ("not installed" in lower or "not found" in lower or "is not installed" in lower):
        return "FFmpeg is required to merge video/audio or convert formats. Open Dependencies Setup to install it."
    if "no space left on device" in lower or "disk full" in lower or "errno 28" in lower:
        return "Not enough free disk space in the selected download folder. Try choosing another drive."
    if "permission denied" in lower or "access is denied" in lower or "errno 13" in lower:
        return "Permission denied when saving the file. Choose a different folder you own (like Videos or your HDD)."
    if "http error 429" in lower or "too many requests" in lower:
        return "Too many requests sent to the site. Wait a minute and click Retry."
    if "http error 403" in lower or "forbidden" in lower:
        return "Access was forbidden (HTTP 403). Updating yt-dlp in Setup may resolve this."
    if "http error 404" in lower or "not found" in lower:
        return "The video page was not found (HTTP 404). Please double-check the URL."
    if "timed out" in lower or "timeout" in lower:
        return "The connection timed out. Check your internet connection and click Retry."
    if "certificate_verify_failed" in lower or "ssl:" in lower:
        return "Secure connection (SSL/HTTPS) check failed. Check your network, VPN/proxy, or system date & time."
    if (
        "getaddrinfo failed" in lower
        or "name or service not known" in lower
        or "unable to connect" in lower
        or "network is unreachable" in lower
        or "connection reset" in lower
        or "connection aborted" in lower
        or "failed to establish a new connection" in lower
    ):
        return "Network connection error. Check your internet connection and try again."
    if "live event will begin" in lower or "premieres in" in lower:
        return "This video hasn't started streaming yet. Try again after it goes live or finishes."
    if "requested format is not available" in lower:
        return "That specific format/quality is no longer available for this video. Try selecting 'Best Available'."
    if "sign in to confirm you" in lower or "bot" in lower and "sign in" in lower:
        return "The website asked for verification to continue. Try again later or update yt-dlp."

    # Keep concise version of the underlying ERROR line if available.
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    error_lines = [line for line in lines if "error:" in line.lower()]
    snippet = error_lines[-1] if error_lines else lines[-1]
    if snippet.lower().startswith("error:"):
        snippet = snippet[6:].strip()
    if len(snippet) > 220:
        snippet = snippet[:217] + "..."
    return snippet
