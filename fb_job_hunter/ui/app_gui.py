"""CustomTkinter modern light-mode card GUI for FB Job Hunter."""

from __future__ import annotations

import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from typing import Any

import customtkinter as ctk

from core.hunter import JobHunter, close_login_browser, open_login_browser
from core.matcher import spin_text
from core.notifier import send_telegram_notify
from core.sheets import fetch_group_urls_from_sheet
from core.storage import Storage

ctk.set_appearance_mode("light")
ctk.set_default_color_theme("blue")

BG_COLOR = "#F1F5F9"
CARD_BG = "#FFFFFF"
CARD_BORDER = "#E2E8F0"
TEXT_PRIMARY = "#0F172A"
TEXT_SECONDARY = "#64748B"
INPUT_BG = "#FFFFFF"
INPUT_BORDER = "#CBD5E1"


class AppGUI(ctk.CTk):
    """Two-column light-mode card layout with a compact real-time log panel."""

    def __init__(self) -> None:
        super().__init__()
        self.title("FB Job Hunter - Săn khách ")
        self.geometry("1180x760")
        self.minsize(980, 660)
        self.configure(fg_color=BG_COLOR)
        self._apply_window_icon()

        self._closing = False
        self._storage = Storage()
        self._hunter = JobHunter(
            storage=self._storage,
            on_log=self._schedule_log,
            on_status=self._schedule_status,
            on_notify=self._schedule_toast,
        )

        self._build_layout()
        self._load_config_into_ui()
        self._update_group_count()
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _apply_window_icon(self) -> None:
        """Load ui/icon/icon.png as the desktop window & taskbar icon."""
        base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
        icon_png = base / "ui" / "icon" / "icon.png"
        icon_ico = base / "ui" / "icon" / "icon.ico"
        try:
            if icon_png.exists():
                self._icon_img = tk.PhotoImage(file=str(icon_png))
                self.iconphoto(True, self._icon_img)
            if sys.platform.startswith("win") and icon_ico.exists():
                self.iconbitmap(default=str(icon_ico))
        except Exception:
            pass

    def _make_card(self, parent: Any) -> ctk.CTkFrame:
        return ctk.CTkFrame(
            parent,
            fg_color=CARD_BG,
            corner_radius=12,
            border_width=1,
            border_color=CARD_BORDER,
        )

    def _build_layout(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # ── Top Header Bar ─────────────────────────────────────────────
        header = self._make_card(self)
        header.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 10))
        header.grid_columnconfigure(1, weight=1)

        title_wrap = ctk.CTkFrame(header, fg_color="transparent")
        title_wrap.grid(row=0, column=0, sticky="w", padx=18, pady=12)

        ctk.CTkLabel(
            title_wrap,
            text="FB Job Hunter",
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=18, weight="bold"),
        ).pack(side="left")

        ctk.CTkLabel(
            title_wrap,
            text="  ·  Tìm kiếm bài viết và tự động bình luận",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=13),
        ).pack(side="left")

        self.status_badge = ctk.CTkLabel(
            header,
            text="  Sẵn sàng  ",
            text_color="#15803D",
            fg_color="#DCFCE7",
            corner_radius=12,
            height=26,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self.status_badge.grid(row=0, column=2, sticky="e", padx=18, pady=12)

        # ── Main 2-Column Body (62% Left / 38% Right) ──────────────────
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 6))
        body.grid_columnconfigure(0, weight=62)
        body.grid_columnconfigure(1, weight=38)
        body.grid_rowconfigure(0, weight=1)

        ctk.CTkLabel(
            self,
            text="Creative Solutions by N.T",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(family="Segoe UI", size=11),
        ).grid(row=2, column=0, padx=10, pady=(0, 8))

        # Left Column
        left_col = ctk.CTkFrame(body, fg_color="transparent")
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        left_col.grid_columnconfigure(0, weight=1)
        left_col.grid_rowconfigure(0, weight=5)
        left_col.grid_rowconfigure(1, weight=4)
        left_col.grid_rowconfigure(2, weight=0)
        left_col.grid_rowconfigure(3, weight=0)

        # Card L1: Group URLs + Google Sheet
        card_urls = self._make_card(left_col)
        card_urls.grid(row=0, column=0, sticky="nsew", pady=(0, 10))
        card_urls.grid_columnconfigure(0, weight=1)
        card_urls.grid_rowconfigure(2, weight=1)

        urls_hdr = ctk.CTkFrame(card_urls, fg_color="transparent")
        urls_hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        urls_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            urls_hdr,
            text="Danh sách Link Group (mỗi dòng 1 URL)",
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        self.group_count_badge = ctk.CTkLabel(
            urls_hdr,
            text="  0 group  ",
            text_color="#1D4ED8",
            fg_color="#DBEAFE",
            corner_radius=10,
            height=24,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self.group_count_badge.grid(row=0, column=1, padx=(0, 8))

        ctk.CTkButton(
            urls_hdr,
            text="Xóa trùng lặp",
            width=96,
            height=26,
            fg_color="#FFFFFF",
            hover_color="#F1F5F9",
            text_color=TEXT_PRIMARY,
            border_width=1,
            border_color=INPUT_BORDER,
            font=ctk.CTkFont(size=12),
            command=self._dedupe_urls,
        ).grid(row=0, column=2)

        sheet_row = ctk.CTkFrame(card_urls, fg_color="transparent")
        sheet_row.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        sheet_row.grid_columnconfigure(0, weight=1)

        self.sheet_entry = ctk.CTkEntry(
            sheet_row,
            height=30,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
            placeholder_text="Dán link Google Sheet (chế độ Ai có liên kết đều xem được)...",
        )
        self.sheet_entry.grid(row=0, column=0, sticky="ew", padx=(0, 6))

        self.sheet_col_entry = ctk.CTkEntry(
            sheet_row,
            width=52,
            height=30,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
            placeholder_text="Cột",
        )
        self.sheet_col_entry.grid(row=0, column=1, padx=(0, 6))

        self.load_sheet_btn = ctk.CTkButton(
            sheet_row,
            text="Tải từ Sheet",
            width=96,
            height=30,
            fg_color="#0EA5E9",
            hover_color="#0284C7",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._handle_load_sheet,
        )
        self.load_sheet_btn.grid(row=0, column=2)

        self.urls_box = ctk.CTkTextbox(
            card_urls,
            fg_color=INPUT_BG,
            border_width=1,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=12),
        )
        self.urls_box.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 14))
        self.urls_box.bind("<KeyRelease>", lambda _e: self._update_group_count())

        # Card L2: Comment Template
        card_cmt = self._make_card(left_col)
        card_cmt.grid(row=1, column=0, sticky="nsew", pady=(0, 10))
        card_cmt.grid_columnconfigure(0, weight=1)
        card_cmt.grid_rowconfigure(1, weight=1)

        cmt_hdr = ctk.CTkFrame(card_cmt, fg_color="transparent")
        cmt_hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 8))
        cmt_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            cmt_hdr,
            text="Mẫu bình luận (hỗ trợ đổi content random)",
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            cmt_hdr,
            text="Hướng dẫn Spin",
            width=116,
            height=28,
            fg_color="#FFFFFF",
            hover_color="#F1F5F9",
            text_color=TEXT_PRIMARY,
            border_width=1,
            border_color=INPUT_BORDER,
            font=ctk.CTkFont(size=12),
            command=self._show_spin_guide,
        ).grid(row=0, column=1, padx=(0, 6))

        ctk.CTkButton(
            cmt_hdr,
            text="Xem thử bản Spin",
            width=126,
            height=28,
            fg_color="#0F766E",
            hover_color="#0D9488",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._preview_spin,
        ).grid(row=0, column=2)

        self.comment_box = ctk.CTkTextbox(
            card_cmt,
            height=96,
            fg_color=INPUT_BG,
            border_width=1,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=13),
        )
        self.comment_box.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))

        # Card L3: Keywords (Include / Exclude)
        card_kw = self._make_card(left_col)
        card_kw.grid(row=2, column=0, sticky="nsew", pady=(0, 10))
        card_kw.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(
            card_kw,
            text="Bộ lọc từ khóa (cách nhau bằng dấu phẩy)",
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, columnspan=2, sticky="w", padx=16, pady=(10, 6))

        ctk.CTkLabel(
            card_kw,
            text="Include (tìm):",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=1, column=0, sticky="w", padx=(16, 10), pady=(0, 6))
        self.include_entry = ctk.CTkEntry(
            card_kw,
            height=30,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
            placeholder_text="tìm thợ, cần thợ, cần quay, cần chụp, book thợ...",
        )
        self.include_entry.grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=(0, 6))

        ctk.CTkLabel(
            card_kw,
            text="Exclude (bỏ):",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=2, column=0, sticky="w", padx=(16, 10), pady=(0, 10))
        self.exclude_entry = ctk.CTkEntry(
            card_kw,
            height=30,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
            placeholder_text="nhận quay, nhận chụp, cho thuê, thanh lý...",
        )
        self.exclude_entry.grid(row=2, column=1, sticky="ew", padx=(0, 16), pady=(0, 10))

        # Card L4: Telegram Notification
        card_tg = self._make_card(left_col)
        card_tg.grid(row=3, column=0, sticky="ew")
        card_tg.grid_columnconfigure(1, weight=1)

        tg_hdr = ctk.CTkFrame(card_tg, fg_color="transparent")
        tg_hdr.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(10, 6))
        tg_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            tg_hdr,
            text="Thông báo Telegram",
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        self.telegram_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            tg_hdr,
            text="Bật thông báo Telegram",
            variable=self.telegram_var,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=12),
        ).grid(row=0, column=1, padx=(0, 10))

        self.test_tg_btn = ctk.CTkButton(
            tg_hdr,
            text="Test gửi thử",
            width=96,
            height=26,
            fg_color="#0EA5E9",
            hover_color="#0284C7",
            font=ctk.CTkFont(size=12, weight="bold"),
            command=self._handle_test_telegram,
        )
        self.test_tg_btn.grid(row=0, column=2)

        ctk.CTkLabel(
            card_tg,
            text="Bot Token:",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=1, column=0, sticky="w", padx=(16, 10), pady=(0, 6))
        self.tg_token_entry = ctk.CTkEntry(
            card_tg,
            height=28,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
            placeholder_text="Telegram Bot Token...",
        )
        self.tg_token_entry.grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=(0, 6))

        ctk.CTkLabel(
            card_tg,
            text="Chat ID:",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=2, column=0, sticky="w", padx=(16, 10), pady=(0, 10))
        self.tg_chat_entry = ctk.CTkEntry(
            card_tg,
            height=28,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
            placeholder_text="Telegram Chat ID...",
        )
        self.tg_chat_entry.grid(row=2, column=1, sticky="ew", padx=(0, 16), pady=(0, 10))

        # ── Right Column (Compact) ─────────────────────────────────────
        right_col = ctk.CTkFrame(body, fg_color="transparent")
        right_col.grid(row=0, column=1, sticky="nsew", padx=(8, 0))
        right_col.grid_columnconfigure(0, weight=1)
        right_col.grid_rowconfigure(2, weight=1)

        # Card R1: Safety & Speed Options
        card_opts = self._make_card(right_col)
        card_opts.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        card_opts.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            card_opts,
            text="Cấu hình Tốc độ & An toàn",
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, sticky="w", padx=16, pady=(12, 8))

        self.block_media_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            card_opts,
            text="Chặn ảnh/video (Tăng tốc độ load)",
            variable=self.block_media_var,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=12),
        ).grid(row=1, column=0, sticky="w", padx=16, pady=(0, 6))

        self.sound_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            card_opts,
            text="Âm thanh & popup báo khi cmt",
            variable=self.sound_var,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=12),
        ).grid(row=2, column=0, sticky="w", padx=16, pady=(0, 6))

        self.dry_run_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            card_opts,
            text="Chế độ chạy thử (DRY_RUN - không cmt thật)",
            variable=self.dry_run_var,
            text_color="#B45309",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=3, column=0, sticky="w", padx=16, pady=(0, 6))

        self.shuffle_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            card_opts,
            text="Xáo trộn thứ tự quét nhóm (né spam)",
            variable=self.shuffle_var,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=12),
        ).grid(row=4, column=0, sticky="w", padx=16, pady=(0, 6))

        self.checkpoint_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            card_opts,
            text="Dừng khẩn cấp nếu gặp Checkpoint / Hạn chế",
            variable=self.checkpoint_var,
            text_color="#DC2626",
            font=ctk.CTkFont(size=12, weight="bold"),
        ).grid(row=5, column=0, sticky="w", padx=16, pady=(0, 8))

        int_row = ctk.CTkFrame(card_opts, fg_color="transparent")
        int_row.grid(row=6, column=0, sticky="ew", padx=16, pady=(0, 6))

        ctk.CTkLabel(
            int_row,
            text="Chu kỳ reload (s):",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=12),
        ).pack(side="left", padx=(0, 6))

        self.interval_entry = ctk.CTkEntry(
            int_row,
            width=52,
            height=28,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
        )
        self.interval_entry.pack(side="left", padx=(0, 6))

        ctk.CTkLabel(
            int_row,
            text="(±2–5s)",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=11),
        ).pack(side="left")

        spam_row1 = ctk.CTkFrame(card_opts, fg_color="transparent")
        spam_row1.grid(row=7, column=0, sticky="ew", padx=16, pady=(0, 6))

        ctk.CTkLabel(
            spam_row1,
            text="Giới hạn cmt / 1 giờ:",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=12),
        ).pack(side="left", padx=(0, 6))

        self.max_hour_entry = ctk.CTkEntry(
            spam_row1,
            width=48,
            height=28,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
        )
        self.max_hour_entry.pack(side="left", padx=(0, 6))

        ctk.CTkLabel(
            spam_row1,
            text="(0 = không giới hạn)",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=11),
        ).pack(side="left")

        spam_row2 = ctk.CTkFrame(card_opts, fg_color="transparent")
        spam_row2.grid(row=8, column=0, sticky="ew", padx=16, pady=(0, 12))

        ctk.CTkLabel(
            spam_row2,
            text="Chờ giữa 2 lần cmt:",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=12),
        ).pack(side="left", padx=(0, 6))

        self.cooldown_entry = ctk.CTkEntry(
            spam_row2,
            width=48,
            height=28,
            fg_color=INPUT_BG,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
        )
        self.cooldown_entry.pack(side="left", padx=(0, 6))

        ctk.CTkLabel(
            spam_row2,
            text="giây",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=11),
        ).pack(side="left")

        # Card R2: Controls
        card_ctrl = self._make_card(right_col)
        card_ctrl.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        card_ctrl.grid_columnconfigure((0, 1), weight=1)

        self.login_btn = ctk.CTkButton(
            card_ctrl,
            text="Mở trình duyệt / Đăng nhập Facebook",
            height=34,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._handle_login,
        )
        self.login_btn.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(14, 8))

        self.start_btn = ctk.CTkButton(
            card_ctrl,
            text="Bắt đầu săn khách",
            height=38,
            fg_color="#16A34A",
            hover_color="#15803D",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._handle_start,
        )
        self.start_btn.grid(row=1, column=0, sticky="ew", padx=(16, 5), pady=(0, 8))

        self.stop_btn = ctk.CTkButton(
            card_ctrl,
            text="Dừng lại",
            height=38,
            fg_color="#DC2626",
            hover_color="#B91C1C",
            font=ctk.CTkFont(size=13, weight="bold"),
            state="disabled",
            command=self._handle_stop,
        )
        self.stop_btn.grid(row=1, column=1, sticky="ew", padx=(5, 16), pady=(0, 8))

        sec_row = ctk.CTkFrame(card_ctrl, fg_color="transparent")
        sec_row.grid(row=2, column=0, columnspan=2, sticky="ew", padx=16, pady=(0, 8))
        sec_row.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkButton(
            sec_row,
            text="Lưu cấu hình",
            height=28,
            fg_color="#FFFFFF",
            hover_color="#F1F5F9",
            text_color=TEXT_PRIMARY,
            border_width=1,
            border_color=INPUT_BORDER,
            font=ctk.CTkFont(size=12),
            command=self._handle_save,
        ).grid(row=0, column=0, sticky="ew", padx=(0, 5))

        ctk.CTkButton(
            sec_row,
            text="Xóa lịch sử cmt",
            height=28,
            fg_color="#FEF2F2",
            hover_color="#FEE2E2",
            text_color="#DC2626",
            border_width=1,
            border_color="#FECACA",
            font=ctk.CTkFont(size=12),
            command=self._clear_comment_history,
        ).grid(row=0, column=1, sticky="ew", padx=(5, 0))

        stat_row = ctk.CTkFrame(card_ctrl, fg_color="transparent")
        stat_row.grid(row=3, column=0, columnspan=2, sticky="ew", padx=16, pady=(2, 12))
        stat_row.grid_columnconfigure((0, 1), weight=1)

        self.countdown_label = ctk.CTkLabel(
            stat_row,
            text="Reload sau: --s",
            text_color=TEXT_SECONDARY,
            font=ctk.CTkFont(size=12),
        )
        self.countdown_label.grid(row=0, column=0, sticky="w")

        self.count_label = ctk.CTkLabel(
            stat_row,
            text=f"Đã cmt: 0 (Tổng: {self._storage.get_commented_count()})",
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self.count_label.grid(row=0, column=1, sticky="e")

        # Card R3: Compact Real-time Log
        card_log = self._make_card(right_col)
        card_log.grid(row=2, column=0, sticky="nsew")
        card_log.grid_columnconfigure(0, weight=1)
        card_log.grid_rowconfigure(1, weight=1)

        log_hdr = ctk.CTkFrame(card_log, fg_color="transparent")
        log_hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(10, 6))
        log_hdr.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            log_hdr,
            text="Nhật ký hoạt động (Real-time)",
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, sticky="w")

        ctk.CTkButton(
            log_hdr,
            text="Xóa log",
            width=72,
            height=26,
            fg_color="#FFFFFF",
            hover_color="#F1F5F9",
            text_color=TEXT_PRIMARY,
            border_width=1,
            border_color=INPUT_BORDER,
            font=ctk.CTkFont(size=12),
            command=self._clear_log,
        ).grid(row=0, column=1, sticky="e")

        self.log_box = ctk.CTkTextbox(
            card_log,
            wrap="word",
            fg_color="#F8FAFC",
            border_width=1,
            border_color=INPUT_BORDER,
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(family="Consolas", size=11),
            state="disabled",
        )
        self.log_box.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))

    def _update_group_count(self) -> None:
        lines = [
            ln.strip()
            for ln in self.urls_box.get("1.0", "end").splitlines()
            if ln.strip()
        ]
        self.group_count_badge.configure(text=f"  {len(lines)} group  ")

    def _dedupe_urls(self) -> None:
        seen: set[str] = set()
        unique: list[str] = []
        for ln in self.urls_box.get("1.0", "end").splitlines():
            clean = ln.strip()
            if clean and clean not in seen:
                seen.add(clean)
                unique.append(clean)
        self.urls_box.delete("1.0", "end")
        self.urls_box.insert("1.0", "\n".join(unique))
        self._update_group_count()
        self._append_log(
            f"[{datetime.now().strftime('%H:%M:%S')}] Đã lọc trùng lặp, còn {len(unique)} link nhóm."
        )

    def _preview_spin(self) -> None:
        tpl = self.comment_box.get("1.0", "end").strip()
        if not tpl:
            self._append_log(
                f"[{datetime.now().strftime('%H:%M:%S')}] Chưa có mẫu bình luận để xem thử."
            )
            return
        self._append_log(
            f"[{datetime.now().strftime('%H:%M:%S')}] [Spin thử] {spin_text(tpl)}"
        )

    def _show_spin_guide(self) -> None:
        """Open a popup dialog explaining how to write Spin Text {A|B|C}."""
        win = ctk.CTkToplevel(self)
        win.title("Hướng dẫn sử dụng Spin Text")
        win.geometry("540x430")
        win.resizable(False, False)
        win.configure(fg_color=BG_COLOR)
        win.transient(self)
        win.grab_set()

        card = self._make_card(win)
        card.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(
            card,
            text="Hướng dẫn viết Spin Text {A|B|C}",
            text_color=TEXT_PRIMARY,
            font=ctk.CTkFont(size=16, weight="bold"),
            anchor="w",
        ).pack(fill="x", padx=18, pady=(16, 8))

        guide_text = (
            "1. Cú pháp cơ bản:\n"
            "   Đặt các phương án trong cặp ngoặc nhọn { } và ngăn cách bằng dấu |\n"
            "   Mỗi lần bình luận, tool sẽ chọn ngẫu nhiên 1 phương án để tránh trùng lặp.\n\n"
            "2. Ví dụ thực tế:\n"
            "   {Em|Bên em|Team em} nhận {quay|chụp|quay chụp} ạ, {anh/chị|bạn} check inbox nhé!\n\n"
            "   → Kết quả có thể ra:\n"
            "   • Em nhận chụp ạ, anh/chị check inbox nhé!\n"
            "   • Team em nhận quay chụp ạ, bạn check inbox nhé!\n\n"
            "3. Mẹo dùng hiệu quả:\n"
            "   • Nên có 3–4 cụm {A|B|C} trong một câu để tạo hàng chục biến thể khác nhau.\n"
            "   • Bấm nút \"Xem thử bản Spin\" để kiểm tra kết quả hiển thị trong Nhật ký."
        )

        ctk.CTkLabel(
            card,
            text=guide_text,
            text_color=TEXT_PRIMARY,
            justify="left",
            wraplength=472,
            font=ctk.CTkFont(size=13),
            anchor="nw",
        ).pack(fill="both", expand=True, padx=18, pady=(0, 12))

        ctk.CTkButton(
            card,
            text="Đã hiểu",
            width=110,
            height=32,
            fg_color="#2563EB",
            hover_color="#1D4ED8",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=win.destroy,
        ).pack(pady=(0, 16))

    def _load_config_into_ui(self) -> None:
        cfg = self._storage.load_config()
        self.sheet_entry.delete(0, "end")
        self.sheet_entry.insert(0, str(cfg.get("sheet_url", "")))

        self.sheet_col_entry.delete(0, "end")
        self.sheet_col_entry.insert(0, str(cfg.get("sheet_column", "")))

        self.urls_box.delete("1.0", "end")
        self.urls_box.insert("1.0", str(cfg.get("group_urls", "")))

        self.include_entry.delete(0, "end")
        self.include_entry.insert(0, str(cfg.get("include_keywords", "")))

        self.exclude_entry.delete(0, "end")
        self.exclude_entry.insert(0, str(cfg.get("exclude_keywords", "")))

        self.comment_box.delete("1.0", "end")
        self.comment_box.insert("1.0", str(cfg.get("comment_template", "")))

        self.interval_entry.delete(0, "end")
        self.interval_entry.insert(0, str(cfg.get("reload_interval", 25)))

        self.max_hour_entry.delete(0, "end")
        self.max_hour_entry.insert(0, str(cfg.get("max_comments_per_hour", 15)))

        self.cooldown_entry.delete(0, "end")
        self.cooldown_entry.insert(0, str(cfg.get("comment_cooldown", 8)))

        self.block_media_var.set(bool(cfg.get("block_media", True)))
        self.dry_run_var.set(bool(cfg.get("dry_run", True)))
        self.sound_var.set(bool(cfg.get("sound_enabled", True)))
        self.shuffle_var.set(bool(cfg.get("shuffle_groups", True)))
        self.checkpoint_var.set(bool(cfg.get("stop_on_checkpoint", True)))
        self.telegram_var.set(bool(cfg.get("enable_telegram", True)))

        self.tg_token_entry.delete(0, "end")
        self.tg_token_entry.insert(0, str(cfg.get("telegram_token", "")))

        self.tg_chat_entry.delete(0, "end")
        self.tg_chat_entry.insert(0, str(cfg.get("telegram_chat_id", "")))
        self._update_group_count()
        self._append_log(
            f"[{datetime.now().strftime('%H:%M:%S')}] Đã tải cấu hình từ data/config.json."
        )

    @staticmethod
    def _parse_int_field(entry: ctk.CTkEntry, default: int, minimum: int) -> int:
        raw = entry.get().strip()
        try:
            val = max(minimum, int(raw))
        except ValueError:
            val = default
            entry.delete(0, "end")
            entry.insert(0, str(default))
        return val

    def _collect_config_from_ui(self) -> dict[str, Any]:
        interval = self._parse_int_field(self.interval_entry, default=25, minimum=10)
        max_per_hour = self._parse_int_field(self.max_hour_entry, default=15, minimum=0)
        cooldown = self._parse_int_field(self.cooldown_entry, default=8, minimum=0)

        return {
            "sheet_url": self.sheet_entry.get().strip(),
            "sheet_column": self.sheet_col_entry.get().strip(),
            "group_urls": self.urls_box.get("1.0", "end").strip(),
            "include_keywords": self.include_entry.get().strip(),
            "exclude_keywords": self.exclude_entry.get().strip(),
            "comment_template": self.comment_box.get("1.0", "end").strip(),
            "reload_interval": interval,
            "max_comments_per_hour": max_per_hour,
            "comment_cooldown": cooldown,
            "block_media": bool(self.block_media_var.get()),
            "dry_run": bool(self.dry_run_var.get()),
            "sound_enabled": bool(self.sound_var.get()),
            "shuffle_groups": bool(self.shuffle_var.get()),
            "stop_on_checkpoint": bool(self.checkpoint_var.get()),
            "enable_telegram": bool(self.telegram_var.get()),
            "telegram_token": self.tg_token_entry.get().strip(),
            "telegram_chat_id": self.tg_chat_entry.get().strip(),
        }

    def _handle_test_telegram(self) -> None:
        token = self.tg_token_entry.get().strip()
        chat_id = self.tg_chat_entry.get().strip()
        if not token or not chat_id:
            self._append_log(
                f"[{datetime.now().strftime('%H:%M:%S')}] Vui lòng nhập đầy đủ Bot Token và Chat ID trước khi test."
            )
            return

        self.test_tg_btn.configure(state="disabled", text="Đang gửi...")
        self._append_log(
            f"[{datetime.now().strftime('%H:%M:%S')}] Đang gửi tin nhắn test tới Telegram Bot..."
        )

        def _worker() -> None:
            ok = send_telegram_notify(
                token,
                chat_id,
                "✅ Kết nối thông báo FB Job Hunter thành công!",
            )
            self._safe_after(self._on_telegram_tested, ok)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_telegram_tested(self, ok: bool) -> None:
        self.test_tg_btn.configure(state="normal", text="Test gửi thử")
        ts = datetime.now().strftime("%H:%M:%S")
        if ok:
            self._storage.save_config(self._collect_config_from_ui())
            self._append_log(f"[{ts}] [Telegram] Gửi thử thành công! Kiểm tra tin nhắn trên Telegram.")
        else:
            self._append_log(
                f"[{ts}] [Telegram] Gửi thử thất bại (kiểm tra lại Bot Token, Chat ID hoặc đã bấm /start với bot chưa)."
            )

    def _handle_load_sheet(self) -> None:
        sheet_url = self.sheet_entry.get().strip()
        column = self.sheet_col_entry.get().strip()
        if not sheet_url:
            self._append_log(
                f"[{datetime.now().strftime('%H:%M:%S')}] Vui lòng dán link Google Sheet trước khi tải."
            )
            return

        self.load_sheet_btn.configure(state="disabled", text="Đang tải...")
        self._append_log(
            f"[{datetime.now().strftime('%H:%M:%S')}] Đang tải danh sách URL nhóm từ Google Sheet..."
        )

        def _worker() -> None:
            try:
                urls = fetch_group_urls_from_sheet(sheet_url, column=column)
                self.after(0, self._on_sheet_loaded, urls, None)
            except Exception as exc:
                self.after(0, self._on_sheet_loaded, [], str(exc))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_sheet_loaded(self, urls: list[str], error: str | None) -> None:
        self.load_sheet_btn.configure(state="normal", text="Tải từ Sheet")
        ts = datetime.now().strftime("%H:%M:%S")
        if error:
            self._append_log(f"[{ts}] Lỗi tải Google Sheet: {error}")
            return
        if not urls:
            self._append_log(
                f"[{ts}] Không tìm thấy link facebook.com nào trong Google Sheet (kiểm tra lại cột/nội dung)."
            )
            return

        self.urls_box.delete("1.0", "end")
        self.urls_box.insert("1.0", "\n".join(urls))
        self._update_group_count()
        self._storage.save_config(self._collect_config_from_ui())
        self._append_log(
            f"[{ts}] Đã tải {len(urls)} link nhóm từ Google Sheet và lưu vào config.json."
        )

    def _handle_login(self) -> None:
        open_login_browser(self._schedule_log)

    def _handle_save(self) -> None:
        cfg = self._collect_config_from_ui()
        self._storage.save_config(cfg)
        self._update_group_count()
        self._append_log(
            f"[{datetime.now().strftime('%H:%M:%S')}] Đã lưu cấu hình vào data/config.json."
        )

    def _handle_start(self) -> None:
        cfg = self._collect_config_from_ui()
        self._storage.save_config(cfg)
        self._update_group_count()
        if self._hunter.start(cfg):
            self.start_btn.configure(state="disabled")
            self.stop_btn.configure(state="normal")
            self.login_btn.configure(state="disabled")

    def _handle_stop(self) -> None:
        self._hunter.stop()
        self.stop_btn.configure(state="disabled")

    def _clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def _clear_comment_history(self) -> None:
        self._storage.clear_commented()
        self.count_label.configure(text="Đã cmt: 0 (Tổng: 0)")
        self._append_log(
            f"[{datetime.now().strftime('%H:%M:%S')}] Đã xóa lịch sử bài đã bình luận."
        )

    def _safe_after(self, callback: Any, *args: Any) -> None:
        if self._closing:
            return
        try:
            if self.winfo_exists():
                self.after(0, callback, *args)
        except Exception:
            pass

    def _schedule_log(self, message: str) -> None:
        self._safe_after(self._append_log, message)

    def _append_log(self, message: str) -> None:
        if self._closing:
            return
        self.log_box.configure(state="normal")
        self.log_box.insert("end", message + "\n")
        try:
            line_count = int(self.log_box.index("end-1c").split(".")[0])
            if line_count > 450:
                self.log_box.delete("1.0", f"{line_count - 400}.0")
        except Exception:
            pass
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _schedule_status(
        self, running: bool, countdown: int | None, session_count: int
    ) -> None:
        self._safe_after(self._update_status_ui, running, countdown, session_count)

    def _schedule_toast(self, title: str, message: str) -> None:
        self._safe_after(self._show_toast, title, message)

    def _show_toast(self, title: str, message: str) -> None:
        """Display a non-blocking corner notification popup that auto-closes."""
        try:
            toast = ctk.CTkToplevel(self)
            toast.overrideredirect(True)
            toast.attributes("-topmost", True)

            width, height = 360, 120
            screen_w = toast.winfo_screenwidth()
            screen_h = toast.winfo_screenheight()
            x = max(0, screen_w - width - 20)
            y = max(0, screen_h - height - 60)
            toast.geometry(f"{width}x{height}+{x}+{y}")

            frame = ctk.CTkFrame(
                toast,
                fg_color="#FFFFFF",
                corner_radius=10,
                border_width=2,
                border_color="#16A34A",
            )
            frame.pack(fill="both", expand=True)

            ctk.CTkLabel(
                frame,
                text=title,
                text_color="#15803D",
                font=ctk.CTkFont(size=14, weight="bold"),
                anchor="w",
            ).pack(fill="x", padx=12, pady=(10, 2))

            ctk.CTkLabel(
                frame,
                text=message,
                text_color=TEXT_PRIMARY,
                justify="left",
                wraplength=332,
                font=ctk.CTkFont(size=12),
                anchor="w",
            ).pack(fill="both", expand=True, padx=12, pady=(0, 10))

            toast.bind("<Button-1>", lambda _e: toast.destroy())
            frame.bind("<Button-1>", lambda _e: toast.destroy())
            toast.after(6000, lambda: toast.destroy() if toast.winfo_exists() else None)
        except Exception:
            pass

    def _update_status_ui(
        self, running: bool, countdown: int | None, session_count: int
    ) -> None:
        if running:
            self.status_badge.configure(
                text="  Đang chạy  ", text_color="#1D4ED8", fg_color="#DBEAFE"
            )
            self.start_btn.configure(state="disabled")
            self.stop_btn.configure(state="normal")
            self.login_btn.configure(state="disabled")
        else:
            self.status_badge.configure(
                text="  Sẵn sàng  ", text_color="#15803D", fg_color="#DCFCE7"
            )
            self.start_btn.configure(state="normal")
            self.stop_btn.configure(state="disabled")
            self.login_btn.configure(state="normal")

        cd_text = f"Reload sau: {countdown}s" if countdown is not None else "Reload sau: --s"
        self.countdown_label.configure(text=cd_text)
        total = self._storage.get_commented_count()
        self.count_label.configure(text=f"Đã cmt: {session_count} (Tổng: {total})")

    def _on_close(self) -> None:
        self._closing = True
        self._hunter.stop(wait=True, timeout=2.0)
        close_login_browser(timeout=1.5)
        self.destroy()
