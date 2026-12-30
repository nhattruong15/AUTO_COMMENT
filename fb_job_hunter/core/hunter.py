"""Playwright automation engine for fast Facebook group job hunting."""

from __future__ import annotations

import random
import threading
import time
from collections import deque
from datetime import datetime
from typing import Any, Callable
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

from playwright.sync_api import BrowserContext, Page, Route, sync_playwright

from core.matcher import (
    build_post_id,
    clean_post_text,
    extract_post_body,
    is_sponsored_post,
    match_post,
    parse_keywords,
    spin_text,
)
from core.notifier import format_post_telegram_message, send_telegram_notify
from core.storage import PROFILE_DIR, Storage

BLOCKED_RESOURCE_TYPES = frozenset({"image", "media", "font"})
_CHECKPOINT_URL_MARKERS = ("/checkpoint", "/login", "/recover", "two_step_verification")
_BLOCK_TEXT_MARKERS = (
    "tạm thời bị chặn",
    "bạn đã bị hạn chế",
    "tài khoản của bạn đã bị khóa",
    "temporarily blocked",
    "you can't use this feature right now",
    "we suspended your account",
    "xác nhận danh tính của bạn",
)

LogCallback = Callable[[str], None]
StatusCallback = Callable[[bool, int | None, int], None]
NotifyCallback = Callable[[str, str], None]

_login_lock = threading.Lock()
_login_thread: threading.Thread | None = None
_login_stop_event = threading.Event()


_COMMENT_ARIA_PREFIXES = ("bình luận", "comment", "phản hồi", "reply")


def _ts() -> str:
    return datetime.now().strftime("%H:%M:%S")


def normalize_group_url(url: str) -> str:
    """Append sorting_setting=CHRONOLOGICAL to a Facebook group URL."""
    cleaned = url.strip()
    if not cleaned:
        return ""
    if not cleaned.startswith(("http://", "https://")):
        cleaned = f"https://{cleaned}"

    parsed = urlparse(cleaned)
    query_pairs = dict(parse_qsl(parsed.query, keep_blank_values=True))
    query_pairs["sorting_setting"] = "CHRONOLOGICAL"
    new_query = urlencode(query_pairs)
    return urlunparse(parsed._replace(query=new_query))


def parse_group_urls(raw: str) -> list[str]:
    """Parse newline-separated group URLs and normalize each."""
    urls: list[str] = []
    seen: set[str] = set()
    for line in raw.splitlines():
        normalized = normalize_group_url(line)
        if normalized and normalized not in seen:
            seen.add(normalized)
            urls.append(normalized)
    return urls


def play_notification_sound() -> None:
    """Play a short, non-blocking 2-tone notification chime on Windows."""
    def _beep() -> None:
        try:
            import winsound

            winsound.Beep(1200, 140)
            winsound.Beep(1600, 200)
        except Exception:
            try:
                import winsound

                winsound.MessageBeep(winsound.MB_ICONASTERISK)
            except Exception:
                try:
                    print("\a", end="", flush=True)
                except Exception:
                    pass

    threading.Thread(target=_beep, daemon=True).start()


def _cleanup_stale_profile_locks() -> None:
    """Remove stale Chromium lockfiles in PROFILE_DIR when no process holds them."""
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        lock_file = PROFILE_DIR / name
        if lock_file.exists() or lock_file.is_symlink():
            try:
                lock_file.unlink()
            except OSError:
                pass


