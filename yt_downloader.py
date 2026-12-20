#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
YT Downloader — baixa vídeos, áudio e playlists do YouTube em alta qualidade.
Download segmentado (aria2c, várias ligações por ficheiro) e vários downloads em simultâneo.
Motor yt-dlp embutido + ffmpeg/aria2c internos na pasta «bin». Criado por Francisco Brança.
"""
import io
import json
import os
import queue
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, urlsplit
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor

# Em modo janela (sem consola) stdout/stderr são None: protege antes de importar libs
for _n in ("stdout", "stderr"):
    if getattr(sys, _n) is None:
        setattr(sys, _n, open(os.devnull, "w", encoding="utf-8"))

try:
    from tkinter import filedialog, messagebox

    import customtkinter as ctk
    from PIL import Image
except Exception:
    import traceback
    _d = os.path.join(os.environ.get("APPDATA", "."), "YTDownloader")
    os.makedirs(_d, exist_ok=True)
    open(os.path.join(_d, "erro.log"), "w", encoding="utf-8").write(traceback.format_exc())
    raise

APP_NAME = "YT Downloader"
AUTHOR_URL = "https://github.com/FranciscoMBranca"
IS_WIN = os.name == "nt"
NOWIN = subprocess.CREATE_NO_WINDOW if IS_WIN else 0
if getattr(sys, "frozen", False):
    HERE = os.path.dirname(sys.executable)
    BUNDLE = getattr(sys, "_MEIPASS", HERE)
else:
    HERE = BUNDLE = os.path.dirname(os.path.abspath(__file__))
CFG_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "YTDownloader")
CFG_FILE = os.path.join(CFG_DIR, "config.json")
QUEUE_FILE = os.path.join(CFG_DIR, "queue.json")
ENGINE_ZIP = os.path.join(CFG_DIR, "yt-dlp.zip")
ENGINE_URL = "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"

VIDEO_QUALITIES = {
    "Melhor disponível": None, "4K · 2160p": 2160, "2K · 1440p": 1440,
    "Full HD · 1080p": 1080, "HD · 720p": 720, "480p": 480, "360p": 360,
}
VIDEO_FORMATS = ["mp4", "mkv", "webm"]
AUDIO_FORMATS = ["mp3", "m4a", "opus", "flac", "wav"]
AUDIO_QUALITIES = {"Melhor": "0", "320 kbps": "320K", "192 kbps": "192K", "128 kbps": "128K"}
BROWSERS = ["Nenhum", "chrome", "edge", "firefox", "brave", "opera"]
ARIA2_MIN_SIZE = 16 * 1024 * 1024
DOWNLOAD_INFO_TTL = 5 * 60

SIDEBAR = "#0a0a0d"
BG = "#101014"
CARD = "#17171c"
FIELD = "#212128"
FIELD_H = "#2d2d37"
ACCENT, ACCENT_H = "#ff3b4d", "#e02a3c"
TEXT = "#f3f4f6"
MUTED = "#8b8d98"
DIM = "#5b5d68"
OK = "#22c55e"
FONT = "Segoe UI"


# --------------------------------------------------------------------------- #
# Utilidades
# --------------------------------------------------------------------------- #
def load_cfg():
    try:
        with open(CFG_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict):
        raise ValueError("O ficheiro de definições não contém um objeto JSON.")
    return data


def save_cfg(cfg):
    os.makedirs(CFG_DIR, exist_ok=True)
    tmp = CFG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)
    os.replace(tmp, CFG_FILE)


def find_tool(name):
    exe = name + (".exe" if IS_WIN else "")
    for base in (HERE, BUNDLE):
        for sub in ("bin", ""):
            p = os.path.join(base, sub, exe)
            if os.path.isfile(p):
                return p
    return shutil.which(name) or ""


def js_runtimes():
    """Runtimes JavaScript para o yt-dlp. O Deno incluído na pasta «bin» tem prioridade."""
    deno = "deno.exe" if IS_WIN else "deno"
    for base in (HERE, BUNDLE):
        p = os.path.join(base, "bin", deno)
        if os.path.isfile(p):
            return [("deno", f"deno:{p}")]
    return [(n, n) for n in ("deno", "node", "bun") if shutil.which(n)]


def load_queue():
    try:
        with open(QUEUE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return []
    if not isinstance(data, list):
        raise ValueError("O ficheiro da fila não contém uma lista JSON.")
    return data


def save_queue(items):
    os.makedirs(CFG_DIR, exist_ok=True)
    tmp = QUEUE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items, f, ensure_ascii=False)
    os.replace(tmp, QUEUE_FILE)


def is_playlist_url(url):
    return bool(re.search(r"[?&]list=|/playlist\b|/@[^/]+|/channel/|/c/|/user/", url))


def fmt_speed(b):
    if not b:
        return ""
    for u in ("B/s", "KB/s", "MB/s", "GB/s"):
        if b < 1024:
            return f"{b:.1f} {u}"
        b /= 1024
    return f"{b:.1f} TB/s"


def fmt_size(b):
    if not b:
        return ""
    for u in ("B", "KB", "MB", "GB"):
        if b < 1024:
            return f"{b:.0f} {u}" if u == "B" else f"{b:.1f} {u}"
        b /= 1024
    return f"{b:.1f} TB"


def fmt_time(s):
    if s is None:
        return ""
    s = int(s)
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def fmt_views(n):
    if not n:
        return ""
    if n >= 1_000_000_000:
        return f"{n / 1_000_000_000:.1f} mil milhões de visualizações"
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} M visualizações"
    if n >= 1_000:
        return f"{n / 1_000:.1f} mil visualizações"
    return f"{n} visualizações"


def weighted_progress(files, expected_count):
    downloaded = sum(done for done, _ in files.values())
    sizes = [size for _, size in files.values()]
    if len(files) < expected_count or not sizes or any(size is None or size <= 0 for size in sizes):
        return None, downloaded, None
    total = sum(sizes)
    return min(downloaded / total, 1.0), downloaded, total


def short(s, n):
    s = s or ""
    return s if len(s) <= n else s[: n - 1] + "…"


def safe_name(s):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", s or "Playlist").strip(" .")[:80] or "Playlist"


def video_key(url, video_id=None, extractor=None):
    source = (extractor or "").casefold()
    if "youtube" in source:
        source = "youtube"
    if video_id:
        return f"{source}:{video_id}" if source else str(video_id)

    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    is_youtube = host == "youtu.be" or host == "youtube.com" or host.endswith(".youtube.com")
    if is_youtube:
        video_id = parse_qs(parsed.query).get("v", [None])[0]
        if not video_id:
            parts = [part for part in parsed.path.split("/") if part]
            if host == "youtu.be" and parts:
                video_id = parts[0]
            elif len(parts) > 1 and parts[0] in ("embed", "live", "shorts"):
                video_id = parts[1]
        if video_id:
            return f"youtube:{video_id}"

    return f"{host}{parsed.path.rstrip('/')}?{parsed.query}"


def fetch_bytes(url, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


class Task:
    _n = 0

    def __init__(self, spec, args, args_fb, download_info=None):
        Task._n += 1
        self.id = Task._n
        self.spec = spec           # o que é preciso para recriar a tarefa noutra sessão
        self.url, self.title = spec["url"], spec["title"]
        self.args, self.args_fb = args, args_fb
        self.download_info = download_info
        self.download_info_time = time.monotonic() if download_info else 0
        self.outdir = spec["outdir"]
        self.thumb_key = spec.get("thumb_key")
        self.state = "queued"      # queued | running | done | error | cancelled
        self.cancel = False
        self.progress_attempt = 0
        self.err = ""
        self.row = None


# --------------------------------------------------------------------------- #
# Linha de download na lista
# --------------------------------------------------------------------------- #
class TaskRow:
    def __init__(self, app, parent, task):
        self.app, self.task = app, task
        f = self.f = ctk.CTkFrame(parent, fg_color=CARD, corner_radius=12)
        f.pack(fill="x", pady=4, padx=2)
        f.grid_columnconfigure(1, weight=1)
        self.img = ctk.CTkLabel(f, text="▶", width=96, height=54, fg_color=FIELD, corner_radius=8,
                                text_color=DIM, font=ctk.CTkFont(FONT, 18))
        self.img.grid(row=0, column=0, rowspan=3, padx=12, pady=12)
        im = app.thumbs.get(task.thumb_key)  # miniatura pequena
        if im:
            self.img.configure(image=im, text="")
        self.title = ctk.CTkLabel(f, text=short(task.title, 78), anchor="w", text_color=TEXT,
                                  font=ctk.CTkFont(FONT, 13, "bold"))
        self.title.grid(row=0, column=1, sticky="ew", pady=(12, 0))
        self.status = ctk.CTkLabel(f, text="Na fila", anchor="w", text_color=MUTED, font=ctk.CTkFont(FONT, 12))
        self.status.grid(row=1, column=1, sticky="ew")
        self.bar = ctk.CTkProgressBar(f, height=6, progress_color=ACCENT, fg_color=FIELD)
        self.bar.set(0)
        self._bar_animating = False
        self.bar.grid(row=2, column=1, sticky="ew", pady=(4, 12), padx=(0, 12))
        self.bar.grid_remove()          # a barra só aparece quando o download começa
        actions = ctk.CTkFrame(f, fg_color="transparent")
        actions.grid(row=0, column=2, rowspan=3, padx=12)
        self.btn = ctk.CTkButton(actions, text="Cancelar", width=104, height=30, corner_radius=9,
                                 fg_color=FIELD, hover_color=FIELD_H, text_color=MUTED, command=self._act)
        self.btn.pack()
        self.details_btn = ctk.CTkButton(actions, text="Ver detalhes", width=104, height=26, corner_radius=8,
                                         fg_color="transparent", hover_color=FIELD_H, text_color=MUTED,
                                         command=self._details)

    def _act(self):
        t = self.task
        if t.state in ("queued", "running"):
            self.app.cancel_task(t)
        elif t.state == "done":
            self.app.reveal(t)
        elif t.state == "error":
            self.app.retry_task(t)
        else:
            self.app.remove_task(t)

    def _details(self):
        messagebox.showerror("Falha no download", f"{self.task.title}\n\n{self.task.err or 'O motor não forneceu detalhes.'}")

    def set(self, state, text=None, frac=None):
        t = self.task
        t.state = state
        self.btn.configure(state="normal")
        if text is not None:
            self.status.configure(text=text, text_color=ACCENT if state == "error" else
                                  (OK if state == "done" else MUTED))
        if state == "running":
            self.details_btn.pack_forget()
            self.btn.configure(text="Cancelar")
            if not self.bar.winfo_ismapped():
                self.bar.grid()
            if frac is None:
                if not self._bar_animating:
                    self.bar.start()
                    self._bar_animating = True
            else:
                if self._bar_animating:
                    self.bar.stop()
                    self._bar_animating = False
                self.bar.set(frac)
        elif state in ("queued", "done", "error", "cancelled"):
            if self._bar_animating:
                self.bar.stop()
                self._bar_animating = False
            self.bar.grid_remove()
            self.bar.set(0)
        if state == "queued":
            self.details_btn.pack_forget()
            self.btn.configure(text="Cancelar")
        elif state == "done":
            self.details_btn.pack_forget()
            self.btn.configure(text="Abrir pasta")
        elif state == "error":
            self.btn.configure(text="Tentar de novo")
            self.details_btn.pack(pady=(4, 0))
        elif state == "cancelled":
            self.details_btn.pack_forget()
            self.btn.configure(text="Remover")


# --------------------------------------------------------------------------- #
# Aplicação
# --------------------------------------------------------------------------- #
class App(ctk.CTk):
    def __init__(self):
        ctk.set_appearance_mode("dark")
        super().__init__(fg_color=BG)
        self.title(APP_NAME)
        self.geometry("1060x740")
        self.minsize(960, 660)
        ico = os.path.join(BUNDLE, "app.ico")
        if IS_WIN and os.path.isfile(ico):
            self.after(250, lambda: self.iconbitmap(ico))

        self._startup_warnings = []
        self._storage_error_shown = False
        try:
            self.cfg = load_cfg()
        except (OSError, ValueError) as e:
            self.cfg = {}
            self._startup_warnings.append(f"Não foi possível carregar as definições: {e}")
        bindir = os.path.join(HERE, "bin")
        if os.path.isdir(bindir):
            os.environ["PATH"] = bindir + os.pathsep + os.environ.get("PATH", "")
        self.ffmpeg = find_tool("ffmpeg")
        self.aria = find_tool("aria2c")
        self.yt = None
        self.msgq = queue.Queue()
        self.tasks = []
        self.thumbs = {}          # chave -> CTkImage pequena (linhas da lista)
        self.pool = ThreadPoolExecutor(max_workers=4)
        self.cur = None           # resultado da análise atual
        self.gen = 0
        self._job = None
        self._analysis_url = ""
        self.rows_pending = []
        self.pl_vars = []
        self.page = None

        self._build()
        self._show("new")
        self._restore_queue()
        if self._startup_warnings:
            self.msg.configure(text="  ·  ".join(self._startup_warnings), text_color=ACCENT)
        self.after(60, self._poll)
        threading.Thread(target=self._load_engine, daemon=True).start()

    # ---------------------------------------------------------- helpers UI --
    def _menu(self, parent, values, width, command=None, **kw):
        return ctk.CTkOptionMenu(parent, values=values, width=width, height=34, fg_color=FIELD,
                                 button_color=FIELD, button_hover_color=FIELD_H, text_color=TEXT,
                                 dropdown_fg_color=FIELD, dropdown_hover_color=FIELD_H,
                                 font=ctk.CTkFont(FONT, 13), corner_radius=10, command=command, **kw)

    def _switch(self, parent, text, var):
        return ctk.CTkSwitch(parent, text=text, variable=var, progress_color=ACCENT,
                             font=ctk.CTkFont(FONT, 13), text_color=TEXT)

    def _btn(self, parent, text, cmd, width=90, primary=False, **kw):
        return ctk.CTkButton(parent, text=text, command=cmd, width=width, height=36, corner_radius=10,
                             fg_color=ACCENT if primary else FIELD,
                             hover_color=ACCENT_H if primary else FIELD_H,
                             font=ctk.CTkFont(FONT, 13, "bold" if primary else "normal"), **kw)

    def _label(self, parent, text="", size=13, color=TEXT, bold=False, **kw):
        return ctk.CTkLabel(parent, text=text, text_color=color,
                            font=ctk.CTkFont(FONT, size, "bold" if bold else "normal"), **kw)

    # --------------------------------------------------------------- layout --
    def _build(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Barra lateral
        sb = ctk.CTkFrame(self, fg_color=SIDEBAR, corner_radius=0, width=210)
        sb.grid(row=0, column=0, sticky="ns")
        sb.grid_propagate(False)
        self._label(sb, "YT Downloader", 19, bold=True).pack(anchor="w", padx=22, pady=(26, 2))
        self._label(sb, "Vídeos · Playlists · Áudio", 11, DIM).pack(anchor="w", padx=22, pady=(0, 26))
        self.nav = {}
        for key, text in (("new", "⬇   Novo download"), ("dl", "☰   Downloads"), ("set", "⚙   Definições")):
            b = ctk.CTkButton(sb, text=text, anchor="w", height=42, corner_radius=10, fg_color="transparent",
                              hover_color=FIELD, text_color=MUTED, font=ctk.CTkFont(FONT, 14),
                              command=lambda k=key: self._show(k))
            b.pack(fill="x", padx=12, pady=2)
            self.nav[key] = b
        # assinatura: o nome é um link para o GitHub do autor
        author = self._label(sb, "Francisco Brança  ↗", 13, TEXT, bold=True, anchor="w", cursor="hand2")
        author.pack(side="bottom", anchor="w", padx=22, pady=(0, 18))
        self._label(sb, "Criado por", 10, DIM, anchor="w", height=16).pack(side="bottom", anchor="w", padx=22)
        author.bind("<Button-1>", lambda e: webbrowser.open(AUTHOR_URL))
        author.bind("<Enter>", lambda e: author.configure(text_color=ACCENT))
        author.bind("<Leave>", lambda e: author.configure(text_color=TEXT))

        self.main = ctk.CTkFrame(self, fg_color=BG, corner_radius=0)
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.grid_columnconfigure(0, weight=1)
        self.main.grid_rowconfigure(0, weight=1)
        self.pages = {"new": self._build_new(), "dl": self._build_dl(), "set": self._build_set()}
        for p in self.pages.values():
            p.grid(row=0, column=0, sticky="nsew", padx=28, pady=24)

    def _show(self, key):
        for k, p in self.pages.items():
            p.grid() if k == key else p.grid_remove()
        for k, b in self.nav.items():
            b.configure(fg_color=FIELD if k == key else "transparent", text_color=TEXT if k == key else MUTED)
        self.page = key

    # --------------------------------------------------------- página: novo --
    def _build_new(self):
        pg = ctk.CTkFrame(self.main, fg_color="transparent")
        pg.grid_columnconfigure(0, weight=1)
        pg.grid_rowconfigure(1, weight=1)
        self._label(pg, "Novo download", 22, bold=True).grid(row=0, column=0, sticky="w", pady=(0, 14))
        # linha do link
        bar = ctk.CTkFrame(pg, fg_color=CARD, corner_radius=14)
        bar.grid(row=1, column=0, sticky="new")
        bar.grid_columnconfigure(0, weight=1)
        self.url = ctk.CTkEntry(bar, height=46, corner_radius=12, fg_color=FIELD,
                                border_width=0, font=ctk.CTkFont(FONT, 14), text_color=TEXT,
                                placeholder_text="Cole o link do vídeo, da playlist ou do canal")
        self.url.grid(row=0, column=0, sticky="ew", padx=(14, 8), pady=14)
        self._btn(bar, "Colar", self._paste, 72).grid(row=0, column=1, padx=(0, 8))
        b = self._btn(bar, "Analisar", lambda: self._analyze_now(force=True), 96, primary=True)
        b.grid(row=0, column=2, padx=(0, 14))
        self.url.bind("<KeyRelease>", lambda e: self._schedule())
        self.url.bind("<<Paste>>", lambda e: self.after(80, self._schedule))
        self.url.bind("<Return>", lambda e: self._analyze_now(force=True))
        self.msg = self._label(pg, "", 12, MUTED, anchor="w", justify="left")
        self.msg.grid(row=2, column=0, sticky="ew", pady=(8, 0))

        # cartão de pré-visualização
        self.prev = ctk.CTkFrame(pg, fg_color=CARD, corner_radius=14)
        self.prev.grid(row=3, column=0, sticky="nsew", pady=(12, 0))
        pg.grid_rowconfigure(3, weight=1)
        pg.grid_rowconfigure(1, weight=0)
        self.prev.grid_columnconfigure(1, weight=1)
        self.prev.grid_rowconfigure(2, weight=1)
        self.big = ctk.CTkLabel(self.prev, text="", width=288, height=162, fg_color=FIELD, corner_radius=10)
        self.big.grid(row=0, column=0, rowspan=2, padx=16, pady=16, sticky="n")
        info = ctk.CTkFrame(self.prev, fg_color="transparent")
        info.grid(row=0, column=1, sticky="new", padx=(0, 16), pady=(16, 0))
        self.p_title = self._label(info, "", 17, bold=True, anchor="w", justify="left", wraplength=440)
        self.p_title.pack(fill="x")
        self.p_meta = self._label(info, "", 12, MUTED, anchor="w", justify="left", wraplength=440)
        self.p_meta.pack(fill="x", pady=(4, 0))

        opt = ctk.CTkFrame(self.prev, fg_color="transparent")
        opt.grid(row=1, column=1, sticky="sew", padx=(0, 16), pady=(0, 16))
        self.mode = ctk.StringVar(value=self.cfg.get("mode", "Vídeo"))
        if self.mode.get() not in ("Vídeo", "Áudio"):
            self.mode.set("Vídeo")
        ctk.CTkSegmentedButton(opt, values=["Vídeo", "Áudio"], variable=self.mode, height=34,
                               command=lambda _=None: self._mode_changed(), selected_color=ACCENT,
                               selected_hover_color=ACCENT_H, unselected_color=FIELD,
                               unselected_hover_color=FIELD_H, font=ctk.CTkFont(FONT, 13)).pack(side="left")
        self.quality = self._menu(opt, ["-"], 170, command=lambda _=None: self._update_est())
        self.quality.pack(side="left", padx=(12, 8))
        self.fmt = self._menu(opt, ["-"], 90)
        self.fmt.pack(side="left")
        self.est = self._label(opt, "", 12, MUTED)
        self.est.pack(side="left", padx=14)

        # lista da playlist
        self.pl_box = ctk.CTkFrame(self.prev, fg_color="transparent")
        self.pl_box.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=16, pady=(0, 6))
        self.pl_box.grid_columnconfigure(0, weight=1)
        self.pl_box.grid_rowconfigure(1, weight=1)
        hd = ctk.CTkFrame(self.pl_box, fg_color="transparent")
        hd.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        self.pl_count = self._label(hd, "", 13, bold=True)
        self.pl_count.pack(side="left")
        self._btn(hd, "Nenhum", lambda: self._select_all(False), 80).pack(side="right")
        self._btn(hd, "Todos", lambda: self._select_all(True), 70).pack(side="right", padx=6)
        self.pl_list = ctk.CTkScrollableFrame(self.pl_box, fg_color=BG, corner_radius=10)
        self.pl_list.grid(row=1, column=0, sticky="nsew")

        self.go = ctk.CTkButton(self.prev, text="Baixar", height=48, corner_radius=12, fg_color=ACCENT,
                                hover_color=ACCENT_H, font=ctk.CTkFont(FONT, 15, "bold"), command=self._enqueue)
        self.go.grid(row=3, column=0, columnspan=2, sticky="ew", padx=16, pady=(6, 16))
        self.prev.grid_remove()
        self._mode_changed(initial=True)
        return pg

    # ---------------------------------------------------- página: downloads --
    def _build_dl(self):
        pg = ctk.CTkFrame(self.main, fg_color="transparent")
        pg.grid_columnconfigure(0, weight=1)
        pg.grid_rowconfigure(1, weight=1)
        hd = ctk.CTkFrame(pg, fg_color="transparent")
        hd.grid(row=0, column=0, sticky="ew", pady=(0, 14))
        self._label(hd, "Downloads", 22, bold=True).pack(side="left")
        self._btn(hd, "Cancelar tudo", self._cancel_all, 110).pack(side="right")
        self._btn(hd, "Limpar concluídos", self._clear_done, 140).pack(side="right", padx=8)
        self.par = self._menu(hd, ["1", "2", "3", "4", "5", "6"], 64)
        self.par.set(str(self.cfg.get("par", 3)))
        self.par.pack(side="right", padx=(0, 4))
        self._label(hd, "Em simultâneo", 12, MUTED).pack(side="right", padx=(0, 8))
        self.dl_list = ctk.CTkScrollableFrame(pg, fg_color="transparent")
        self.dl_list.grid(row=1, column=0, sticky="nsew")
        self.empty = self._label(self.dl_list, "Ainda não há downloads.\nCole um link em «Novo download».", 13, DIM)
        self.empty.pack(pady=80)
        return pg

    # ------------------------------------------------------ página: definições --
    def _build_set(self):
        pg = ctk.CTkFrame(self.main, fg_color="transparent")
        self._label(pg, "Definições", 22, bold=True).pack(anchor="w", pady=(0, 14))
        c = ctk.CTkFrame(pg, fg_color=CARD, corner_radius=14)
        c.pack(fill="x")
        g = ctk.CTkFrame(c, fg_color="transparent")
        g.pack(fill="x", padx=18, pady=16)
        g.grid_columnconfigure(1, weight=1)

        default_out = os.path.join(os.path.expanduser("~"), "Videos", "YT Downloader")
        self.outdir = self.cfg.get("outdir", default_out)
        self._label(g, "Pasta de destino", 13, MUTED).grid(row=0, column=0, sticky="w", pady=7)
        self.dir_lbl = self._label(g, "", 13, anchor="w")
        self.dir_lbl.grid(row=0, column=1, sticky="ew", padx=14)
        self._btn(g, "Alterar", self._browse, 80).grid(row=0, column=2)
        self._btn(g, "Abrir", self._open_out, 70).grid(row=0, column=3, padx=(6, 0))
        self._refresh_dir()

        self._label(g, "Ligações por ficheiro", 13, MUTED).grid(row=1, column=0, sticky="w", pady=7)
        self.conns = self._menu(g, ["1", "4", "8", "16"], 80)
        self.conns.set(str(self.cfg.get("conns", 8)))
        self.conns.grid(row=1, column=1, sticky="w", padx=14)
        self._label(g, "Mais ligações = download repartido e mais rápido", 11, DIM).grid(
            row=1, column=1, sticky="w", padx=(110, 0))

        self._label(g, "Cookies do navegador", 13, MUTED).grid(row=2, column=0, sticky="w", pady=7)
        self.cookies = self._menu(g, BROWSERS, 110)
        self.cookies.set(self.cfg.get("cookies", "Nenhum"))
        self.cookies.grid(row=2, column=1, sticky="w", padx=14)
        self._label(g, "Limite de velocidade", 13, MUTED).grid(row=3, column=0, sticky="w", pady=7)
        self.limit = ctk.CTkEntry(g, width=90, height=34, corner_radius=10, fg_color=FIELD, border_width=0,
                                  placeholder_text="ex: 5M")
        if self.cfg.get("limit"):
            self.limit.insert(0, self.cfg["limit"])
        self.limit.grid(row=3, column=1, sticky="w", padx=14)

        self.v_archive = ctk.BooleanVar(value=self.cfg.get("archive", True))
        self.v_subs = ctk.BooleanVar(value=self.cfg.get("subs", False))
        self.v_thumb = ctk.BooleanVar(value=self.cfg.get("thumb", False))
        self.v_meta = ctk.BooleanVar(value=self.cfg.get("meta", False))
        sw = ctk.CTkFrame(c, fg_color="transparent")
        sw.pack(fill="x", padx=18, pady=(0, 16))
        self._switch(sw, "Saltar vídeos já descarregados", self.v_archive).grid(row=0, column=0, sticky="w", pady=5)
        self._switch(sw, "Legendas (pt, en)", self.v_subs).grid(row=0, column=1, sticky="w", padx=40, pady=5)
        self._switch(sw, "Miniatura no ficheiro", self.v_thumb).grid(row=1, column=0, sticky="w", pady=5)
        self._switch(sw, "Metadados e capítulos", self.v_meta).grid(row=1, column=1, sticky="w", padx=40, pady=5)
        self._label(c, "Miniatura e metadados obrigam o ffmpeg a reescrever o ficheiro (mais lento).", 11, DIM,
                    anchor="w").pack(fill="x", padx=18, pady=(0, 14))

        e = ctk.CTkFrame(pg, fg_color=CARD, corner_radius=14)
        e.pack(fill="x", pady=(12, 0))
        self.eng_info = self._label(e, "A carregar…", 12, MUTED, anchor="w", justify="left", wraplength=560)
        self.eng_info.pack(side="left", padx=18, pady=16)
        self._btn(e, "Atualizar motor", self._update_engine, 130).pack(side="right", padx=18)
        return pg

    # ------------------------------------------------------- ações simples --
    def _paste(self):
        try:
            txt = self.clipboard_get().strip()
        except Exception:
            return
        self.url.delete(0, "end")
        self.url.insert(0, txt)
        self._schedule()

    def _refresh_dir(self):
        self.dir_lbl.configure(text=short(self.outdir, 60))

    def _browse(self):
        d = filedialog.askdirectory(initialdir=self.outdir)
        if d:
            self.outdir = os.path.normpath(d)
            self._refresh_dir()

    def _open_out(self):
        os.makedirs(self.outdir, exist_ok=True)
        os.startfile(self.outdir) if IS_WIN else subprocess.Popen(["xdg-open", self.outdir])

    def reveal(self, t):
        try:
            if IS_WIN:
                subprocess.Popen(["explorer", t.outdir])
        except Exception:
            pass

    def _save_state(self):
        c = self.cfg
        c.update(mode=self.mode.get(), archive=self.v_archive.get(), subs=self.v_subs.get(),
                 thumb=self.v_thumb.get(), meta=self.v_meta.get(), cookies=self.cookies.get(),
                 limit=self.limit.get().strip(), outdir=self.outdir, conns=int(self.conns.get()),
                 par=int(self.par.get()))
        if self.mode.get() == "Vídeo":
            c.update(vquality=self.quality.get(), vformat=self.fmt.get())
        else:
            c.update(aquality=self.quality.get(), aformat=self.fmt.get())
        try:
            save_cfg(c)
        except (OSError, TypeError, ValueError) as e:
            self._report_storage_error("guardar as definições", e)
            return False
        self._storage_error_shown = False
        return True

    def _report_storage_error(self, action, error):
        if self._storage_error_shown:
            return
        messagebox.showerror(
            APP_NAME,
            f"Não foi possível {action}.\n\n{error}\n\n"
            "Verifique as permissões e o espaço disponível no disco."
        )
        self._storage_error_shown = True

    def _mode_changed(self, initial=False):
        if self.mode.get() == "Vídeo":
            self.quality.configure(values=list(VIDEO_QUALITIES))
            self.fmt.configure(values=VIDEO_FORMATS)
            q = self.cfg.get("vquality", "Full HD · 1080p") if initial else "Full HD · 1080p"
            f = self.cfg.get("vformat", "mp4") if initial else "mp4"
            self.quality.set(q if q in VIDEO_QUALITIES else "Full HD · 1080p")
            self.fmt.set(f if f in VIDEO_FORMATS else "mp4")
        else:
            self.quality.configure(values=list(AUDIO_QUALITIES))
            self.fmt.configure(values=AUDIO_FORMATS)
            q = self.cfg.get("aquality", "Melhor") if initial else "Melhor"
            f = self.cfg.get("aformat", "mp3") if initial else "mp3"
            self.quality.set(q if q in AUDIO_QUALITIES else "Melhor")
            self.fmt.set(f if f in AUDIO_FORMATS else "mp3")
        self._update_est()

    # ---------------------------------------------------------------- motor --
    def _load_engine(self):
        try:
            if os.path.isfile(ENGINE_ZIP):
                ref = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
                if os.path.getmtime(ENGINE_ZIP) > os.path.getmtime(ref):
                    sys.path.insert(0, ENGINE_ZIP)
            import yt_dlp
            import yt_dlp.utils
            import yt_dlp.version
            self.yt = yt_dlp
            self.msgq.put(("engine", yt_dlp.version.__version__))
        except Exception as e:
            self.msgq.put(("engine_err", str(e)))

    def _update_engine(self):
        self.eng_info.configure(text="A descarregar a versão mais recente do yt-dlp…")

        def work():
            try:
                os.makedirs(CFG_DIR, exist_ok=True)
                tmp = ENGINE_ZIP + ".part"
                with open(tmp, "wb") as f:
                    f.write(fetch_bytes(ENGINE_URL, 90))
                os.replace(tmp, ENGINE_ZIP)
                self.msgq.put(("eng_msg", "Motor atualizado. Reinicie o app para aplicar."))
            except Exception as e:
                self.msgq.put(("eng_msg", "Falha ao atualizar: " + str(e)))

        threading.Thread(target=work, daemon=True).start()

    # -------------------------------------------------------------- análise --
    def _schedule(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(700, self._analyze_now)

    def _analyze_now(self, force=False):
        self._job = None
        url = self.url.get().strip()
        if not re.match(r"https?://", url):
            if force and url:
                self.msg.configure(text="Cole um link válido (começa por http).", text_color=ACCENT)
            self.prev.grid_remove()
            self._analysis_url = ""
            return
        if not self.yt:
            self._job = self.after(500, lambda: self._analyze_now(force))
            return
        if url == self._analysis_url and not force:
            return
        self._analysis_url = url
        self.gen += 1
        gen = self.gen
        self.msg.configure(text="A analisar o link…", text_color=MUTED)
        pl = is_playlist_url(url)
        args = self._net_args()
        yt = self.yt

        def work():
            try:
                opts = yt.parse_options(args + ["--no-warnings"]).ydl_opts
                opts.update(quiet=True, skip_download=True, noplaylist=not pl, logger=None)
                if pl:
                    opts["extract_flat"] = "in_playlist"
                with yt.YoutubeDL(opts) as ydl:
                    d = ydl.extract_info(url, download=False)
                if not d:
                    raise RuntimeError("conteúdo indisponível ou privado")
                res = {"url": url, "title": d.get("title") or "Sem título",
                       "video_id": d.get("id"), "extractor": d.get("extractor_key") or d.get("extractor"),
                       "uploader": d.get("uploader") or d.get("channel") or "",
                       "dur": d.get("duration"), "views": d.get("view_count"), "thumb": d.get("thumbnail")}
                if d.get("_type") == "playlist":
                    ents = []
                    for e in (d.get("entries") or []):
                        if not e:
                            continue
                        vid = e.get("id")
                        u = e.get("url") or e.get("webpage_url")
                        if vid and not (u or "").startswith("http"):
                            u = f"https://www.youtube.com/watch?v={vid}"
                        ents.append({"id": vid, "title": e.get("title") or "?", "dur": e.get("duration"),
                                     "url": u, "extractor": e.get("ie_key") or e.get("extractor_key") or res["extractor"],
                                     "thumb": (f"https://i.ytimg.com/vi/{vid}/mqdefault.jpg" if vid else None)})
                    res.update(is_pl=True, entries=ents)
                    if ents and not res["thumb"]:
                        res["thumb"] = ents[0]["thumb"]
                else:
                    fm = []
                    for f in d.get("formats", []):
                        if f.get("vcodec") == "none" and f.get("acodec") == "none":
                            continue
                        fm.append({"h": f.get("height"), "vc": f.get("vcodec") not in (None, "none"),
                                   "ac": f.get("acodec") not in (None, "none"),
                                   "sz": f.get("filesize") or f.get("filesize_approx"), "tbr": f.get("tbr")})
                    res.update(is_pl=False, fmts=fm, maxh=max([f["h"] for f in fm if f["h"]] or [0]))
                    res["_download_info"] = d
                self.msgq.put(("analysis", gen, res))
            except Exception as e:
                self.msgq.put(("analysis_err", gen, str(e).replace("ERROR: ", "").splitlines()[0][:200]))

        threading.Thread(target=work, daemon=True).start()

    def _show_preview(self, r):
        self.cur = r
        self.msg.configure(text="")
        self.p_title.configure(text=short(r["title"], 120))
        if r["is_pl"]:
            n = len(r["entries"])
            self.p_meta.configure(text=f"Playlist  ·  {n} vídeos" + (f"  ·  {r['uploader']}" if r["uploader"] else ""))
        else:
            bits = [b for b in (r["uploader"], fmt_time(r["dur"]), fmt_views(r["views"]),
                                f"até {r['maxh']}p" if r.get("maxh") else "") if b]
            self.p_meta.configure(text="  ·  ".join(bits))
        self.big.configure(image=None, text="A carregar…", text_color=DIM)
        if r.get("thumb"):
            self._load_thumb(r["thumb"], r["url"], (288, 162), self.big)
        for w in self.pl_list.winfo_children():
            w.destroy()
        self.pl_vars = []
        self.rows_pending = []
        if r["is_pl"]:
            self.pl_box.grid()
            self.rows_pending = list(enumerate(r["entries"][:500]))
            self._fill_rows()
        else:
            self.pl_box.grid_remove()
        try:
            self.pl_list._parent_canvas.yview_moveto(0)
        except Exception:
            pass
        self.prev.master.grid_rowconfigure(3, weight=1 if r["is_pl"] else 0)
        self.prev.grid(sticky="nsew" if r["is_pl"] else "new")
        self.prev.grid()
        self._update_est()

    def _fill_rows(self):
        batch, self.rows_pending = self.rows_pending[:14], self.rows_pending[14:]
        for i, e in batch:
            v = ctk.BooleanVar(value=True)
            v.trace_add("write", lambda *_: self._update_est())
            self.pl_vars.append(v)
            row = ctk.CTkFrame(self.pl_list, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkCheckBox(row, text="", variable=v, width=22, checkbox_width=20, checkbox_height=20,
                            fg_color=ACCENT, hover_color=ACCENT_H).pack(side="left", padx=(6, 4))
            th = ctk.CTkLabel(row, text="", width=80, height=45, fg_color=FIELD, corner_radius=6)
            th.pack(side="left", padx=6)
            key = e["id"] or f"e{i}"
            if e.get("thumb"):
                self._load_thumb(e["thumb"], key, (80, 45), th)
            ctk.CTkLabel(row, text=f"{i + 1:02d}", width=28, text_color=DIM, font=ctk.CTkFont(FONT, 11)).pack(side="left")
            ctk.CTkLabel(row, text=short(e["title"], 70), anchor="w", text_color=TEXT,
                         font=ctk.CTkFont(FONT, 12)).pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(row, text=fmt_time(e["dur"]), text_color=MUTED, font=ctk.CTkFont(FONT, 11)).pack(
                side="right", padx=10)
        self._update_est()
        if self.rows_pending:
            self.after(15, self._fill_rows)

    def _select_all(self, val):
        for v in self.pl_vars:
            v.set(val)

    def _load_thumb(self, url, key, size, label=None):
        def work():
            try:
                data = fetch_bytes(url)
                self.msgq.put(("thumb", key, data, size, label))
            except Exception:
                self.msgq.put(("thumb_err", size, label))
        self.pool.submit(work)

    def _thumbnail_failed(self, size, label):
        if label is not None and label.winfo_exists():
            label.configure(image=None,
                            text="▶" if size[0] <= 100 else "Miniatura indisponível",
                            text_color=DIM)

    # estimativa de tamanho
    def _update_est(self):
        r = self.cur
        if not r:
            return
        if r["is_pl"]:
            n = sum(1 for v in self.pl_vars if v.get())
            self.pl_count.configure(text=f"{n} de {len(r['entries'])} selecionados")
            self.go.configure(text=f"Baixar {n} vídeo{'s' if n != 1 else ''}" if n else "Selecione vídeos",
                              state="normal" if n else "disabled")
            self.est.configure(text="")
            return
        self.go.configure(text="Baixar áudio" if self.mode.get() == "Áudio" else "Baixar vídeo", state="normal")
        size = self._estimate(r)
        self.est.configure(text=f"≈ {fmt_size(size)}" if size else "")

    def _estimate(self, r):
        dur = r.get("dur") or 0

        def sz(f):
            return f["sz"] or (f["tbr"] * 125 * dur if f.get("tbr") and dur else 0)

        fm = r.get("fmts", [])
        auds = [f for f in fm if f["ac"] and not f["vc"]]
        best_a = max(auds, key=lambda f: f["tbr"] or 0, default=None)
        if self.mode.get() == "Áudio":
            return sz(best_a) if best_a else 0
        h = VIDEO_QUALITIES.get(self.quality.get())
        vids = [f for f in fm if f["vc"] and (h is None or (f["h"] or 0) <= h)]
        if not vids:
            return 0
        best = max(vids, key=lambda f: ((f["h"] or 0), f["tbr"] or 0))
        total = sz(best)
        if not best["ac"] and best_a:
            total += sz(best_a)
        return total

    # ------------------------------------------------------------- opções ---
    def _net_args(self):
        a = []
        b = self.cookies.get() if hasattr(self, "cookies") else "Nenhum"
        if b and b != "Nenhum":
            a += ["--cookies-from-browser", b]
        for _, runtime in js_runtimes():
            a += ["--js-runtimes", runtime]
        return a

    _port = 16800

    def build_args(self, snap, outdir, tmpl, archive, fast, base):
        video, fmt, q = snap["video"], snap["fmt"], snap["quality"]
        a = ["-i", "-P", outdir, "--windows-filenames", "--retries", "10", "--fragment-retries", "10",
             "--no-mtime", "--no-playlist", "-o", tmpl, "--socket-timeout", "25"]
        if self.ffmpeg:
            a += ["--ffmpeg-location", self.ffmpeg]
        a += self._net_args()
        conns = snap["conns"]
        if fast and self.aria and conns > 1:
            App._port += 1
            a += ["--downloader", "https:aria2c", "--downloader", "http:aria2c", "--downloader-args",
                  f"aria2c:-x{conns} -s{conns} --enable-rpc=true --rpc-listen-port={App._port} "
                  f"--rpc-listen-all=false --rpc-secret={secrets.token_hex(16)} "
                  f"--stop-with-process={os.getpid()}"]
        else:
            a += ["-N", "8", "--http-chunk-size", "10M"]
        if archive:
            a += ["--download-archive", os.path.join(base, "arquivo_baixados.txt")]
        if snap["limit"]:
            a += ["--limit-rate", snap["limit"]]
        if video:
            h = VIDEO_QUALITIES.get(q)
            sel = "bv*+ba/b" if h is None else f"bv*[height<={h}]+ba/b[height<={h}]"
            sort = "res,vcodec:h264,ext:mp4:m4a" if fmt == "mp4" else "res"
            a += ["-f", sel, "-S", sort, "--merge-output-format", fmt]
            if snap["subs"]:
                a += ["--write-subs", "--write-auto-subs", "--sub-langs", "pt,en"]
                if fmt in ("mp4", "mkv"):
                    a += ["--embed-subs"]
            if snap["thumb"]:
                a += ["--convert-thumbnails", "jpg"]
                a += ["--embed-thumbnail"] if fmt in ("mp4", "mkv") else ["--write-thumbnail"]
            if snap["meta"]:
                a += ["--embed-metadata", "--embed-chapters"]
        else:
            a += ["-f", "ba/b", "-x", "--audio-format", fmt]
            if fmt not in ("flac", "wav"):
                a += ["--audio-quality", AUDIO_QUALITIES.get(q, "0")]
            if snap["thumb"] and fmt in ("mp3", "m4a", "flac"):
                a += ["--convert-thumbnails", "jpg", "--embed-thumbnail"]
            if snap["meta"]:
                a += ["--embed-metadata"]
        return a

    # --------------------------------------------------------------- fila ----
    def _enqueue(self):
        r = self.cur
        if not r:
            return
        if not self.yt:
            self.msg.configure(text="A preparar… tente novamente dentro de instantes.", text_color=ACCENT)
            return
        if not self.ffmpeg:
            messagebox.showwarning(APP_NAME, "ffmpeg interno em falta (pasta «bin»). Reinstale o app.")
            return
        try:
            os.makedirs(self.outdir, exist_ok=True)
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Não foi possível criar a pasta:\n{e}")
            return
        self._save_state()
        snap = {"video": self.mode.get() == "Vídeo", "fmt": self.fmt.get(), "quality": self.quality.get(),
                "conns": int(self.conns.get()), "limit": self.limit.get().strip(), "subs": self.v_subs.get(),
                "thumb": self.v_thumb.get(), "meta": self.v_meta.get()}
        new = []
        known = {
            video_key(t.url, t.spec.get("video_id"), t.spec.get("extractor"))
            for t in self.tasks if t.state != "cancelled"
        }
        duplicates = 0

        def append_if_new(spec, download_info=None):
            key = video_key(spec["url"], spec.get("video_id"), spec.get("extractor"))
            if key in known:
                return False
            known.add(key)
            new.append(self._make_task(spec, download_info))
            return True

        if r["is_pl"]:
            folder = os.path.join(self.outdir, safe_name(r["title"]))
            os.makedirs(folder, exist_ok=True)
            arch = self.v_archive.get()
            for i, (e, v) in enumerate(zip(r["entries"], self.pl_vars)):
                if not v.get() or not e.get("url"):
                    continue
                tmpl = f"{i + 1:03d} - %(title)s.%(ext)s"
                if not append_if_new({
                    "url": e["url"], "title": e["title"], "outdir": folder, "base": self.outdir,
                    "tmpl": tmpl, "archive": arch, "snap": snap,
                    "video_id": e.get("id"), "extractor": e.get("extractor") or r.get("extractor"),
                    "thumb_key": e["id"] or f"e{i}", "thumb_url": e.get("thumb")}):
                    duplicates += 1
        else:
            if not append_if_new({
                "url": r["url"], "title": r["title"], "outdir": self.outdir, "base": self.outdir,
                "tmpl": "%(title)s [%(id)s].%(ext)s", "archive": self.v_archive.get(), "snap": snap,
                "estimated_size": self._estimate(r) or None,
                "video_id": r.get("video_id"), "extractor": r.get("extractor"),
                "thumb_key": r["url"], "thumb_url": r.get("thumb")},
                    r.get("_download_info")):
                duplicates += 1
        if not new:
            message = ("Todos os vídeos selecionados já constam na fila de downloads."
                       if r["is_pl"] else "Este vídeo já consta na fila de downloads.")
            self.msg.configure(text=message,
                               text_color=MUTED)
            return
        self.empty.pack_forget()
        self.tasks += new
        for t in new:
            t.row = TaskRow(self, self.dl_list, t)
        self._badge()
        text = f"✔ {len(new)} download{'s' if len(new) > 1 else ''} adicionado{'s' if len(new) > 1 else ''}."
        if duplicates:
            text += f" {duplicates} duplicado(s) ignorado(s)."
        self.msg.configure(text=text, text_color=OK)
        self._save_queue()
        self._show("dl")
        self._pump()

    def _make_task(self, spec, download_info=None):
        estimated_size = spec.get("estimated_size")
        small_file = (isinstance(estimated_size, (int, float))
                      and 0 <= estimated_size < ARIA2_MIN_SIZE)
        first_fast = not small_file
        build = [self.build_args(spec["snap"], spec["outdir"], spec["tmpl"], spec["archive"], fast,
                                 spec["base"]) for fast in (first_fast, not first_fast)]
        return Task(spec, *build, download_info)

    def _save_queue(self):
        try:
            save_queue([{"spec": t.spec, "err": t.err,
                         "state": "queued" if t.state == "running" else t.state}
                        for t in self.tasks[-500:]])
        except (OSError, TypeError, ValueError) as e:
            self._report_storage_error("guardar a fila de downloads", e)
            return False
        self._storage_error_shown = False
        return True

    def _restore_queue(self):
        """Repõe a lista da sessão anterior; o que não terminou volta para a fila."""
        texts = {"done": "✔ Concluído", "cancelled": "Cancelado"}
        try:
            saved = load_queue()
        except (OSError, ValueError) as e:
            self._startup_warnings.append(f"Não foi possível recuperar a fila: {e}")
            self.msg.configure(text="  ·  ".join(self._startup_warnings), text_color=ACCENT)
            return
        invalid, duplicates = 0, 0
        known = set()
        for item in saved:
            try:
                spec = item["spec"]
                state = item.get("state", "queued")
                key = video_key(spec["url"], spec.get("video_id"), spec.get("extractor"))
                if state != "cancelled":
                    if key in known:
                        duplicates += 1
                        continue
                    known.add(key)
                t = self._make_task(spec)
                t.err = item.get("err", "")
                t.row = TaskRow(self, self.dl_list, t)
                if state in ("done", "cancelled", "error"):
                    t.row.set(state, texts.get(state) or "Erro: " + short(t.err or "falha no download", 90))
                else:
                    t.row.set("queued", "Na fila (retomado)")
                self.tasks.append(t)
                url = t.spec.get("thumb_url")
                if url:
                    self._load_thumb(url, t.thumb_key, (96, 54), t.row.img)
            except Exception:
                invalid += 1
        if invalid:
            self._startup_warnings.append(f"{invalid} item(ns) inválido(s) foram ignorados na fila.")
        if duplicates:
            self._startup_warnings.append(f"{duplicates} download(s) duplicado(s) foram removidos da fila.")
        if invalid or duplicates:
            self.msg.configure(text="  ·  ".join(self._startup_warnings),
                               text_color=ACCENT if invalid else MUTED)
        if self.tasks:
            self.empty.pack_forget()
            self._badge()
            if any(t.state == "queued" for t in self.tasks):
                self._show("dl")

    def remove_task(self, t):
        if t.row:
            t.row.f.destroy()
        if t in self.tasks:
            self.tasks.remove(t)
        if not self.tasks:
            self.empty.pack(pady=80)
        self._badge()
        self._save_queue()

    def retry_task(self, t):
        if t.state != "error":
            return
        t.cancel = False
        t.err = ""
        t.row.set("queued", "Na fila para nova tentativa")
        self._save_queue()
        self._pump()

    def _clear_done(self):
        for t in [t for t in self.tasks if t.state in ("done", "cancelled", "error")]:
            self.remove_task(t)

    def _cancel_all(self):
        for t in self.tasks:
            if t.state in ("queued", "running"):
                self.cancel_task(t)

    def cancel_task(self, t):
        if t.state == "queued":
            t.cancel = True
            t.row.set("cancelled", "Cancelado")
            self._badge()
            self._save_queue()
        elif t.state == "running" and not t.cancel:
            t.cancel = True
            t.row.status.configure(text="A cancelar…", text_color=MUTED)
            t.row.btn.configure(text="A cancelar…", state="disabled")

    def _badge(self):
        n = sum(1 for t in self.tasks if t.state in ("queued", "running"))
        self.nav["dl"].configure(text="☰   Downloads" + (f"  ({n})" if n else ""))

    def _pump(self):
        if not self.yt:       # o motor ainda está a carregar
            return
        try:
            limit = int(self.par.get())
        except ValueError:
            limit = 3
        running = sum(1 for t in self.tasks if t.state == "running")
        for t in self.tasks:
            if running >= limit:
                break
            if t.state == "queued" and not t.cancel:
                t.state = "running"
                t.row.set("running", "A iniciar…")
                threading.Thread(target=self._run_task, args=(t,), daemon=True).start()
                running += 1

    # ------------------------------------------------------------ trabalho ---
    def _aria_monitor(self, t, port, secret, stop, attempt):
        """Calcula o progresso agregado em bytes, incluindo transferências concluídas."""
        url = f"http://127.0.0.1:{port}/jsonrpc"
        token = f"token:{secret}"
        keys = ["gid", "status", "completedLength", "totalLength", "downloadSpeed"]
        downloads = {}

        def rpc(method, params):
            body = json.dumps({"jsonrpc": "2.0", "id": "1", "method": method,
                               "params": params}).encode()
            req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=2) as response:
                return json.loads(response.read().decode()).get("result") or []

        while not stop.wait(0.35):
            if t.cancel:
                self._kill_aria(port, secret)
                continue
            try:
                active = rpc("aria2.tellActive", [token, keys])
                stopped = rpc("aria2.tellStopped", [token, 0, 100, keys])
            except Exception:
                continue
            speed = 0
            for item in active:
                gid = item.get("gid")
                if gid:
                    downloads[gid] = (int(item.get("completedLength") or 0),
                                      int(item.get("totalLength") or 0))
                speed += int(item.get("downloadSpeed") or 0)
            for item in stopped:
                if item.get("status") == "complete" and item.get("gid"):
                    downloads[item["gid"]] = (int(item.get("completedLength") or 0),
                                              int(item.get("totalLength") or 0))
            got = sum(completed for completed, _ in downloads.values())
            total = sum(size for _, size in downloads.values())
            frac = min(got / total, 1.0) if total else None
            if frac == 1.0:
                continue
            eta = (total - got) / speed if total and speed else None
            self.msgq.put(("tprog", t.id, attempt, frac, speed, eta, got, total or None))

    def _kill_aria(self, port, secret):
        try:
            body = json.dumps({"jsonrpc": "2.0", "id": "1", "method": "aria2.forceShutdown",
                               "params": [f"token:{secret}"]}).encode()
            urllib.request.urlopen(urllib.request.Request(
                f"http://127.0.0.1:{port}/jsonrpc", data=body, headers={"Content-Type": "application/json"}), timeout=2)
        except Exception:
            pass

    @staticmethod
    def _rpc_of(args):
        """(porta, palavra-passe) do aria2c presentes nos argumentos, ou None."""
        m = re.search(r"--rpc-listen-port=(\d+).*?--rpc-secret=(\w+)", " ".join(args))
        return (int(m.group(1)), m.group(2)) if m else None

    def _run_task(self, t):
        yt, put = self.yt, self.msgq.put
        attempts = [t.args] + ([t.args_fb] if t.args_fb and t.args_fb != t.args else [])
        for ai, args in enumerate(attempts):
            if t.cancel:
                put(("tstate", t.id, "cancelled", "Cancelado"))
                return
            t.progress_attempt += 1
            attempt = t.progress_attempt
            if ai:
                put(("tprog_reset", t.id, attempt))
            t.err = ""
            st = {"last": 0.0, "formats": None, "file_indices": {}, "used_indices": set(), "files": {}}
            rpc = self._rpc_of(args)

            class Log:
                def debug(s, m):
                    if "Destination" in m or m.startswith("[Merger]"):
                        put(("log", f"[{short(t.title, 30)}] {m}"))

                def info(s, m):
                    pass

                def warning(s, m):
                    put(("log", f"[{short(t.title, 30)}] AVISO: {m}"))

                def error(s, m):
                    t.err = m.replace("ERROR: ", "")
                    put(("log", f"[{short(t.title, 30)}] ERRO: {m}"))

            def hook(d, st=st):
                if t.cancel:
                    raise yt.utils.DownloadCancelled()
                status = d.get("status")
                if status not in ("downloading", "finished"):
                    return
                now = time.monotonic()
                if status != "finished" and now - st["last"] < 0.2:
                    return
                st["last"] = now
                info = d.get("info_dict") or {}
                if st["formats"] is None:
                    st["formats"] = info.get("requested_formats") or [info]
                    st["files"] = {
                        index: [0, fmt.get("filesize") or fmt.get("filesize_approx")]
                        for index, fmt in enumerate(st["formats"])
                    }
                name = d.get("filename") or info.get("format_id") or "download"
                if name not in st["file_indices"]:
                    format_id = info.get("format_id")
                    index = next((i for i, fmt in enumerate(st["formats"])
                                  if fmt.get("format_id") == format_id and i not in st["used_indices"]), None)
                    if index is None:
                        index = next((i for i in range(len(st["formats"]))
                                      if i not in st["used_indices"]), len(st["formats"]))
                    st["file_indices"][name] = index
                    st["used_indices"].add(index)
                    st["files"].setdefault(index, [0, None])
                index = st["file_indices"][name]
                downloaded = int(d.get("downloaded_bytes") or 0)
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or st["files"][index][1]
                if status == "finished":
                    total = total or downloaded
                    downloaded = total or downloaded
                st["files"][index] = [downloaded, total]

                expected_total = len(st["formats"])
                frac, got, total_bytes = weighted_progress(st["files"], expected_total)
                if not rpc:
                    put(("tprog", t.id, attempt, frac, d.get("speed"), d.get("eta"), got, total_bytes))

            def pp(d):
                if t.cancel:
                    raise yt.utils.DownloadCancelled()
                if d["status"] == "started":
                    n = d.get("postprocessor", "")
                    txt = "A juntar vídeo e áudio…" if "Merg" in n else \
                        "A converter o áudio…" if "Audio" in n else "A finalizar…"
                    put(("tstage", t.id, txt))

            stop = threading.Event()
            if rpc:
                threading.Thread(target=self._aria_monitor, args=(t, *rpc, stop, attempt), daemon=True).start()
            try:
                opts = yt.parse_options(args).ydl_opts
                opts.update(quiet=True, noprogress=True, logger=Log(), progress_hooks=[hook],
                            postprocessor_hooks=[pp])
                put(("tstage", t.id, "A preparar o download…"))
                with yt.YoutubeDL(opts) as ydl:
                    info = t.download_info
                    t.download_info = None
                    if info is not None and time.monotonic() - t.download_info_time < DOWNLOAD_INFO_TTL:
                        try:
                            ydl.process_ie_result(info, download=True)
                            rc = 0
                        except yt.utils.DownloadError:
                            t.err = ""
                            put(("log", f"[{short(t.title, 30)}] A atualizar informações do vídeo…"))
                            rc = ydl.download([t.url])
                    else:
                        rc = ydl.download([t.url])
                stop.set()
            except Exception as e:
                stop.set()
                if t.cancel or e.__class__.__name__ == "DownloadCancelled":
                    put(("tstate", t.id, "cancelled", "Cancelado"))
                    return
                t.err = str(e)
                rc = 1
            if t.cancel:
                put(("tstate", t.id, "cancelled", "Cancelado"))
                return
            if rc == 0:
                put(("tstate", t.id, "done", "✔ Concluído"))
                return
            if not t.err:
                t.err = f"O yt-dlp terminou com o código {rc} sem fornecer detalhes."
            if ai + 1 < len(attempts):
                put(("log", f"[{short(t.title, 30)}] A repetir com o downloader alternativo…"))
        put(("tstate", t.id, "error", "Erro: " + short(t.err or "falha no download", 90)))

    # --------------------------------------------------------- mensagens -----
    def _task(self, tid):
        for t in self.tasks:
            if t.id == tid:
                return t
        return None

    def _poll(self):
        try:
            for _ in range(80):
                m = self.msgq.get_nowait()
                k = m[0]
                if k == "engine":
                    js = [name for name, _ in js_runtimes()]
                    self.eng_info.configure(text=f"Motor yt-dlp {m[1]}  ·  ffmpeg {'✔' if self.ffmpeg else '✘'}  ·  "
                                                 f"aria2c {'✔' if self.aria else '✘'}  ·  JavaScript: "
                                                 f"{', '.join(js) if js else 'nenhum (instale Node.js ou Deno para qualidades máximas)'}")
                elif k == "engine_err":
                    self.eng_info.configure(text="Motor de download indisponível.", text_color=ACCENT)
                elif k == "eng_msg":
                    self.eng_info.configure(text=m[1])
                elif k == "analysis" and m[1] == self.gen:
                    self._show_preview(m[2])
                elif k == "analysis_err" and m[1] == self.gen:
                    self.cur = None
                    self.prev.grid_remove()
                    self.msg.configure(text="Não foi possível ler o link: " + m[2], text_color=ACCENT)
                    self._analysis_url = ""
                elif k == "thumb":
                    _, key, data, size, label = m
                    try:
                        img = Image.open(io.BytesIO(data)).convert("RGB")
                        img.thumbnail(size)
                        ci = ctk.CTkImage(img, size=img.size)
                        small = img.copy()
                        small.thumbnail((96, 54))
                        self.thumbs[key] = ctk.CTkImage(small, size=small.size)
                        if label is not None and label.winfo_exists():
                            label.configure(image=ci, text="")
                    except Exception:
                        self._thumbnail_failed(size, label)
                elif k == "thumb_err":
                    _, size, label = m
                    self._thumbnail_failed(size, label)
                elif k == "tprog":
                    _, tid, attempt, frac, speed, eta, got, tot = m
                    t = self._task(tid)
                    if t and t.row and t.state == "running" and not t.cancel \
                            and t.progress_attempt == attempt:
                        bits = [f"A baixar {frac * 100:.0f}%" if frac is not None else "A baixar"]
                        if speed:
                            bits.append(fmt_speed(speed))
                        if got and tot:
                            bits.append(f"{fmt_size(got)} / {fmt_size(tot)}")
                        elif got:
                            bits.append(fmt_size(got))
                        if eta is not None:
                            bits.append(f"faltam {fmt_time(eta)}")
                        t.row.set("running", "  ·  ".join(bits), frac)
                elif k == "tprog_reset":
                    t = self._task(m[1])
                    if t and t.row and t.state == "running" and not t.cancel \
                            and t.progress_attempt == m[2]:
                        t.row.set("running", "A tentar com o downloader alternativo…")
                elif k == "tstage":
                    t = self._task(m[1])
                    if t and t.row and t.state == "running" and not t.cancel:
                        t.row.set("running", m[2])
                elif k == "tstate":
                    t = self._task(m[1])
                    if t and t.row:
                        t.row.set(m[2], m[3])
                        self._badge()
                        self._save_queue()
                        self._pump()
        except queue.Empty:
            pass
        self._pump()
        self.after(70, self._poll)

    def _on_close(self):
        active = [t for t in self.tasks if t.state in ("queued", "running")]
        if active and not messagebox.askyesno(
                APP_NAME, f"Há {len(active)} download(s) por terminar. "
                          "Serão retomados quando voltar a abrir o app.\n\nSair?"):
            return
        if active and not self._save_queue() and not messagebox.askyesno(
                APP_NAME, "A fila não pôde ser guardada. Os downloads ativos não serão retomados "
                          "ao reabrir o app.\n\nSair mesmo assim?"):
            return
        running = [t for t in self.tasks if t.state == "running"]
        for t in self.tasks:
            t.cancel = True
        for t in running:
            rpc = self._rpc_of(t.args)
            if rpc:
                self._kill_aria(*rpc)
        self._save_state()
        self.destroy()
        os._exit(0)


if __name__ == "__main__" and "--selftest" in sys.argv:
    os.makedirs(CFG_DIR, exist_ok=True)
    out = []
    try:
        import yt_dlp
        import yt_dlp.version
        out.append("yt-dlp " + yt_dlp.version.__version__)
        out.append("ffmpeg " + (find_tool("ffmpeg") or "NAO ENCONTRADO"))
        out.append("aria2c " + (find_tool("aria2c") or "NAO ENCONTRADO"))
        out.append("deno " + (find_tool("deno") or "NAO ENCONTRADO"))
        js = [a for _, runtime in js_runtimes() for a in ("--js-runtimes", runtime)]
        o = yt_dlp.parse_options(["--no-playlist"] + js).ydl_opts
        o.update(quiet=True, skip_download=True)
        with yt_dlp.YoutubeDL(o) as y:
            d = y.extract_info(sys.argv[sys.argv.index("--selftest") + 1], download=False)
        out.append("titulo: " + str(d.get("title")))
        out.append("altura maxima: " + str(max((f.get("height") or 0) for f in d.get("formats", []))))
    except Exception as e:
        out.append("ERRO: " + repr(e))
    open(os.path.join(CFG_DIR, "selftest.txt"), "w", encoding="utf-8").write("\n".join(out))
    sys.exit(0)

if __name__ == "__main__":
    try:
        app = App()
        app.protocol("WM_DELETE_WINDOW", app._on_close)
        app.mainloop()
    except Exception:
        import traceback
        os.makedirs(CFG_DIR, exist_ok=True)
        with open(os.path.join(CFG_DIR, "erro.log"), "w", encoding="utf-8") as _f:
            traceback.print_exc(file=_f)
        raise
