"""Keyword matching, spintax rendering, and deterministic post ID helpers."""

from __future__ import annotations

import hashlib
import random
import re

_SPIN_PATTERN = re.compile(r"\{([^{}]+)\}")
_POST_ID_PATTERN = re.compile(
    r"(?:/posts/|/permalink/|story_fbid=|multi_permalinks=|/videos/|/photos/|/reel/)(pfbid[A-Za-z0-9]+|[A-Za-z0-9_.-]+)"
    r"|(pfbid[A-Za-z0-9]+)"
)
_FB_DECOY_PATTERN = re.compile(
    r"(?:\bFacebook\b[\s·•|]*){2,}"
    r"|Chỉ báo trạng thái online\s*"
    r"|Đang hoạt động\s*"
    r"|(?:\b[^\W_]\s+){4,}[^\W_]\b",
    re.IGNORECASE,
)


_SPONSORED_PATTERN = re.compile(
    r"(?:^|\s)(?:Được tài trợ|Sponsored)(?:\s|$)",
    re.IGNORECASE,
)
_FOOTER_SPLIT_PATTERN = re.compile(
    r"\n\s*(?:Thích|Like)\s*(?:\n|\s)+(?:Bình luận|Comment)\b|\n\s*Viết bình luận\.\.\.|\n\s*Write a comment\.\.\.",
    re.IGNORECASE,
)


def clean_post_text(text: str) -> str:
    """Strip Facebook anti-scrape decoy tokens, obfuscated chars, and status noise."""
    cleaned = _FB_DECOY_PATTERN.sub(" ", text or "")
    return " ".join(cleaned.split()).strip()


def extract_post_body(raw_text: str) -> str:
    """Isolate the post's own header/body text before the action bar and comment list."""
    if not raw_text:
        return ""
    head = _FOOTER_SPLIT_PATTERN.split(raw_text, maxsplit=1)[0]
    return clean_post_text(head)


def is_sponsored_post(text: str) -> bool:
    """Return True if the card appears to be a Facebook Sponsored ad."""
    return bool(text and _SPONSORED_PATTERN.search(text[:250]))


def parse_keywords(raw: str) -> list[str]:
    """Parse comma-separated keywords into a normalized lowercase list."""
    return [kw.strip().lower() for kw in raw.split(",") if kw.strip()]


def match_post(
    text: str,
    include_keywords: list[str],
    exclude_keywords: list[str],
) -> tuple[bool, str | None]:
    """Check if post text matches include_keywords and avoids exclude_keywords.

    Matching is case-insensitive.
    """
    if not text or not include_keywords:
        return False, None

    text_lower = text.lower()
    for ex in exclude_keywords:
        if ex in text_lower:
            return False, None

    for inc in include_keywords:
        if inc in text_lower:
            return True, inc

    return False, None


def spin_text(template: str, avoid: str | None = None) -> str:
    """Resolve {A|B|C} spintax blocks randomly, avoiding immediate repeats when possible."""
    def _render() -> str:
        result = template
        while True:
            match = _SPIN_PATTERN.search(result)
            if not match:
                break
            result = _SPIN_PATTERN.sub(
                lambda m: random.choice(m.group(1).split("|")),
                result,
            )
        return result.strip()

    chosen = _render()
    if avoid and "{" in template:
        for _ in range(4):
            if chosen != avoid:
                break
            chosen = _render()
    return chosen


def build_post_id(href: str | None, text: str) -> str:
    """Build a stable post identifier from permalink/post URL or cleaned content hash."""
    if href:
        match = _POST_ID_PATTERN.search(href)
        if match:
            post_token = match.group(1) or match.group(2)
            if post_token:
                return f"fb_{post_token}"

    cleaned = clean_post_text(text)
    sample = (cleaned[:300] if cleaned else " ".join(text[:300].split())).encode("utf-8")
    digest = hashlib.sha256(sample).hexdigest()[:24]
    return f"hash_{digest}"