def _launch_persistent_context(
    playwright_instance: Any,
    log_cb: LogCallback,
) -> BrowserContext:
    """Launch persistent Chromium context (Chrome -> Edge -> Playwright Chromium)."""
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    _cleanup_stale_profile_locks()
    common_args = [
        "--disable-notifications",
        "--disable-infobars",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    attempts: tuple[tuple[str | None, str], ...] = (
        ("chrome", "Google Chrome"),
        ("msedge", "Microsoft Edge"),
        (None, "Chromium mặc định"),
    )
    last_exc: Exception | None = None
    for channel, label in attempts:
        try:
            kwargs: dict[str, Any] = {
                "user_data_dir": str(PROFILE_DIR),
                "headless": False,
                "args": common_args,
                "viewport": {"width": 1280, "height": 800},
            }
            if channel is not None:
                kwargs["channel"] = channel
            return playwright_instance.chromium.launch_persistent_context(**kwargs)
        except Exception as exc:
            if "Opening in existing browser session" in str(exc) or "already in use" in str(exc):
                raise
            last_exc = exc
            if channel is not None:
                log_cb(f"[{_ts()}] Không mở được {label}, thử trình duyệt dự phòng...")
    raise RuntimeError(f"Không khởi động được trình duyệt nào: {last_exc}")


def close_login_browser(timeout: float = 5.0) -> None:
    """Close the manual login browser if it is currently open."""
    _login_stop_event.set()
    with _login_lock:
        thread = _login_thread
    if thread is not None and thread.is_alive():
        thread.join(timeout=timeout)


def open_login_browser(log_cb: LogCallback) -> None:
    """Open Facebook in a persistent browser window for manual login."""
    global _login_thread

    with _login_lock:
        if _login_thread is not None and _login_thread.is_alive():
            log_cb(f"[{_ts()}] Trình duyệt đăng nhập đang mở sẵn.")
            return
        _login_stop_event.clear()

        def _worker() -> None:
            log_cb(f"[{_ts()}] Đang mở trình duyệt đăng nhập Facebook...")
            try:
                with sync_playwright() as p:
                    context = _launch_persistent_context(p, log_cb)
                    page = context.pages[0] if context.pages else context.new_page()
                    page.goto("https://www.facebook.com/", wait_until="domcontentloaded")
                    log_cb(
                        f"[{_ts()}] Hãy đăng nhập Facebook trên cửa sổ trình duyệt, sau đó đóng trình duyệt để lưu session."
                    )
                    while not _login_stop_event.is_set():
                        try:
                            if not context.pages:
                                break
                            context.pages[0].wait_for_timeout(400)
                        except Exception:
                            break
                    try:
                        context.close()
                    except Exception:
                        pass
                    log_cb(f"[{_ts()}] Đã đóng trình duyệt đăng nhập và lưu session.")
            except Exception as exc:
                msg = str(exc)
                if "Opening in existing browser session" in msg or "already in use" in msg:
                    log_cb(
                        f"[{_ts()}] Lỗi: Profile data/fb_profile đang được sử dụng bởi một trình duyệt khác. "
                        "Hãy đóng cửa sổ Chrome/Chromium đang mở hoặc tắt tiến trình chạy nền rồi thử lại."
                    )
                else:
                    log_cb(f"[{_ts()}] Lỗi khi mở trình duyệt đăng nhập: {exc}")

        _login_thread = threading.Thread(target=_worker, daemon=True)
        _login_thread.start()


class JobHunter:
    """Background worker that monitors Facebook groups and comments on matching posts."""

    def __init__(
        self,
        storage: Storage,
        on_log: LogCallback,
        on_status: StatusCallback,
        on_notify: NotifyCallback | None = None,
    ) -> None:
        self._storage = storage
        self._on_log = on_log
        self._on_status = on_status
        self._on_notify = on_notify
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._dry_run_seen: set[str] = set()
        self._session_commented = 0
        self._comment_timestamps: deque[float] = deque()
        self._last_comment_at: float = 0.0
        self._last_comment_text: str | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, config: dict[str, Any]) -> bool:
        """Start hunting in a daemon background thread."""
        if self.is_running:
            return False

        urls = parse_group_urls(str(config.get("group_urls", "")))
        if not urls:
            self._log("Vui lòng nhập ít nhất 1 link nhóm Facebook.")
            return False

        include_kw = parse_keywords(str(config.get("include_keywords", "")))
        if not include_kw:
            self._log("Vui lòng nhập ít nhất 1 từ khóa cần tìm (include).")
            return False

        comment_template = str(config.get("comment_template", "")).strip()
        if not comment_template:
            self._log("Vui lòng nhập mẫu bình luận.")
            return False

        self._stop_event.clear()
        self._dry_run_seen.clear()
        self._comment_timestamps.clear()
        self._last_comment_at = 0.0
        self._last_comment_text = None
        self._session_commented = 0
        self._thread = threading.Thread(
            target=self._run_loop,
            args=(config, urls, include_kw),
            daemon=True,
        )
        self._thread.start()
        return True

    def stop(self, wait: bool = False, timeout: float = 3.0) -> None:
        """Signal the background thread to stop immediately."""
        if self.is_running:
            self._log("Đang dừng tool...")
        self._stop_event.set()
        if wait and self._thread is not None and self._thread.is_alive():
            self._thread.join(timeout=timeout)

    def _log(self, message: str) -> None:
        self._on_log(f"[{_ts()}] {message}")

    def _update_status(self, running: bool, countdown: int | None) -> None:
        self._on_status(running, countdown, self._session_commented)

    def _run_loop(
        self,
        config: dict[str, Any],
        urls: list[str],
        include_kw: list[str],
    ) -> None:
        exclude_kw = parse_keywords(str(config.get("exclude_keywords", "")))
        comment_template = str(config.get("comment_template", "")).strip()
        base_interval = max(10, int(config.get("reload_interval", 25)))
        block_media = bool(config.get("block_media", True))
        dry_run = bool(config.get("dry_run", True))
        sound_enabled = bool(config.get("sound_enabled", True))
        shuffle_groups = bool(config.get("shuffle_groups", True))
        stop_on_checkpoint = bool(config.get("stop_on_checkpoint", True))
        max_per_hour = max(0, int(config.get("max_comments_per_hour", 15)))
        comment_cooldown = max(0, int(config.get("comment_cooldown", 8)))
        enable_telegram = bool(config.get("enable_telegram", True))
        telegram_token = str(config.get("telegram_token", "")).strip()
        telegram_chat_id = str(config.get("telegram_chat_id", "")).strip()

        self._update_status(True, None)
        limit_desc = f"{max_per_hour}/giờ" if max_per_hour > 0 else "Không giới hạn"
        self._log(
            f"Bắt đầu săn khách ({len(urls)} nhóm) | Chu kỳ ~{base_interval}s | "
            f"Giới hạn: {limit_desc} | Nghỉ giữa cmt: {comment_cooldown}s | "
            f"Chặn ảnh: {'Bật' if block_media else 'Tắt'} | "
            f"DRY_RUN: {'Bật' if dry_run else 'Tắt'}"
        )
        if base_interval < 15:
            self._log(
                "[Cảnh báo Anti-Spam] Chu kỳ dưới 15s dễ bị Facebook hạn chế; khuyến nghị >= 20s."
            )

        close_login_browser()

        context: BrowserContext | None = None
        try:
            with sync_playwright() as p:
                context = _launch_persistent_context(p, self._on_log)

                if block_media:
                    def _route_handler(route: Route) -> None:
                        if route.request.resource_type in BLOCKED_RESOURCE_TYPES:
                            route.abort()
                        else:
                            route.continue_()

                    context.route("**/*", _route_handler)

                tabs: list[tuple[int, str, Page]] = []
                for idx, url in enumerate(urls):
                    if self._stop_event.is_set():
                        break
                    try:
                        page = context.pages[0] if (idx == 0 and context.pages) else context.new_page()
                        self._log(f"Mở tab nhóm {idx + 1}: {url}")
                        page.goto(url, wait_until="domcontentloaded", timeout=30000)
                        tabs.append((idx + 1, url, page))
                    except Exception as exc:
                        self._log(f"Lỗi mở tab nhóm {idx + 1} ({url}): {exc}")

                if not tabs:
                    self._log("Không mở được tab nhóm nào. Dừng lại.")
                    return

                cycle = 0
                while not self._stop_event.is_set():
                    cycle += 1
                    self._update_status(True, 0)
                    if cycle > 1:
                        self._on_log("")
                    self._log(f"--- Chu kỳ #{cycle}: Đang reload {len(tabs)} nhóm ---")

                    scan_order = list(range(len(tabs)))
                    if shuffle_groups and len(scan_order) > 1:
                        random.shuffle(scan_order)

                    for pos in scan_order:
                        if self._stop_event.is_set():
                            break
                        tab_idx, url, page = tabs[pos]
                        try:
                            if page.is_closed():
                                self._log(f"Tab #{tab_idx} đã bị đóng, đang mở lại...")
                                page = context.new_page()
                                page.goto(url, wait_until="domcontentloaded", timeout=30000)
                                tabs[pos] = (tab_idx, url, page)

                            self._scan_tab(
                                tab_index=tab_idx,
                                page=page,
                                group_url=url,
                                include_kw=include_kw,
                                exclude_kw=exclude_kw,
                                comment_template=comment_template,
                                dry_run=dry_run,
                                sound_enabled=sound_enabled,
                                stop_on_checkpoint=stop_on_checkpoint,
                                max_per_hour=max_per_hour,
                                comment_cooldown=comment_cooldown,
                                enable_telegram=enable_telegram,
                                telegram_token=telegram_token,
                                telegram_chat_id=telegram_chat_id,
                            )
                        except Exception as exc:
                            self._log(f"Lỗi ở tab #{tab_idx} ({url}): {exc}")

                    if self._stop_event.is_set():
                        break

                    jitter = random.choice([-1, 1]) * random.randint(2, 5)
                    wait_seconds = max(5, base_interval + jitter)
                    for remaining in range(wait_seconds, 0, -1):
                        if self._stop_event.is_set():
                            break
                        self._update_status(True, remaining)
                        if self._stop_event.wait(1.0):
                            break
        except Exception as exc:
            msg = str(exc)
            if "Opening in existing browser session" in msg or "already in use" in msg:
                self._log(
                    "Lỗi: Thư mục profile data/fb_profile đang bị chiếm bởi một cửa sổ Chrome/Chromium khác. "
                    "Hãy đóng cửa sổ trình duyệt đăng nhập (hoặc tắt tiến trình chrome.exe chạy nền dùng fb_profile) rồi bấm Bắt đầu lại."
                )
            else:
                self._log(f"Lỗi trình duyệt Playwright: {exc}")
        finally:
            if context is not None:
                try:
                    context.close()
                except Exception:
                    pass
            self._update_status(False, None)
            self._log("Đã dừng săn khách.")

    @staticmethod
    def _detect_safety_issue(page: Page) -> str | None:
        """Detect Facebook checkpoint, login wall, or temporary comment block."""
        try:
            url_lower = (page.url or "").lower()
            for marker in _CHECKPOINT_URL_MARKERS:
                if marker in url_lower:
                    return f"Facebook chuyển hướng tới trang bảo mật/đăng nhập ({marker})."

            if page.locator('input[name="email"][type="text"], input[name="pass"][type="password"]').count() > 0:
                return "Phiên đăng nhập Facebook đã hết hạn (hiện form đăng nhập)."

            body_text = (page.locator("body").inner_text(timeout=1200) or "")[:2000].lower()
            for marker in _BLOCK_TEXT_MARKERS:
                if marker in body_text:
                    return f"Phát hiện cảnh báo giới hạn từ Facebook: '{marker}'."
        except Exception:
            pass
        return None

    def _can_comment_now(self, max_per_hour: int) -> tuple[bool, str | None]:
        """Enforce sliding 1-hour comment quota to avoid Facebook spam detection."""
        if max_per_hour <= 0:
            return True, None
        now = time.monotonic()
        cutoff = now - 3600.0
        while self._comment_timestamps and self._comment_timestamps[0] < cutoff:
            self._comment_timestamps.popleft()
        if len(self._comment_timestamps) >= max_per_hour:
            return False, f"Đã đạt giới hạn {max_per_hour} cmt/giờ"
        return True, None

    @staticmethod
    def _dispatch_telegram_async(
        enabled: bool,
        token: str,
        chat_id: str,
        title: str,
        post_text: str,
        comment_text: str,
        post_url: str,
    ) -> None:
        """Send Telegram alert in a detached daemon thread so reload speed is unaffected."""
        if not enabled or not token or not chat_id:
            return
        msg = format_post_telegram_message(
            title=title,
            timestamp=_ts(),
            post_text=post_text,
            comment_text=comment_text,
            post_url=post_url,
        )
        threading.Thread(
            target=send_telegram_notify,
            args=(token, chat_id, msg),
            daemon=True,
        ).start()

    def _scan_tab(
        self,
        tab_index: int,
        page: Page,
        group_url: str,
        include_kw: list[str],
        exclude_kw: list[str],
        comment_template: str,
        dry_run: bool,
        sound_enabled: bool,
        stop_on_checkpoint: bool = True,
        max_per_hour: int = 15,
        comment_cooldown: int = 8,
        enable_telegram: bool = False,
        telegram_token: str = "",
        telegram_chat_id: str = "",
    ) -> None:
        t0 = time.perf_counter()
        page.reload(wait_until="domcontentloaded", timeout=25000)

        if stop_on_checkpoint:
            issue = self._detect_safety_issue(page)
            if issue:
                self._log(f"[DỪNG KHẨN CẤP] Tab #{tab_index}: {issue}")
                if sound_enabled:
                    play_notification_sound()
                self._dispatch_telegram_async(
                    enabled=enable_telegram,
                    token=telegram_token,
                    chat_id=telegram_chat_id,
                    title="ĐÃ BÌNH LUẬN SĂN KHÁCH",
                    post_text=post_body,
                    comment_text=cmt_text,
                    post_url=post_url,
                )
                if self._on_notify is not None:
                    self._on_notify("Cảnh báo an toàn Facebook", issue)
                self._stop_event.set()
                return

        try:
            page.wait_for_function(
                """() => {
                    const els = document.querySelectorAll(
                        'div[aria-posinset], div[role="article"], [aria-label*="Viết bình luận" i], [aria-label*="Write a comment" i]'
                    );
                    for (const el of els) {
                        if (el.innerText && el.innerText.trim().length > 10) return true;
                        if (el.hasAttribute('aria-label')) return true;
                    }
                    return false;
                }""",
                timeout=4500,
            )
        except Exception:
            pass
        page.evaluate(f"window.scrollBy(0, {random.randint(430, 580)})")
        if self._stop_event.wait(random.uniform(0.35, 0.55)):
            return
        page.evaluate(f"window.scrollBy(0, {random.randint(620, 780)})")
        if self._stop_event.wait(random.uniform(0.45, 0.7)):
            return

        candidates, diag = self._collect_post_candidates(page)
        elapsed = time.perf_counter() - t0
        self._log(
            f"Tab #{tab_index}: Reload xong ({elapsed:.2f}s), quét {len(candidates)} bài đầu. {diag}"
        )

        for art_idx, (article, text) in enumerate(candidates, start=1):
            if self._stop_event.is_set():
                return
            try:
                if is_sponsored_post(text):
                    continue

                href = None
                try:
                    link_loc = article.locator(
                        'a[href*="/posts/"], a[href*="/permalink/"], a[href*="story_fbid"], a[href*="pfbid"]'
                    ).first
                    if link_loc.count() > 0:
                        href = link_loc.get_attribute("href", timeout=1000)
                except Exception:
                    href = None

                msg_text = ""
                try:
                    msg_loc = article.locator(
                        'div[data-ad-preview="message"], div[data-ad-comet-preview="message"]'
                    ).first
                    if msg_loc.count() > 0:
                        msg_text = clean_post_text(msg_loc.inner_text(timeout=1000))
                except Exception:
                    msg_text = ""

                post_body = msg_text if len(msg_text) >= 5 else extract_post_body(text)
                if not post_body:
                    post_body = clean_post_text(text)

                post_url = urljoin("https://www.facebook.com", href) if href else (page.url or group_url)
                if "?" in post_url and "__cft__" in post_url:
                    post_url = post_url.split("?__cft__")[0].split("&__cft__")[0]

                post_id = build_post_id(href, post_body)
                fallback_id = build_post_id(None, post_body)
                snippet = post_body[:220]
                if self._storage.has_commented(post_id) or self._storage.has_commented(fallback_id):
                    self._log(f"  [Bỏ qua - đã cmt] Bài #{art_idx}: \"{snippet}...\"")
                    continue
                if dry_run and (post_id in self._dry_run_seen or fallback_id in self._dry_run_seen):
                    continue

                matched, keyword = match_post(post_body, include_kw, exclude_kw)
                if not matched:
                    self._log(f"  [Không khớp] Bài #{art_idx}: \"{snippet}...\"")
                    continue

                cmt_text = spin_text(comment_template, avoid=self._last_comment_text)

                if dry_run:
                    self._dry_run_seen.add(post_id)
                    self._dry_run_seen.add(fallback_id)
                    self._dispatch_telegram_async(
                        enabled=enable_telegram,
                        token=telegram_token,
                        chat_id=telegram_chat_id,
                        title="[DRY_RUN] KHỚP BÀI",
                        post_text=post_body,
                        comment_text=cmt_text,
                        post_url=post_url,
                    )
                    self._log(
                        f"[DRY_RUN] Khớp bài ({keyword}) [Tab #{tab_index} | Bài #{art_idx}]: "
                        f"\"{snippet}...\" | Sẽ cmt: \"{cmt_text}\""
                    )
                    continue

                allowed, reason = self._can_comment_now(max_per_hour)
                if not allowed:
                    self._log(f"[Anti-Spam] {reason}, bỏ qua bài #{art_idx} để bảo vệ tài khoản.")
                    continue

                if comment_cooldown > 0 and self._last_comment_at > 0:
                    target_gap = comment_cooldown + random.uniform(0.5, 4.0)
                    elapsed_since = time.monotonic() - self._last_comment_at
                    if elapsed_since < target_gap:
                        wait_left = target_gap - elapsed_since
                        self._log(
                            f"[Anti-Spam] Nghỉ {wait_left:.1f}s trước khi bình luận bài #{art_idx}..."
                        )
                        if self._stop_event.wait(wait_left):
                            return

                self._submit_comment(article, page, cmt_text)
                self._last_comment_at = time.monotonic()
                self._last_comment_text = cmt_text
                self._comment_timestamps.append(self._last_comment_at)
                self._storage.mark_commented(post_id, snippet)
                if fallback_id != post_id:
                    self._storage.mark_commented(fallback_id, snippet)
                self._session_commented += 1
                self._update_status(True, 0)
                if sound_enabled:
                    play_notification_sound()
                self._dispatch_telegram_async(
                    enabled=enable_telegram,
                    token=telegram_token,
                    chat_id=telegram_chat_id,
                    title="ĐÃ BÌNH LUẬN SĂN KHÁCH",
                    post_text=post_body,
                    comment_text=cmt_text,
                    post_url=post_url,
                )
                if self._on_notify is not None:
                    self._on_notify(
                        f"Đã bình luận ({keyword})",
                        f"Tab #{tab_index}: {snippet[:80]}\n→ {cmt_text}",
                    )
                self._log(
                    f"ĐÃ BÌNH LUẬN ({keyword}) [Tab #{tab_index} | {post_id}]: "
                    f"\"{snippet}...\" -> \"{cmt_text}\""
                )

                if stop_on_checkpoint:
                    issue = self._detect_safety_issue(page)
                    if issue:
                        self._log(f"[DỪNG KHẨN CẤP] Sau khi cmt: {issue}")
                        if self._on_notify is not None:
                            self._on_notify("Cảnh báo an toàn Facebook", issue)
                        self._stop_event.set()
                        return
            except Exception as exc:
                self._log(f"Lỗi xử lý bài #{art_idx} ở Tab #{tab_index}: {exc}")

    @staticmethod
    def _collect_post_candidates(page: Page, limit: int = 6) -> tuple[list[tuple[Any, str]], str]:
        """Tag and collect up to `limit` real top-level post cards across Groups & Profiles."""
        try:
            info = page.evaluate(
                """(limit) => {
                    document.querySelectorAll('[data-fbjh-post]').forEach(el => el.removeAttribute('data-fbjh-post'));
                    const root = document.querySelector('div[role="main"]') || document.body;
                    const candidates = new Set();

                    const posinsets = root.querySelectorAll('div[aria-posinset]');
                    const articles = root.querySelectorAll('div[role="article"]');

                    // 1. Standard feed items & top-level articles
                    posinsets.forEach(el => candidates.add(el));
                    articles.forEach(el => {
                        const label = (el.getAttribute('aria-label') || '').trim().toLowerCase();
                        if (/^(bình luận|comment|phản hồi|reply)/.test(label)) return;
                        if (el.parentElement && el.parentElement.closest('[role="article"]')) return;
                        candidates.add(el);
                    });

                    // 2. Walk up from comment boxes / Comment buttons / Share buttons
                    const triggers = root.querySelectorAll(
                        '[aria-label*="Viết bình luận" i], [aria-label*="Write a comment" i], ' +
                        'div[role="button"][aria-label="Bình luận"], div[role="button"][aria-label="Comment"], ' +
                        'div[role="button"][aria-label="Chia sẻ"], div[role="button"][aria-label="Share"], ' +
                        'div[role="textbox"][contenteditable="true"]'
                    );
                    triggers.forEach(trg => {
                        if (trg.closest('[role="dialog"]')) return;
                        let cur = trg.parentElement;
                        let best = null;
                        for (let depth = 0; depth < 14 && cur && cur !== root; depth++, cur = cur.parentElement) {
                            if (cur.getAttribute('role') === 'feed') break;
                            const pagelet = cur.getAttribute('data-pagelet') || '';
                            if (pagelet === 'ProfileTimeline' || pagelet === 'GroupFeed') break;

                            const commentInputs = cur.querySelectorAll(
                                '[aria-label*="Viết bình luận" i], [aria-label*="Write a comment" i]'
                            ).length;
                            const commentBtns = cur.querySelectorAll(
                                'div[role="button"][aria-label="Bình luận"], div[role="button"][aria-label="Comment"]'
                            ).length;
                            const shareBtns = cur.querySelectorAll(
                                'div[role="button"][aria-label*="Chia sẻ" i], div[role="button"][aria-label*="Share" i]'
                            ).length;
                            const msgBlocks = cur.querySelectorAll(
                                '[data-ad-preview="message"], [data-ad-comet-preview="message"]'
                            ).length;

                            if (commentInputs > 1 || commentBtns > 1 || shareBtns > 1 || msgBlocks > 1) break;

                            const txt = (cur.innerText || '').trim();
                            if (txt.length < 15) continue;

                            const hasPostSignal = cur.querySelector(
                                '[aria-label="Thích"], [aria-label="Like"], ' +
                                '[aria-label*="Chia sẻ" i], [aria-label*="Share" i], ' +
                                '[data-ad-preview="message"], [data-ad-comet-preview="message"], ' +
                                'a[href*="/posts/"], a[href*="/permalink/"], a[href*="pfbid"]'
                            );
                            if (hasPostSignal) {
                                best = cur;
                            }
                            if (cur.hasAttribute('aria-posinset')) {
                                best = cur;
                                break;
                            }
                        }
                        if (best) candidates.add(best);
                    });

                    // 3. Keep visible, non-empty post cards that actually contain a comment trigger/box or post message
                    const list = Array.from(candidates).filter(el => {
                        if (!el.isConnected) return false;
                        const rect = el.getBoundingClientRect();
                        if (rect.width === 0 || rect.height === 0) return false;
                        const txt = (el.innerText || '').replace(/(?:\\bFacebook\\b[\\s·•|]*){2,}/gi, ' ').trim();
                        if (txt.length < 10) return false;
                        const hasFooter = el.querySelector(
                            '[aria-label*="Viết bình luận" i], [aria-label*="Write a comment" i], ' +
                            'div[role="button"][aria-label="Bình luận"], div[role="button"][aria-label="Comment"], ' +
                            'div[role="textbox"][contenteditable="true"], ' +
                            'div[role="button"][aria-label*="Chia sẻ" i], div[role="button"][aria-label*="Share" i]'
                        );
                        return Boolean(hasFooter);
                    });

                    // 4. Remove inner duplicates when an outer single-post card wraps them
                    const finalPosts = list.filter(el => !list.some(other => other !== el && other.contains(el)));
                    finalPosts.sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);

                    const picked = finalPosts.slice(0, limit);
                    picked.forEach((el, idx) => el.setAttribute('data-fbjh-post', String(idx)));
                    return {
                        picked: picked.length,
                        posinsets: posinsets.length,
                        articles: articles.length,
                        triggers: triggers.length,
                        filtered: list.length,
                        finalCount: finalPosts.length
                    };
                }""",
                limit,
            )
        except Exception as exc:
            return [], f"(DOM err: {exc})"

        count = int((info or {}).get("picked", 0))
        diag = (
            f"[posinset={info.get('posinsets', 0)}, article={info.get('articles', 0)}, "
            f"trigger={info.get('triggers', 0)}, post={info.get('finalCount', 0)}]"
        )

        results: list[tuple[Any, str]] = []
        for idx in range(count):
            loc = page.locator(f'[data-fbjh-post="{idx}"]').first
            try:
                raw_text = loc.inner_text(timeout=2000).strip()
                if raw_text:
                    results.append((loc, raw_text))
            except Exception:
                continue
        return results, diag

    @staticmethod
    def _find_comment_textbox(scope: Any) -> Any | None:
        """Find a visible contenteditable comment input inside `scope`."""
        selectors = (
            'div[role="textbox"][contenteditable="true"]',
            'div[contenteditable="true"][aria-label*="bình luận" i]',
            'div[contenteditable="true"][aria-label*="comment" i]',
            'form div[contenteditable="true"]',
            'div[contenteditable="true"]',
        )
        for sel in selectors:
            loc = scope.locator(sel)
            try:
                count = loc.count()
            except Exception:
                continue
            for i in range(min(count, 4)):
                cand = loc.nth(i)
                try:
                    if cand.is_visible():
                        return cand
                except Exception:
                    continue
        return None

    @classmethod
    def _submit_comment(cls, article: Any, page: Page, cmt_text: str) -> None:
        try:
            article.scroll_into_view_if_needed(timeout=2500)
            page.wait_for_timeout(200)
        except Exception:
            pass

        # Check the post container itself, plus up to 2 ancestor levels ONLY if
        # `article` is not already an `aria-posinset` feed card and the ancestor
        # does not wrap multiple posts.
        scopes = [article]
        try:
            is_feed_card = article.get_attribute("aria-posinset", timeout=300) is not None
        except Exception:
            is_feed_card = False

        if not is_feed_card:
            try:
                cur = article
                for _ in range(2):
                    parent = cur.locator("xpath=..")
                    if parent.count() == 0:
                        break
                    if parent.locator("div[aria-posinset]").count() > 1:
                        break
                    if (
                        parent.locator(
                            'div[role="article"]:not([role="article"] [role="article"])'
                        ).count()
                        > 1
                    ):
                        break
                    scopes.append(parent)
                    cur = parent
            except Exception:
                pass

        textbox = None
        for scope in scopes:
            textbox = cls._find_comment_textbox(scope)
            if textbox is not None:
                break

        if textbox is None:
            trigger_selectors = (
                '[aria-label*="Viết bình luận" i]',
                '[aria-label*="Write a comment" i]',
                'div[role="button"]:has-text("Viết bình luận")',
                'div[role="button"]:has-text("Write a comment")',
                'text="Viết bình luận..."',
                'text="Write a comment..."',
                'div[role="button"]:has-text("Bình luận")',
                'div[role="button"]:has-text("Comment")',
                '[aria-label="Bình luận"]',
                '[aria-label="Comment"]',
            )
            clicked = False
            for scope in scopes:
                for sel in trigger_selectors:
                    btn = scope.locator(sel).first
                    try:
                        if btn.count() > 0 and btn.is_visible():
                            btn.scroll_into_view_if_needed(timeout=2500)
                            btn.click(timeout=2500)
                            page.wait_for_timeout(450)
                            clicked = True
                            break
                    except Exception:
                        continue
                if clicked:
                    break

            for scope in scopes:
                textbox = cls._find_comment_textbox(scope)
                if textbox is not None:
                    break

        if textbox is not None:
            textbox.scroll_into_view_if_needed(timeout=3000)
            page.wait_for_timeout(random.randint(150, 350))
            textbox.click(timeout=3000)
            page.wait_for_timeout(random.randint(150, 300))
        elif page.locator('div[contenteditable="true"]:focus').count() == 0:
            raise RuntimeError("Bài viết khóa bình luận hoặc không tìm thấy ô nhập.")

        page.keyboard.insert_text(cmt_text)
        page.wait_for_timeout(random.randint(250, 500))
        page.keyboard.press("Enter")
        page.wait_for_timeout(random.randint(450, 700))
