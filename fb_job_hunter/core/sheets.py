"""Fetch Facebook group URLs from a public Google Sheet (no API key required)."""

from __future__ import annotations

import csv
import io
import re
import urllib.error
import urllib.request

_SHEET_ID_PATTERN = re.compile(r"/spreadsheets/d/([A-Za-z0-9-_]+)")
_GID_PATTERN = re.compile(r"[?&#]gid=(\d+)")
_FB_URL_PATTERN = re.compile(
    r"(?:https?://)?(?:www\.|m\.|web\.)?(?:facebook\.com|fb\.com)/[^\s,\"'<>]+",
    re.IGNORECASE,
)


def to_csv_export_url(sheet_url: str) -> str:
    """Convert a Google Sheets share/edit URL into a CSV export URL."""
    url = sheet_url.strip()
    if not url:
        raise ValueError("Vui lòng nhập link Google Sheet.")

    if "output=csv" in url or "format=csv" in url:
        return url

    id_match = _SHEET_ID_PATTERN.search(url)
    if not id_match:
        raise ValueError(
            "Link Google Sheet không hợp lệ (cần có dạng https://docs.google.com/spreadsheets/d/...)."
        )

    sheet_id = id_match.group(1)
    export_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv"

    gid_match = _GID_PATTERN.search(url)
    if gid_match:
        export_url += f"&gid={gid_match.group(1)}"

    return export_url


def column_to_index(column: str) -> int | None:
    """Convert column spec ('A', 'B', 'AA', or '1') to 0-based index, or None for auto."""
    cleaned = column.strip().upper()
    if not cleaned or cleaned in ("AUTO", "TỰ ĐỘNG", "TU DONG"):
        return None

    if cleaned.isdigit():
        num = int(cleaned)
        if num < 1:
            raise ValueError("Số thứ tự cột phải >= 1.")
        return num - 1

    if cleaned.isalpha() and cleaned.isascii():
        index = 0
        for ch in cleaned:
            index = index * 26 + (ord(ch) - ord("A") + 1)
        return index - 1

    raise ValueError(f"Cột '{column}' không hợp lệ (nhập chữ A/B/C... hoặc để trống).")


def extract_fb_urls_from_csv(csv_text: str, column: str = "") -> list[str]:
    """Extract unique Facebook URLs from CSV text."""
    col_idx = column_to_index(column)
    reader = csv.reader(io.StringIO(csv_text))
    urls: list[str] = []
    seen: set[str] = set()

    for row in reader:
        if not row:
            continue
        if col_idx is not None:
            cells = [row[col_idx]] if col_idx < len(row) else []
        else:
            cells = row

        for cell in cells:
            for match in _FB_URL_PATTERN.finditer(cell or ""):
                found = match.group(0).strip().rstrip(").;")
                if not found.lower().startswith(("http://", "https://")):
                    found = f"https://{found}"
                if found not in seen:
                    seen.add(found)
                    urls.append(found)

    return urls


def fetch_group_urls_from_sheet(
    sheet_url: str,
    column: str = "",
    timeout: int = 15,
) -> list[str]:
    """Download a public Google Sheet as CSV and return unique Facebook URLs."""
    export_url = to_csv_export_url(sheet_url)
    req = urllib.request.Request(
        export_url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; FBJobHunter/1.0)"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            raise RuntimeError(
                "Không có quyền đọc Sheet. Hãy bật chia sẻ: 'Bất kỳ ai có đường liên kết đều có thể xem'."
            ) from exc
        if exc.code == 404:
            raise RuntimeError("Không tìm thấy Google Sheet (lỗi 404).") from exc
        raise RuntimeError(f"Lỗi HTTP khi tải Google Sheet: {exc.code}.") from exc
    except Exception as exc:
        raise RuntimeError(f"Không thể kết nối tải Google Sheet: {exc}") from exc

    csv_text = raw.decode("utf-8-sig", errors="replace")
    return extract_fb_urls_from_csv(csv_text, column=column)
