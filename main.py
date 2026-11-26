import os
import re
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox
import customtkinter as ctk

import engine


def format_duration(seconds):
    if not seconds:
        return "--:--"
    seconds = int(seconds)
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def is_probable_url(text):
    pattern = re.compile(
        r"^https?://(www\.|m\.|music\.)?(youtube\.com|youtu\.be)/.+",
        re.IGNORECASE,
    )
    return bool(pattern.match(text.strip()))


class MusicDownloaderApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        self.title("YT Audio Downloader Pro")
        base_dir = (
            sys._MEIPASS
            if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.abspath(__file__))
        )
        icon_path = os.path.join(base_dir, "assets", "app_icon.ico")
        if os.path.exists(icon_path):
            self.iconbitmap(icon_path)
        self.geometry("740x640")
        self.minsize(660, 580)

        self.url_var = tk.StringVar()
        self.url_var.trace_add("write", self._on_url_changed)
        self.debounce_job = None
        self.validation_token = 0

        self.engine_ready = False
        self.is_validating = False
        self.is_downloading = False
        self.current_valid_info = None
        self.queue_items = []

        default_dir = r"D:\Downloads\Music"
        self.last_save_dir = (
            default_dir if os.path.exists(default_dir) else os.path.expanduser("~\\Downloads")
        )

        self._build_ui()
        self.after(100, self._init_engine)

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # --- 1. HEADER & STATUS ENGINE ---
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=20, pady=(18, 8), sticky="ew")
        header_frame.grid_columnconfigure(0, weight=1)

        title_col = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_col.grid(row=0, column=0, sticky="w")

        ctk.CTkLabel(
            title_col,
            text="YT Audio Downloader",
            font=ctk.CTkFont(size=22, weight="bold"),
        ).pack(anchor="w")

        self.engine_label = ctk.CTkLabel(
            title_col,
            text="Engine: Menyiapkan yt-dlp.exe...",
            font=ctk.CTkFont(size=12),
            text_color="#F59E0B",
        )
        self.engine_label.pack(anchor="w", pady=(2, 0))

        self.update_btn = ctk.CTkButton(
            header_frame,
            text="Update Engine",
            width=120,
            height=34,
            fg_color="#374151",
            hover_color="#4B5563",
            state="disabled",
            command=self._run_engine_update,
        )
        self.update_btn.grid(row=0, column=1, sticky="e")

        # --- 2. INPUT LINK & DETEKSI OTOMATIS ---
        input_card = ctk.CTkFrame(self, corner_radius=12)
        input_card.grid(row=1, column=0, padx=20, pady=8, sticky="ew")
        input_card.grid_columnconfigure(0, weight=1)

        entry_row = ctk.CTkFrame(input_card, fg_color="transparent")
        entry_row.grid(row=0, column=0, padx=14, pady=(14, 6), sticky="ew")
        entry_row.grid_columnconfigure(0, weight=1)

        self.url_entry = ctk.CTkEntry(
            entry_row,
            textvariable=self.url_var,
            placeholder_text="Masukkan atau paste link YouTube di sini...",
            height=40,
            font=ctk.CTkFont(size=13),
        )
        self.url_entry.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        self.paste_btn = ctk.CTkButton(
            entry_row,
            text="Paste",
            width=75,
            height=40,
            fg_color="#374151",
            hover_color="#4B5563",
            command=self._paste_from_clipboard,
        )
        self.paste_btn.grid(row=0, column=1, padx=(0, 8))

        self.add_queue_btn = ctk.CTkButton(
            entry_row,
            text="+ Antrean",
            width=100,
            height=40,
            state="disabled",
            command=self._add_current_to_queue,
        )
        self.add_queue_btn.grid(row=0, column=2)

        self.detection_label = ctk.CTkLabel(
            input_card,
            text="Menunggu input link...",
            font=ctk.CTkFont(size=13),
            text_color="#9CA3AF",
            anchor="w",
            justify="left",
            wraplength=650,
        )
        self.detection_label.grid(row=1, column=0, padx=16, pady=(2, 12), sticky="ew")

        # --- 3. DAFTAR ANTREAN ---
        queue_container = ctk.CTkFrame(self, corner_radius=12)
        queue_container.grid(row=2, column=0, padx=20, pady=8, sticky="nsew")
        queue_container.grid_columnconfigure(0, weight=1)
        queue_container.grid_rowconfigure(1, weight=1)

        queue_header = ctk.CTkFrame(queue_container, fg_color="transparent")
        queue_header.grid(row=0, column=0, padx=14, pady=(10, 4), sticky="ew")
        queue_header.grid_columnconfigure(0, weight=1)

        self.queue_title_label = ctk.CTkLabel(
            queue_header,
            text="Antrean Unduhan (0)",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self.queue_title_label.grid(row=0, column=0, sticky="w")

        self.clear_queue_btn = ctk.CTkButton(
            queue_header,
            text="Bersihkan",
            width=80,
            height=26,
            font=ctk.CTkFont(size=12),
            fg_color="transparent",
            border_width=1,
            border_color="#4B5563",
            hover_color="#374151",
            command=self._clear_queue,
        )
        self.clear_queue_btn.grid(row=0, column=1, sticky="e")

        self.queue_scroll = ctk.CTkScrollableFrame(queue_container, fg_color="#1A1D24")
        self.queue_scroll.grid(row=1, column=0, padx=12, pady=(4, 12), sticky="nsew")
        self.queue_scroll.grid_columnconfigure(0, weight=1)

        self.empty_queue_label = ctk.CTkLabel(
            self.queue_scroll,
            text="Antrean masih kosong.\nMasukkan link lalu langsung klik Unduh, atau tambahkan beberapa lagu ke antrean.",
            text_color="#6B7280",
            font=ctk.CTkFont(size=12),
            justify="center",
        )
        self.empty_queue_label.grid(row=0, column=0, pady=40)

        # --- 4. PENGATURAN AUDIO ---
        settings_frame = ctk.CTkFrame(self, corner_radius=12)
        settings_frame.grid(row=3, column=0, padx=20, pady=8, sticky="ew")

        ctk.CTkLabel(settings_frame, text="Format:", font=ctk.CTkFont(size=12)).pack(
            side="left", padx=(14, 6), pady=10
        )
        self.format_menu = ctk.CTkOptionMenu(
            settings_frame, values=["mp3", "m4a", "wav"], width=85
        )
        self.format_menu.set("mp3")
        self.format_menu.pack(side="left", padx=(0, 16), pady=10)

        ctk.CTkLabel(settings_frame, text="Kualitas (kbps):", font=ctk.CTkFont(size=12)).pack(
            side="left", padx=(0, 6), pady=10
        )
        self.quality_menu = ctk.CTkOptionMenu(
            settings_frame, values=["128", "192", "320"], width=85
        )
        self.quality_menu.set("192")
        self.quality_menu.pack(side="left", padx=(0, 16), pady=10)

        self.ask_folder_var = tk.BooleanVar(value=True)
        self.ask_folder_cb = ctk.CTkCheckBox(
            settings_frame,
            text="Pilih folder tiap unduh (ala Chrome)",
            variable=self.ask_folder_var,
            font=ctk.CTkFont(size=12),
        )
        self.ask_folder_cb.pack(side="right", padx=14, pady=10)

        # --- 5. PROGRESS & TOMBOL UNDUH ---
        footer_frame = ctk.CTkFrame(self, fg_color="transparent")
        footer_frame.grid(row=4, column=0, padx=20, pady=(4, 18), sticky="ew")
        footer_frame.grid_columnconfigure(0, weight=1)

        self.progress_status_label = ctk.CTkLabel(
            footer_frame,
            text="Menyiapkan engine...",
            font=ctk.CTkFont(size=12),
            text_color="#9CA3AF",
            anchor="w",
        )
        self.progress_status_label.grid(row=0, column=0, sticky="ew", pady=(0, 4))

        self.progress_bar = ctk.CTkProgressBar(footer_frame, height=10)
        self.progress_bar.set(0)
        self.progress_bar.grid(row=1, column=0, sticky="ew", pady=(0, 12))

        self.download_btn = ctk.CTkButton(
            footer_frame,
            text="Pilih Lokasi & Unduh Musik",
            height=44,
            font=ctk.CTkFont(size=14, weight="bold"),
            fg_color="#16A34A",
            hover_color="#15803D",
            state="disabled",
            command=self._start_download_flow,
        )
        self.download_btn.grid(row=2, column=0, sticky="ew")

    # ==========================================================
    # INISIALISASI & SELF-UPDATE ENGINE
    # ==========================================================
    def _init_engine(self):
        def worker():
            try:
                engine.ensure_ytdlp()
                ver = engine.get_ytdlp_version() or "unknown"
                self.after(0, lambda v=ver: self._on_engine_ready(v))
            except Exception as exc:
                err = str(exc)
                self.after(0, lambda e=err: self._on_engine_failed(e))

        threading.Thread(target=worker, daemon=True).start()

    def _on_engine_ready(self, version):
        self.engine_ready = True
        self.engine_label.configure(
            text=f"Engine: yt-dlp {version}", text_color="#22C55E"
        )
        self.update_btn.configure(state="normal")
        self.download_btn.configure(state="normal")
        self.progress_status_label.configure(text="Siap mengunduh")

        if self.url_var.get().strip():
            self._trigger_validation(self.url_var.get().strip())

    def _on_engine_failed(self, err):
        self.engine_label.configure(
            text="Engine: Gagal mengunduh yt-dlp.exe (cek internet)", text_color="#EF4444"
        )
        self.update_btn.configure(state="normal", text="Coba Lagi")
        self.progress_status_label.configure(text=f"Error engine: {err[:70]}")

    def _run_engine_update(self):
        if self.is_downloading:
            return
        self.update_btn.configure(state="disabled", text="Memeriksa...")
        self.engine_label.configure(
            text="Engine: Mengecek pembaruan yt-dlp...", text_color="#F59E0B"
        )

        def worker():
            try:
                ok, output = engine.update_ytdlp()
                ver = engine.get_ytdlp_version() or "unknown"
                self.after(0, lambda: self._on_update_done(ok, output, ver))
            except Exception as exc:
                err = str(exc)
                self.after(0, lambda: self._on_update_done(False, err, None))

        threading.Thread(target=worker, daemon=True).start()

    def _on_update_done(self, ok, output, version):
        self.update_btn.configure(state="normal", text="Update Engine")
        if version:
            self.engine_ready = True
            self.download_btn.configure(state="normal")
            self.engine_label.configure(
                text=f"Engine: yt-dlp {version}", text_color="#22C55E"
            )
        else:
            self.engine_label.configure(
                text="Engine: Gagal update", text_color="#EF4444"
            )
        messagebox.showinfo("Update Engine yt-dlp", output or "Proses update selesai.")

    # ==========================================================
    # DETEKSI LINK OTOMATIS
    # ==========================================================
    def _paste_from_clipboard(self):
        try:
            self.url_var.set(self.clipboard_get().strip())
        except tk.TclError:
            pass

    def _on_url_changed(self, *args):
        if self.debounce_job is not None:
            self.after_cancel(self.debounce_job)

        url = self.url_var.get().strip()
        self.current_valid_info = None
        self.add_queue_btn.configure(state="disabled")

        if not url:
            self.validation_token += 1
            self.is_validating = False
            self.detection_label.configure(
                text="Menunggu input link...", text_color="#9CA3AF"
            )
            return

        self.debounce_job = self.after(550, lambda u=url: self._trigger_validation(u))

    def _trigger_validation(self, url):
        self.validation_token += 1
        token = self.validation_token

        if not is_probable_url(url):
            self.is_validating = False
            self.detection_label.configure(text="Link tidak valid", text_color="#EF4444")
            return

        if not self.engine_ready:
            self.detection_label.configure(
                text="Menunggu engine yt-dlp selesai disiapkan...", text_color="#F59E0B"
            )
            return

        self.is_validating = True
        self.detection_label.configure(
            text="Memeriksa link YouTube...", text_color="#F59E0B"
        )

        def worker():
            try:
                info = engine.fetch_video_info(url)
                if token != self.validation_token:
                    return
                if info:
                    info["duration_str"] = format_duration(info["duration"])
                    self.after(0, lambda i=info: self._on_validation_success(i, token))
                else:
                    self.after(0, lambda: self._on_validation_failed(token))
            except Exception:
                if token == self.validation_token:
                    self.after(0, lambda: self._on_validation_failed(token))

        threading.Thread(target=worker, daemon=True).start()

    def _on_validation_success(self, info, token):
        if token != self.validation_token:
            return
        self.is_validating = False
        self.current_valid_info = info
        self.detection_label.configure(
            text=f"{info['title']}  [{info['duration_str']}]",
            text_color="#22C55E",
        )
        self.add_queue_btn.configure(state="normal")

    def _on_validation_failed(self, token):
        if token != self.validation_token:
            return
        self.is_validating = False
        self.current_valid_info = None
        self.detection_label.configure(text="Link tidak valid", text_color="#EF4444")
        self.add_queue_btn.configure(state="disabled")

    # ==========================================================
    # MANAJEMEN ANTREAN
    # ==========================================================
    def _add_current_to_queue(self):
        if not self.current_valid_info:
            return
        for item in self.queue_items:
            if item["url"] == self.current_valid_info["url"]:
                messagebox.showinfo("Info", "Link ini sudah ada di dalam antrean.")
                return
        self._append_queue_row(self.current_valid_info)
        self.url_var.set("")

    def _append_queue_row(self, info):
        if self.empty_queue_label.winfo_ismapped():
            self.empty_queue_label.grid_forget()

        row_frame = ctk.CTkFrame(self.queue_scroll, fg_color="#262B36", corner_radius=8)
        row_frame.grid(row=len(self.queue_items), column=0, padx=6, pady=4, sticky="ew")
        row_frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            row_frame,
            text=f"{info['title']}  ({info['duration_str']})",
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
        ).grid(row=0, column=0, padx=(10, 6), pady=8, sticky="ew")

        status_lbl = ctk.CTkLabel(
            row_frame,
            text="Menunggu",
            font=ctk.CTkFont(size=11),
            text_color="#9CA3AF",
            width=95,
        )
        status_lbl.grid(row=0, column=1, padx=6, pady=8)

        record = {
            "url": info["url"],
            "title": info["title"],
            "status_label": status_lbl,
            "frame": row_frame,
        }

        remove_btn = ctk.CTkButton(
            row_frame,
            text="✕",
            width=28,
            height=26,
            fg_color="transparent",
            hover_color="#DC2626",
            command=lambda r=record: self._remove_queue_item(r),
        )
        remove_btn.grid(row=0, column=2, padx=(0, 8), pady=8)
        record["remove_btn"] = remove_btn

        self.queue_items.append(record)
        self._refresh_queue_counter()

    def _remove_queue_item(self, record):
        if self.is_downloading:
            return
        if record in self.queue_items:
            record["frame"].destroy()
            self.queue_items.remove(record)
            self._regrid_queue()
            self._refresh_queue_counter()

    def _clear_queue(self):
        if self.is_downloading:
            return
        for item in self.queue_items:
            item["frame"].destroy()
        self.queue_items.clear()
        self.empty_queue_label.grid(row=0, column=0, pady=40)
        self._refresh_queue_counter()

    def _regrid_queue(self):
        if not self.queue_items:
            self.empty_queue_label.grid(row=0, column=0, pady=40)
            return
        for idx, item in enumerate(self.queue_items):
            item["frame"].grid(row=idx, column=0, padx=6, pady=4, sticky="ew")

    def _refresh_queue_counter(self):
        self.queue_title_label.configure(
            text=f"Antrean Unduhan ({len(self.queue_items)})"
        )

    # ==========================================================
    # PROSES UNDUH & FILE EXPLORER
    # ==========================================================
    def _start_download_flow(self):
        if self.is_downloading or not self.engine_ready:
            return
        if self.is_validating:
            messagebox.showwarning(
                "Tunggu Sebentar", "Link sedang diverifikasi, tunggu hingga judul muncul."
            )
            return

        if self.current_valid_info:
            existing = {item["url"] for item in self.queue_items}
            if self.current_valid_info["url"] not in existing:
                self._append_queue_row(self.current_valid_info)
                self.url_var.set("")

        if not self.queue_items:
            messagebox.showwarning(
                "Belum Ada Link", "Masukkan minimal satu link YouTube yang valid."
            )
            return

        if self.ask_folder_var.get() or not os.path.exists(self.last_save_dir):
            selected_dir = filedialog.askdirectory(
                title="Pilih Folder Penyimpanan Musik",
                initialdir=self.last_save_dir,
            )
            if not selected_dir:
                return
            self.last_save_dir = selected_dir

        target_folder = self.last_save_dir
        os.makedirs(target_folder, exist_ok=True)

        self.is_downloading = True
        self._set_controls_state("disabled")
        self.progress_bar.set(0)

        audio_format = self.format_menu.get()
        audio_quality = self.quality_menu.get()
        items = list(self.queue_items)

        threading.Thread(
            target=self._download_worker,
            args=(items, target_folder, audio_format, audio_quality),
            daemon=True,
        ).start()

    def _set_controls_state(self, state):
        self.download_btn.configure(state=state)
        self.update_btn.configure(state=state)
        self.format_menu.configure(state=state)
        self.quality_menu.configure(state=state)
        self.clear_queue_btn.configure(state=state)
        for item in self.queue_items:
            item["remove_btn"].configure(state=state)

    def _download_worker(self, items, target_folder, audio_format, audio_quality):
        total = len(items)
        success_count = 0

        for idx, item in enumerate(items, start=1):
            lbl = item["status_label"]
            title = item["title"]
            self.after(0, lambda l=lbl: l.configure(text="Mengunduh...", text_color="#3B82F6"))
            self.after(0, lambda: self.progress_bar.set(0))

            def on_progress(ratio, pct_str, speed_str, i=idx, t=title):
                self.after(0, lambda r=ratio: self.progress_bar.set(r))
                self.after(
                    0,
                    lambda p=pct_str, s=speed_str: self.progress_status_label.configure(
                        text=f"[{i}/{total}] Mengunduh ({p} • {s}): {t[:42]}"
                    ),
                )

            def on_converting(i=idx, fmt=audio_format.upper()):
                self.after(0, lambda: self.progress_bar.set(1.0))
                self.after(
                    0,
                    lambda: self.progress_status_label.configure(
                        text=f"[{i}/{total}] Mengonversi ke {fmt}..."
                    ),
                )

            ok, err = engine.download_audio(
                url=item["url"],
                target_folder=target_folder,
                audio_format=audio_format,
                audio_quality=audio_quality,
                on_progress=on_progress,
                on_converting=on_converting,
            )

            if ok:
                success_count += 1
                self.after(0, lambda l=lbl: l.configure(text="Selesai ✓", text_color="#22C55E"))
            else:
                self.after(0, lambda l=lbl: l.configure(text="Gagal ✕", text_color="#EF4444"))
                if err:
                    self.after(
                        0,
                        lambda e=err: self.progress_status_label.configure(
                            text=f"Gagal: {e[:70]}"
                        ),
                    )

        self.after(
            0, lambda: self._on_all_finished(success_count, total, target_folder)
        )

    def _on_all_finished(self, success_count, total, target_folder):
        self.is_downloading = False
        self._set_controls_state("normal")
        self.progress_status_label.configure(
            text=f"Selesai! {success_count}/{total} file tersimpan di: {target_folder}"
        )

        if messagebox.askyesno(
            "Unduhan Selesai",
            f"{success_count} dari {total} audio berhasil diunduh.\n\nFolder:\n{target_folder}\n\nBuka folder penyimpanan sekarang?",
        ):
            os.startfile(target_folder)


if __name__ == "__main__":
    if os.name == "nt":
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("yt.audio.downloader.pro")
    app = MusicDownloaderApp()
    app.mainloop()