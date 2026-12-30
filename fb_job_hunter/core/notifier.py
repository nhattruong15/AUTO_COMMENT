"""Telegram Bot notification helpers using Python's standard library."""

from __future__ import annotations

import html
import json
import urllib.request


def send_telegram_notify(bot_token: str, chat_id: str, message: str) -> bool:
    """Send an HTML-formatted message to a Telegram chat via Bot API.

    Returns True on success and False on any network or API error.
    """
    token = (bot_token or "").strip()
    target_chat = (chat_id or "").strip()
    if not token or not target_chat or not message:
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps(
        {
            "chat_id": target_chat,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            if resp.status != 200:
                return False
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return bool(data.get("ok"))
    except Exception:
        return False


def format_post_telegram_message(
    title: str,
    timestamp: str,
    post_text: str,
    comment_text: str,
    post_url: str,
) -> str:
    """Build a safe HTML-escaped Telegram alert for a matched/commented post."""
    excerpt = html.escape((post_text or "")[:150].strip())
    escaped_cmt = html.escape((comment_text or "").strip())
    escaped_url = html.escape((post_url or "").strip())
    escaped_time = html.escape((timestamp or "").strip())

    lines = [
        f"<b>{html.escape(title)}</b>",
        f"⏰ Thời gian: <code>{escaped_time}</code>",
        f"📝 Nội dung: {excerpt}",
        f"💬 Đã cmt: {escaped_cmt}",
    ]
    if escaped_url:
        lines.append(f'🔗 Link bài: <a href="{escaped_url}">Mở bài viết</a>\n{escaped_url}')
    return "\n".join(lines)
