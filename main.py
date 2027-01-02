"""LCG Jukebox - versi PC (Windows)
Pemutar musik bertema LCG Jukebox. Format: mp3, wav, flac, ogg.
Jalankan:  python main.py
"""
import base64
import bisect
import hashlib
import re
import urllib.parse
import urllib.request
import io
import json
import sys
import os
import queue
import random
import subprocess
import threading
import time
import traceback
import tkinter as tk
import tkinter.font as tkfont
from tkinter import colorchooser, filedialog, messagebox, simpledialog

import numpy as np
import sounddevice as sd
import soundfile as sf
from mutagen import File as MutagenFile
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, ID3, ID3NoHeaderError
from mutagen.oggvorbis import OggVorbis
from PIL import Image, ImageTk

VERSI = "V1.0"
EXT = (".mp3", ".wav", ".flac", ".ogg")
CONFIG = os.path.join(os.path.expanduser("~"), ".lcgjukebox_pc.json")

def folder_aplikasi():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


SKIN_DIR = os.path.join(folder_aplikasi(), "Skin")  # C:\Program Files (x86)\Jukebox-PC\Skin
SKIN_CADANGAN = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                             "Jukebox-PC", "Skin")
APPDATA_JB = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "Jukebox-PC")
LIRIK_DIR = os.path.join(folder_aplikasi(), "Lirik")
LIRIK_CADANGAN = os.path.join(APPDATA_JB, "lyrics")
MERAH_MENU = "#ff3b3b"
KUNCI_TRANSPARAN = "#010203"  # warna 'tembus pandang' untuk sudut menu popup (Windows)
ART_DIR = os.path.join(folder_aplikasi(), "Album Art")
ART_CADANGAN = os.path.join(APPDATA_JB, "art")

_FOLDER_TULIS = {}


def folder_tulis(utama, cadangan):
    """Folder penyimpanan di folder aplikasi (C:\\Program Files (x86)\\Jukebox-PC\\...).
    Bila tidak bisa ditulis, dipakai folder cadangan di AppData."""
    if utama in _FOLDER_TULIS:
        return _FOLDER_TULIS[utama]
    for d in (utama, cadangan):
        try:
            os.makedirs(d, exist_ok=True)
            uji = os.path.join(d, ".uji")
            with open(uji, "w") as f:
                f.write("x")
            os.remove(uji)
            _FOLDER_TULIS[utama] = d
            return d
        except Exception:
            continue
    _FOLDER_TULIS[utama] = cadangan
    return cadangan


def berkas_data(utama, cadangan, nama):
    """Path berkas: yang sudah ada (folder aplikasi dulu, lalu cadangan), atau lokasi tulis."""
    for d in (utama, cadangan):
        p = os.path.join(d, nama)
        if os.path.exists(p):
            return p
    return os.path.join(folder_tulis(utama, cadangan), nama)


def hapus_berkas_data(utama, cadangan, nama):
    for d in (utama, cadangan):
        try:
            os.remove(os.path.join(d, nama))
        except FileNotFoundError:
            pass

KUNCI = ("bg", "head", "head_fg", "panel", "text", "border", "btn", "btn_fg", "volbtn",
         "lit", "unlit", "trough", "wave_bg", "wave_fg", "thumb", "sel_bg", "sel_fg",
         "dot_off")


def S(*nilai):
    return dict(zip(KUNCI, nilai))


def kontras(warna):
    """Warna teks (putih/hitam) yang terbaca di atas warna latar tertentu."""
    h = warna.lstrip("#")
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except Exception:
        return "#ffffff"
    return "#ffffff" if (0.299 * r + 0.587 * g + 0.114 * b) < 150 else "#111111"


#      bg        head      head_fg   panel     text      border    btn       btn_fg    volbtn
#      lit       unlit     trough    wave_bg   wave_fg   thumb     sel_bg    sel_fg    dot_off
SKIN_ASLI = S("#b4bfee", "#1a2a6c", "#ffffff", "#e6ebfb", "#1a2a6c", "#1a2a6c", "#d62f2f",
              "#ffffff", "#7fe5d4", "#30c040", "#4a5380", "#8d97c7", "#1a2a6c", "#ffffff",
              "#6b7fc9", "#1a2a6c", "#ffffff", "#d62f2f")

SKINS_KLASIK = {
    "Klasik LCG": SKIN_ASLI,
    "Klasik Winamp": S("#2b2b2b", "#101010", "#00e000", "#0c0c0c", "#00e000", "#6a6a6a",
                       "#4a4a4a", "#e6e6e6", "#5a5a5a", "#00e000", "#25472a", "#3c3c3c",
                       "#000000", "#00ff00", "#1a1a1a", "#0a3a8f", "#ffffff", "#7a1c1c"),
    "Klasik Kayu": S("#c19a6b", "#4a2c14", "#f5deb3", "#f3e5c8", "#3b2412", "#4a2c14",
                     "#a0331f", "#ffffff", "#d9b36c", "#5a9e3c", "#6b5a46", "#9b7b52",
                     "#2a1a0e", "#f5deb3", "#7a5230", "#4a2c14", "#f5deb3", "#a0331f"),
    "Klasik Windows": S("#c0c0c0", "#000080", "#ffffff", "#ffffff", "#000000", "#808080",
                        "#d4d0c8", "#000000", "#d4d0c8", "#00a000", "#808080", "#a0a0a0",
                        "#000000", "#00ff00", "#808080", "#000080", "#ffffff", "#800000"),
    "Klasik Hitam Emas": S("#1a1a1a", "#000000", "#d4af37", "#2a2a2a", "#e8c860", "#d4af37",
                           "#8b0000", "#f5e6b3", "#d4af37", "#e6c200", "#4d4320", "#3a3a3a",
                           "#000000", "#d4af37", "#333333", "#d4af37", "#000000", "#8b0000"),
}

SKINS_MODERN = {
    "Modern Ungu": S("#2b1838", "#1c0f26", "#ffffff", "#432a52", "#f1e6f7", "#6b4580",
                     "#ff7a1a", "#ffffff", "#6b4580", "#3ddc84", "#5d4a6b", "#5b4170",
                     "#190d22", "#4aa8ff", "#5b4170", "#ff7a1a", "#ffffff", "#7a5a8a"),
    "Modern Midnight": S("#0f172a", "#0b1020", "#e2e8f0", "#1e293b", "#e2e8f0", "#334155",
                         "#6366f1", "#ffffff", "#334155", "#22d3ee", "#334155", "#334155",
                         "#0b1020", "#22d3ee", "#334155", "#6366f1", "#ffffff", "#475569"),
    "Modern Terang": S("#eef2f7", "#ffffff", "#1f2937", "#ffffff", "#1f2937", "#cbd5e1",
                       "#2563eb", "#ffffff", "#e2e8f0", "#16a34a", "#cbd5e1", "#cbd5e1",
                       "#f1f5f9", "#2563eb", "#e2e8f0", "#2563eb", "#ffffff", "#94a3b8"),
    "Modern Sunset": S("#2d1b2e", "#1d1020", "#ffe8d6", "#4a2c3a", "#ffe8d6", "#8a4a5a",
                       "#ff6b35", "#ffffff", "#8a4a5a", "#ffd166", "#6a4350", "#6a4350",
                       "#1d1020", "#ff9f68", "#6a4350", "#ff6b35", "#ffffff", "#8a5a66"),
    "Modern Mint": S("#d8f3ec", "#0f766e", "#ffffff", "#f0fdfa", "#134e4a", "#0f766e",
                     "#0d9488", "#ffffff", "#99f6e4", "#16a34a", "#5eaaa0", "#99d5c9",
                     "#0f766e", "#ffffff", "#5eead4", "#0f766e", "#ffffff", "#b91c1c"),
    "Modern Merah Hitam": S("#121212", "#000000", "#ffffff", "#1e1e1e", "#f5f5f5", "#3a3a3a",
                            "#e11d48", "#ffffff", "#2d2d2d", "#22c55e", "#3a3a3a", "#333333",
                            "#000000", "#e11d48", "#262626", "#e11d48", "#ffffff", "#555555"),
}


def pakai_skin(d):
    """Terapkan skin: mengisi warna-warna global yang dipakai saat UI dibuat."""
    global BG, HEAD, HEAD_FG, PANEL, TEXT, BORDER, BTN, BTN_FG, VOLBTN, LIT, UNLIT
    global TROUGH, WAVE_BG, WAVE_FG, THUMB_BG, SEL_BG, SEL_FG, DOT_OFF
    p = dict(SKIN_ASLI)
    p.update({k: v for k, v in d.items() if k in p})
    BG, HEAD, HEAD_FG, PANEL, TEXT = p["bg"], p["head"], p["head_fg"], p["panel"], p["text"]
    BORDER, BTN, BTN_FG, VOLBTN = p["border"], p["btn"], p["btn_fg"], p["volbtn"]
    LIT, UNLIT, TROUGH = p["lit"], p["unlit"], p["trough"]
    WAVE_BG, WAVE_FG, THUMB_BG = p["wave_bg"], p["wave_fg"], p["thumb"]
    SEL_BG, SEL_FG, DOT_OFF = p["sel_bg"], p["sel_fg"], p["dot_off"]
    return p


pakai_skin(SKIN_ASLI)


# ---------------------------------------------------------------- mesin audio
LOG = os.path.join(os.path.expanduser("~"), ".lcgjukebox_pc.log")


def catat():
    """Catat error ke file log (membantu mencari penyebab masalah)."""
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + traceback.format_exc() + "\n")
    except Exception:
        pass


class Engine:
    """Pemutar audio dengan buffer: lagu dibaca oleh thread terpisah sehingga
    tidak tersendat saat disk/flashdisk lambat atau jendela sedang sibuk."""

    QMAX = 24     # jumlah blok di buffer (sekitar 2 detik)
    BLOK = 4096

    def __init__(self):
        self.file = None
        self.stream = None
        self.flock = threading.Lock()
        self.mix_lock = threading.Lock()
        self.paused = True
        self.ended = False
        self.eof = False
        self.level = 0.0
        self.gain = 0.5
        self.sr = 44100
        self.frames = 0
        self.pos = 0
        self.q = queue.Queue(self.QMAX)
        self.cur = None
        self.cur_i = 0
        self.stop = threading.Event()
        self.thread = None
        self.terakhir_pulih = 0.0
        self.vis = None

    # --- pembaca (thread terpisah)
    def _baca(self, f, q, stop):
        while not stop.is_set():
            try:
                with self.flock:
                    data = f.read(self.BLOK, dtype="float32", always_2d=True)
            except Exception:
                catat()
                data = None
            item = data if (data is not None and len(data) > 0) else None
            while not stop.is_set():
                try:
                    q.put(item, timeout=0.1)
                    break
                except queue.Full:
                    pass
            if item is None:
                return

    def _stop_reader(self):
        self.stop.set()
        if self.thread is not None:
            self.thread.join(1.0)
            self.thread = None

    def _set_posisi(self, target):
        self._stop_reader()
        target = int(max(0, min(target, max(self.frames - 1, 0))))
        with self.flock:
            self.file.seek(target)
        stop = threading.Event()
        q = queue.Queue(self.QMAX)
        with self.mix_lock:
            self.q = q
            self.cur = None
            self.cur_i = 0
            self.pos = target
            self.eof = False
        self.stop = stop
        self.thread = threading.Thread(target=self._baca, args=(self.file, q, stop),
                                       daemon=True)
        self.thread.start()

    def _buka_stream(self):
        self.stream = sd.OutputStream(
            samplerate=self.sr,
            channels=self.file.channels,
            dtype="float32",
            latency="high",
            callback=self._callback,
        )
        self.stream.start()

    # --- kendali
    def load(self, path, paused=False, start=0):
        self.close()
        f = sf.SoundFile(path)
        self.file = f
        self.sr = f.samplerate
        self.frames = len(f)
        self.ended = False
        self.paused = paused
        self._set_posisi(start)
        t = time.time()  # tunggu buffer terisi sedikit agar awal lagu mulus
        while self.q.qsize() < 4 and not self.eof and time.time() - t < 0.4:
            time.sleep(0.01)
        self._buka_stream()

    def _callback(self, outdata, frames, time_info, status):
        selesai = False
        try:
            if self.paused or self.file is None:
                outdata.fill(0)
                self.level = 0.0
                return
            with self.mix_lock:
                terisi = 0
                while terisi < frames:
                    if self.cur is None or self.cur_i >= len(self.cur):
                        try:
                            item = self.q.get_nowait()
                        except queue.Empty:
                            break  # buffer kosong sesaat: isi dengan hening
                        if item is None:
                            self.eof = True
                            selesai = True
                            break
                        self.cur, self.cur_i = item, 0
                    ambil = min(frames - terisi, len(self.cur) - self.cur_i)
                    outdata[terisi:terisi + ambil] = self.cur[self.cur_i:self.cur_i + ambil]
                    self.cur_i += ambil
                    terisi += ambil
                self.pos += terisi
            if terisi < frames:
                outdata[terisi:] = 0
            if terisi:
                seg = outdata[:terisi]
                self.vis = seg[:, 0].copy()  # untuk penampil spektrum (sebelum volume)
                seg *= self.gain
                if self.gain > 1.0:
                    np.tanh(seg, out=seg)  # pembatas lembut agar boost tidak pecah kasar
                else:
                    np.clip(seg, -1.0, 1.0, out=seg)
                self.level = float(np.abs(seg).mean())
            else:
                self.level = 0.0
        except Exception:
            outdata.fill(0)
            catat()
            return
        if selesai:
            self.level = 0.0
            self.ended = True
            raise sd.CallbackStop

    def position(self):
        return self.pos / self.sr if self.file is not None else 0.0

    def duration(self):
        return self.frames / self.sr if self.sr else 0.0

    def posisi_dengar(self):
        """Posisi lagu yang sedang terdengar (dikurangi tunda perangkat audio)."""
        if self.file is None:
            return 0.0
        lat = 0.0
        try:
            if self.stream is not None:
                lat = float(self.stream.latency)
        except Exception:
            pass
        return max(0.0, self.pos / self.sr - lat)

    def seek(self, sec):
        if self.file is None:
            return
        self._set_posisi(int(sec * self.sr))

    def pulih(self):
        """Buka ulang aliran audio bila mati sendiri (misalnya perangkat audio
        berganti atau komputer baru bangun dari sleep)."""
        if self.file is None or self.stream is None or self.eof or self.ended:
            return False
        try:
            if self.stream.active:
                return False
        except Exception:
            pass
        sekarang = time.time()
        if sekarang - self.terakhir_pulih < 2:
            return False
        self.terakhir_pulih = sekarang
        try:
            self.stream.close()
        except Exception:
            pass
        try:
            sd._terminate()
            sd._initialize()  # muat ulang daftar perangkat audio
        except Exception:
            pass
        try:
            self._set_posisi(self.pos)
            self._buka_stream()
            return True
        except Exception:
            catat()
            return False

    def close(self):
        if self.stream is not None:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass
            self.stream = None
        self._stop_reader()
        if self.file is not None:
            try:
                self.file.close()
            except Exception:
                pass
            self.file = None
        self.cur = None
        self.vis = None


# ------------------------------------------------------------------ utilitas
def baca_info(path):
    judul = os.path.splitext(os.path.basename(path))[0]
    artis = "Unknown"
    info = ""
    try:
        m = MutagenFile(path, easy=True)
        if m is not None:
            if m.tags:
                t = m.tags.get("title")
                a = m.tags.get("artist")
                if t:
                    judul = t[0]
                if a:
                    artis = a[0]
            br = getattr(m.info, "bitrate", 0)
            sr = getattr(m.info, "sample_rate", 0)
            if br and sr:
                info = "%dkbps/%dKHz" % (br // 1000, sr // 1000)
            elif sr:
                info = "%dKHz" % (sr // 1000)
    except Exception:
        pass
    return judul, artis, info


def ambil_cover(path):
    """Ambil gambar sampul yang tertanam di file musik (bytes) atau None."""
    try:
        low = path.lower()
        if low.endswith(".mp3"):
            tags = ID3(path)
            for k in tags.keys():
                if k.startswith("APIC"):
                    return tags[k].data
        elif low.endswith(".flac"):
            pics = FLAC(path).pictures
            if pics:
                return pics[0].data
        elif low.endswith(".ogg"):
            for b in OggVorbis(path).get("metadata_block_picture", []):
                return Picture(base64.b64decode(b)).data
    except Exception:
        pass
    return None


# ikon header (dari gambar Anda), ditanam di dalam kode agar tidak perlu file tambahan
IKON_B64 = {
    "timer": (
        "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"
    ),
    "lirik": (
        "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"
        "hZ53Gb/wI0VHzXoaEQsgAAAABJRU5ErkJggg=="
    ),
    "skin": (
        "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"
        "5CYII="
    ),
    "art": (
        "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"
    ),
}


def muat_ikon(nama, ukuran=22):
    im = Image.open(io.BytesIO(base64.b64decode("".join(IKON_B64[nama]))))
    im = im.convert("RGBA").resize((ukuran, ukuran), Image.LANCZOS)
    return ImageTk.PhotoImage(im)


def tanam_gambar(path, data):
    """Tanamkan gambar sampul (JPEG, bytes) ke dalam file lagu aslinya."""
    low = path.lower()
    if low.endswith(".mp3"):
        try:
            tags = ID3(path)
        except ID3NoHeaderError:
            tags = ID3()
        tags.delall("APIC")
        tags.add(APIC(encoding=3, mime="image/jpeg", type=3, desc="Cover", data=data))
        tags.save(path)
    elif low.endswith(".flac"):
        f = FLAC(path)
        pic = Picture()
        pic.type, pic.mime, pic.data = 3, "image/jpeg", data
        f.clear_pictures()
        f.add_picture(pic)
        f.save()
    elif low.endswith(".ogg"):
        f = OggVorbis(path)
        pic = Picture()
        pic.type, pic.mime, pic.data = 3, "image/jpeg", data
        f["metadata_block_picture"] = [base64.b64encode(pic.write()).decode("ascii")]
        f.save()
    else:
        raise ValueError("Format file ini tidak mendukung gambar sampul")


def fmt(sec):
    sec = max(0, int(sec))
    return "%d:%02d" % (sec // 60, sec % 60)


def potong(teks, n):
    return teks if len(teks) <= n else teks[: n - 1] + "…"


def resource(nama):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, nama)


def F(size, style=""):
    return ("Segoe UI", size, style) if style else ("Segoe UI", size)


def panel(parent, **kw):
    return PanelBulat(parent, **kw)


def campur(c1, c2, t):
    """Campur dua warna hex: t=0 -> c1, t=1 -> c2."""
    def uraikan(c):
        h = c.lstrip("#")
        try:
            if len(h) == 6:
                return [int(h[i:i + 2], 16) for i in (0, 2, 4)]
        except ValueError:
            pass
        return [128, 128, 128]
    a, b = uraikan(c1), uraikan(c2)
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def aksen():
    """Warna sorotan (waktu berjalan, baris lirik aktif): tombol bila cukup kontras, jika tidak indikator."""
    def lum(c):
        h = c.lstrip("#")
        try:
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        except Exception:
            return 128
        return 0.299 * r + 0.587 * g + 0.114 * b
    return BTN if abs(lum(BTN) - lum(PANEL)) >= 90 else LIT


def kotak_bulat(x1, y1, x2, y2, r):
    """Titik-titik poligon kotak bersudut bundar (dipakai dengan smooth=True)."""
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
            x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]


class PanelBulat(tk.Canvas):
    """Kotak berlatar panel dengan sudut agak bundar. Isi kotak ditaruh di self.isi."""

    def __init__(self, parent, radius=7, pad=3, luar=None):
        try:
            luar = luar or parent.cget("bg")
        except Exception:
            luar = BG
        super().__init__(parent, bg=luar, highlightthickness=0, bd=0)
        self.r = radius
        self.isi = tk.Frame(self, bg=PANEL)
        self.isi.pack(fill="both", expand=True, padx=pad, pady=pad)
        self.bind("<Configure>", self.gambar_latar)

    def gambar_latar(self, _e=None):
        self.delete("latar")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 8 or h < 8:
            return
        self.create_polygon(kotak_bulat(1, 1, w - 2, h - 2, self.r), smooth=True,
                            fill=PANEL, outline=BORDER, width=1, tags="latar")
        self.tag_lower("latar")


class TombolBulat(tk.Canvas):
    """Tombol berbentuk kotak bersudut bundar."""

    def __init__(self, parent, text, command, bg, fg, font, tinggi=22, lebar=None,
                 radius=7, padx=10):
        try:
            luar = parent.cget("bg")
        except Exception:
            luar = BG
        w = lebar or (tkfont.Font(font=font).measure(text) + 2 * padx)
        super().__init__(parent, width=w, height=tinggi, bg=luar, highlightthickness=0,
                         bd=0, cursor="hand2")
        self.teks, self.cmd, self.bgc, self.fgc, self.fnt, self.r = text, command, bg, fg, font, radius
        self.tekan = False
        self.bind("<Configure>", lambda e: self.gambar())
        self.bind("<ButtonPress-1>", self.saat_tekan)
        self.bind("<ButtonRelease-1>", self.saat_lepas)

    def gambar(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 6 or h < 6:
            return
        warna = campur(self.bgc, "#000000", 0.18) if self.tekan else self.bgc
        self.create_polygon(kotak_bulat(0, 0, w - 1, h - 1, self.r), smooth=True,
                            fill=warna, outline=campur(self.bgc, "#000000", 0.35))
        self.create_text(w / 2, h / 2, text=self.teks, fill=self.fgc, font=self.fnt)

    def saat_tekan(self, _e):
        self.tekan = True
        self.gambar()

    def saat_lepas(self, e):
        self.tekan = False
        self.gambar()
        if 0 <= e.x <= self.winfo_width() and 0 <= e.y <= self.winfo_height():
            self.cmd()


class SeekBar(tk.Canvas):
    """Slider posisi lagu (nilai 0-1000) dengan gagang berwarna hijau."""

    PAD = 8

    def __init__(self, parent):
        super().__init__(parent, height=18, bg=BG, highlightthickness=0)
        self.value = 0
        self.bind("<Configure>", lambda e: self.gambar())
        self.bind("<Button-1>", self.geser)
        self.bind("<B1-Motion>", self.geser)

    def set(self, v):
        self.value = max(0, min(1000, v))
        self.gambar()

    def get(self):
        return self.value

    def geser(self, e):
        lebar = max(self.winfo_width() - 2 * self.PAD, 1)
        self.set((e.x - self.PAD) / lebar * 1000)

    def gambar(self):
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        cy = h // 2
        self.create_line(self.PAD, cy, w - self.PAD, cy, fill=TROUGH, width=6, capstyle="round")
        x = self.PAD + (w - 2 * self.PAD) * self.value / 1000
        self.create_polygon(kotak_bulat(x - 7, cy - 8, x + 7, cy + 8, 5), smooth=True,
                            fill=LIT, outline=LIT)


class GreenScroll(tk.Canvas):
    """Scrollbar vertikal dengan gagang berwarna hijau."""

    def __init__(self, parent):
        super().__init__(parent, width=12, bg=PANEL, highlightthickness=0)
        self.command = None
        self.first, self.last = 0.0, 1.0
        self.offset = 0.0
        self.bind("<Configure>", lambda e: self.gambar())
        self.bind("<Button-1>", self.klik)
        self.bind("<B1-Motion>", self.geser)

    def set(self, first, last):
        self.first, self.last = float(first), float(last)
        self.gambar()

    def gambar(self):
        self.delete("all")
        if self.last - self.first >= 1.0:
            return
        h, w = self.winfo_height(), self.winfo_width()
        self.create_line(w / 2, 4, w / 2, h - 4, fill=TROUGH, width=w - 4, capstyle="round")
        y1 = self.first * h
        y2 = max(self.last * h, y1 + 20)
        self.create_line(w / 2, y1 + 4, w / 2, y2 - 4, fill=LIT, width=w - 2, capstyle="round")

    def klik(self, e):
        h = max(self.winfo_height(), 1)
        y1, y2 = self.first * h, self.last * h
        if y1 <= e.y <= y2:
            self.offset = e.y - y1
        else:
            self.offset = (y2 - y1) / 2
            self.geser(e)

    def geser(self, e):
        if self.command is None:
            return
        h = max(self.winfo_height(), 1)
        span = self.last - self.first
        pos = max(0.0, min(1.0 - span, (e.y - self.offset) / h))
        self.command("moveto", pos)


# ---------------------------------------------------------------- lirik online
UA = "LCGJukebox-PC/1.0"


def http_json(url, timeout=10):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def bersihkan_judul(t):
    """Buang tambahan seperti (Official Video), [id YouTube], Drum Cover, dll."""
    t = re.sub(r"[\(\[\{][^\)\]\}]*[\)\]\}]", " ", t)
    t = re.sub(r"(?i)\bdrum\s+cover\b.*$", " ", t)
    t = re.sub(r"(?i)\bcover\b.*$", " ", t)
    t = re.sub(r"(?i)\b(official|music video|lyric video|lyrics?|lirik|video|audio|hd|4k|"
               r"mv|remastered|remaster)\b", " ", t)
    t = re.sub(r"#\S+", " ", t)
    t = re.sub(r"[_|]+", " ", t)
    t = re.sub(r"\s*[–—]\s*", " - ", t)
    t = re.sub(r"\s+", " ", t).strip(" -")
    return t


def pisah_artis_judul(teks):
    bagian = [b.strip() for b in teks.split(" - ") if b.strip()]
    if len(bagian) >= 2:
        return bagian[0], bagian[1]
    return "", teks.strip()


def hapus_waktu(lrc):
    return "\n".join(re.sub(r"^\[\d+:\d+(?:\.\d+)?\]\s*", "", b) for b in lrc.splitlines())


def parse_lrc(lrc):
    """Ubah teks LRC menjadi daftar (detik, teks) yang terurut."""
    hasil = []
    for baris in lrc.splitlines():
        cocok = re.findall(r"\[(\d+):(\d+(?:\.\d+)?)\]", baris)
        if not cocok:
            continue
        teks = re.sub(r"\[\d+:\d+(?:\.\d+)?\]", "", baris).strip()
        for m, s in cocok:
            hasil.append((int(m) * 60 + float(s), teks))
    hasil.sort(key=lambda x: x[0])
    return hasil


def kata_kunci(t):
    return [w for w in re.findall(r"\w+", t.lower()) if len(w) > 2]


def skor_hasil(h, kata):
    """Seberapa banyak kata kunci yang cocok dengan judul + artis hasil pencarian (0-1)."""
    if not kata:
        return 0.0
    teks = ((h.get("trackName") or "") + " " + (h.get("artistName") or "")).lower()
    return sum(1 for w in kata if w in teks) / len(kata)


def punya_lirik(h):
    return (isinstance(h, dict) and not h.get("instrumental")
            and bool(h.get("plainLyrics") or h.get("syncedLyrics")))


def urutkan_hasil(hasil, kata, dur):
    """Urutkan hasil: nama paling cocok, lalu durasi paling dekat, lalu yang bertanda waktu."""
    bagus = [h for h in hasil if punya_lirik(h)] if isinstance(hasil, list) else []

    def kunci(h):
        selisih = abs((h.get("duration") or 0) - dur) if dur else 0
        return (-skor_hasil(h, kata), selisih, 0 if h.get("syncedLyrics") else 1)

    bagus.sort(key=kunci)
    return bagus


def sinkron_ok(h, dur):
    return bool(h.get("syncedLyrics"))


def durasi_beda(h, dur):
    return bool(dur) and abs((h.get("duration") or 0) - dur) > 20


def buat_data(h, dur=0):
    # Lirik bertanda waktu selalu dipertahankan agar baris yang dinyanyikan tetap menyala.
    lrc = h.get("syncedLyrics") or ""
    plain = h.get("plainLyrics") or hapus_waktu(lrc)
    kepala = ("%s - %s" % (h.get("artistName", ""), h.get("trackName", ""))).strip(" -")
    return {"kepala": kepala, "plain": plain.strip(), "lrc": lrc.strip()}


def cari_daftar_lirik(query):
    return http_json("https://lrclib.net/api/search?" + urllib.parse.urlencode({"q": query}))


def http_bytes(url, timeout=15, batas=8_000_000):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(batas)


def kandidat_judul(judul, artis, nama_file):
    """Daftar kemungkinan (artis, judul) dari tag lagu dan nama file."""
    kandidat = []
    dari_file = bersihkan_judul(nama_file)
    kandidat.append(pisah_artis_judul(dari_file))
    judul_bersih = bersihkan_judul(judul)
    if artis and artis.lower() != "unknown":
        kandidat.append((artis, judul_bersih))
    kandidat.append(pisah_artis_judul(judul_bersih))
    kandidat.append(("", dari_file))
    hasil, dilihat = [], set()
    for a, t in kandidat:
        if t and (a, t) not in dilihat:
            dilihat.add((a, t))
            hasil.append((a, t))
    return hasil


def mirip(judul, nama):
    """Cek kasar: apakah nama lagu hasil pencarian cocok dengan judul yang dicari."""
    kata = [w for w in re.findall(r"\w+", judul.lower()) if len(w) > 2]
    if not kata:
        return True
    cocok = sum(1 for w in kata if w in (nama or "").lower())
    return cocok >= max(1, len(kata) // 2)


def cari_art_online(judul, artis, nama_file):
    """Cari gambar sampul album (iTunes, lalu Deezer). Mengembalikan bytes gambar atau None."""
    for a, t in kandidat_judul(judul, artis, nama_file):
        q = (a + " " + t).strip()
        data = http_json("https://itunes.apple.com/search?" + urllib.parse.urlencode(
            {"term": q, "entity": "song", "limit": 5}))
        for r in data.get("results", []):
            u = r.get("artworkUrl100")
            if u and mirip(t, r.get("trackName")):
                return http_bytes(u.replace("100x100bb", "600x600bb"))
        data = http_json("https://api.deezer.com/search?" + urllib.parse.urlencode(
            {"q": q, "limit": 5}))
        for r in data.get("data", []):
            alb = r.get("album") or {}
            u = alb.get("cover_big") or alb.get("cover_medium")
            if u and mirip(t, r.get("title")):
                return http_bytes(u)
    return None


def cari_daftar_art(query):
    """Daftar gambar sampul dari iTunes dan Deezer untuk pencarian manual."""
    hasil, galat, dilihat = [], 0, set()
    try:
        data = http_json("https://itunes.apple.com/search?" + urllib.parse.urlencode(
            {"term": query, "entity": "song", "limit": 25}))
        for r in data.get("results", []):
            u = r.get("artworkUrl100")
            if u:
                besar = u.replace("100x100bb", "600x600bb")
                if besar not in dilihat:
                    dilihat.add(besar)
                    hasil.append({"label": "%s - %s  [%s]" % (
                        r.get("artistName", ""), r.get("trackName", ""),
                        r.get("collectionName", "")), "kecil": u, "besar": besar})
    except Exception:
        galat += 1
    try:
        data = http_json("https://api.deezer.com/search?" + urllib.parse.urlencode(
            {"q": query, "limit": 25}))
        for r in data.get("data", []):
            alb = r.get("album") or {}
            besar = alb.get("cover_big") or alb.get("cover_medium")
            if besar and besar not in dilihat:
                dilihat.add(besar)
                hasil.append({"label": "%s - %s  [%s]" % (
                    (r.get("artist") or {}).get("name", ""), r.get("title", ""),
                    alb.get("title", "")), "kecil": alb.get("cover_medium") or besar,
                    "besar": alb.get("cover_xl") or besar})
    except Exception:
        galat += 1
    if galat == 2 and not hasil:
        raise OSError("tidak ada koneksi")
    return hasil


def cari_lirik_online(judul, artis, nama_file, dur):
    """Cari lirik otomatis di lrclib.net. Hanya hasil yang namanya cukup cocok yang dipakai.
    Urutan judul/artis dicoba dua arah (Artis - Judul maupun Judul - Artis)."""
    dari_file = bersihkan_judul(nama_file)
    a, t = pisah_artis_judul(dari_file)
    ref = kata_kunci(" ".join(x for x in (a, t) if x))
    jb = bersihkan_judul(judul)
    queries = [dari_file.replace(" - ", " ")]
    if artis and artis.lower() != "unknown":
        queries.append((artis + " " + jb.replace(" - ", " ")).strip())
    queries.append(jb.replace(" - ", " "))
    if a:
        queries += [t + " " + a, t]
    dilihat = set()
    for q in queries:
        q = q.strip()
        if not q or q.lower() in dilihat:
            continue
        dilihat.add(q.lower())
        urut = urutkan_hasil(cari_daftar_lirik(q), ref, dur)
        if urut and skor_hasil(urut[0], ref) >= 0.6:
            return buat_data(urut[0], dur)
    return None


class PopMenu(tk.Toplevel):
    """Menu popup buatan sendiri: bisa terbuka ke atas (rata dengan batas kotak
    musik), mengikuti warna skin, dan sub-menu (tanda ▸) terbuka otomatis ke
    samping saat kursor mouse diarahkan ke sana."""

    def __init__(self, app, items, x, y, bawah=True, kanan=False, induk=None, kiri_x=None,
                 saat_tutup=None):
        super().__init__(induk if induk is not None else app.root)
        self.app = app
        self.items = items
        self.induk = induk
        self.x, self.y, self.bawah, self.kanan, self.kiri_x = x, y, bawah, kanan, kiri_x
        self.anak = None
        self.anak_sumber = None
        self.anak_warnai = None
        self.jadwal = None
        self.saat_tutup = saat_tutup
        self.overrideredirect(True)
        self.bulat = False
        if sys.platform.startswith("win"):
            try:
                self.configure(bg=KUNCI_TRANSPARAN)
                self.attributes("-transparentcolor", KUNCI_TRANSPARAN)
                self.bulat = True
            except tk.TclError:
                self.bulat = False
        try:
            self.attributes("-topmost", True)
        except Exception:
            pass
        if self.bulat:
            self.kanvas = tk.Canvas(self, bg=KUNCI_TRANSPARAN, highlightthickness=0, bd=0)
            self.kanvas.pack()
            self.isi_frame = tk.Frame(self.kanvas, bg=PANEL)
            self.kanvas.create_window(5, 5, window=self.isi_frame, anchor="nw")
        else:
            self.configure(bg=BORDER)
            self.isi_frame = tk.Frame(self, bg=PANEL)
            self.isi_frame.pack(padx=1, pady=1)
        self.bind("<Escape>", lambda e: self.akar().tutup())
        self.bind("<Enter>", self.batal_induk)
        if induk is None:
            self.bind("<Button-1>", self.klik_luar)
        self.render()
        self.letak()
        self.update()
        if induk is None:
            try:
                self.grab_set()
                self.focus_force()
            except tk.TclError:
                pass

    def akar(self):
        return self if self.induk is None else self.induk.akar()

    def batal_induk(self, _e=None):
        if self.induk is not None:
            self.induk.batal_jadwal()

    def batal_jadwal(self):
        if self.jadwal is not None:
            try:
                self.after_cancel(self.jadwal)
            except Exception:
                pass
            self.jadwal = None

    def render(self):
        tk.Frame(self.isi_frame, bg=PANEL, width=190, height=1).pack()
        for it in self.items:
            if it[0] == "-":
                tk.Frame(self.isi_frame, bg=BORDER, height=1).pack(fill="x", padx=4, pady=3)
            else:
                self.baris(it)

    def baris(self, it):
        label, aksi = it[0], it[1]
        opsi = it[2] if len(it) > 2 else {}
        warna = opsi.get("fg", TEXT)
        teks = label
        if "cek" in opsi:
            teks = ("✓  " if opsi["cek"] else "    ") + label
        row = tk.Frame(self.isi_frame, bg=PANEL)
        row.pack(fill="x")
        kiri = tk.Label(row, text=teks, bg=PANEL, fg=warna, font=F(9), anchor="w",
                        padx=10, pady=3)
        kiri.pack(side="left", fill="x", expand=True)
        widgets = [row, kiri]
        panah = None
        cascade = isinstance(aksi, list)
        if cascade:
            panah = tk.Label(row, text="▸", bg=PANEL, fg=warna, font=F(9), padx=8)
            panah.pack(side="right")
            widgets.append(panah)

        def warnai(nyala):
            for w in widgets:
                w.config(bg=SEL_BG if nyala else PANEL)
            fg = opsi.get("fg", SEL_FG) if nyala else warna
            kiri.config(fg=fg)
            if panah is not None:
                panah.config(fg=fg)

        def masuk(_e):
            self.batal_jadwal()
            warnai(True)
            if cascade:
                if self.anak is None or self.anak_sumber is not it:
                    self.jadwal = self.after(140, lambda: self.buka_anak(it, row, warnai))
            elif self.anak is not None:
                self.jadwal = self.after(260, self.tutup_anak)

        def keluar(_e):
            if self.anak is not None and self.anak_sumber is it:
                return  # baris induk tetap menyala selama sub-menunya terbuka
            warnai(False)

        for w in widgets:
            w.bind("<Enter>", masuk)
            w.bind("<Leave>", keluar)
            w.bind("<Button-1>", lambda e, it=it, row=row, wr=warnai: self.pilih(it, row, wr))

    def buka_anak(self, it, row, warnai):
        self.jadwal = None
        self.tutup_anak()
        x_kanan = self.winfo_rootx() + self.winfo_width() - 1
        x_kiri = self.winfo_rootx() + 1
        y = row.winfo_rooty() - 2
        self.anak = PopMenu(self.app, it[1], x_kanan, y, bawah=False, induk=self,
                            kiri_x=x_kiri)
        self.anak_sumber = it
        self.anak_warnai = warnai

    def tutup_anak(self):
        self.batal_jadwal()
        if self.anak is not None:
            a, self.anak = self.anak, None
            a.tutup()
            if self.anak_warnai is not None:
                try:
                    self.anak_warnai(False)
                except tk.TclError:
                    pass
            self.anak_warnai = None
            self.anak_sumber = None

    def pilih(self, it, row, warnai):
        aksi = it[1]
        if isinstance(aksi, list):
            self.batal_jadwal()
            if self.anak is None or self.anak_sumber is not it:
                self.buka_anak(it, row, warnai)
            return
        app = self.app
        self.akar().tutup()
        app.root.after(40, aksi)

    def letak(self):
        self.update_idletasks()
        if self.bulat:
            w = self.isi_frame.winfo_reqwidth() + 10
            h = self.isi_frame.winfo_reqheight() + 10
            self.kanvas.config(width=w, height=h)
            self.kanvas.delete("latar")
            self.kanvas.create_polygon(kotak_bulat(1, 1, w - 2, h - 2, 10), smooth=True,
                                       fill=PANEL, outline=BORDER, width=1, tags="latar")
            self.kanvas.tag_lower("latar")
            self.update_idletasks()
        w, h = self.winfo_reqwidth(), self.winfo_reqheight()
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        x = self.x - (w if self.kanan else 0)
        if self.kiri_x is not None and x + w > sw:
            x = self.kiri_x - w  # tidak muat di kanan: buka ke sisi kiri
        y = self.y - h if self.bawah else self.y
        x = max(0, min(x, sw - w))
        y = max(0, min(y, sh - h))
        self.geometry("+%d+%d" % (x, y))

    def dalam(self, e):
        x0, y0 = self.winfo_rootx(), self.winfo_rooty()
        if x0 <= e.x_root < x0 + self.winfo_width() and y0 <= e.y_root < y0 + self.winfo_height():
            return True
        return self.anak.dalam(e) if self.anak is not None else False

    def klik_luar(self, e):
        try:
            ok = self.dalam(e)
        except tk.TclError:
            return  # jendela sudah ditutup oleh pilihan menu
        if not ok:
            self.tutup()

    def tutup(self):
        self.batal_jadwal()
        if self.anak is not None:
            a, self.anak = self.anak, None
            try:
                a.tutup()
            except tk.TclError:
                pass
        if self.induk is None:
            try:
                self.grab_release()
            except Exception:
                pass
            if self.app.popup is self:
                self.app.popup = None
            cb, self.saat_tutup = self.saat_tutup, None
            if cb is not None:
                try:
                    cb()
                except Exception:
                    pass
        elif self.induk.anak is self:
            self.induk.anak = None
        try:
            self.destroy()
        except tk.TclError:
            pass


# ------------------------------------------------------------------ aplikasi
class App:
    def __init__(self, root):
        self.root = root
        root.title("LCG Jukebox")
        root.configure(bg=BG)
        px = root.winfo_fpixels("1c")  # piksel per cm di layar ini
        lebar, tinggi = int(8 * px), int(12 * px)
        root.geometry("%dx%d" % (lebar, tinggi))
        root.minsize(int(7 * px), int(10 * px))
        try:
            self.logo = tk.PhotoImage(file=resource("icon.png"))
            root.iconphoto(True, self.logo)
        except Exception:
            pass

        self.eng = Engine()
        self.playlist = []
        self.idx = -1
        self.volume = 50
        self.boost = False
        self.shuffle = False
        self.order = []
        self.opos = 0
        self.dragging = False
        self.timer_end = None
        self.phase = 0.0
        self.spek = np.zeros(16)
        self.puncak = np.zeros(16)

        self.skin_nama = "Klasik LCG"
        self.skin = dict(SKIN_ASLI)
        self.popup = None
        self.mode_lirik = False
        self.lirik_key = None
        self.lirik_teks = ""
        self.lirik_ada = False
        self.mode_art = False
        self.lirik_jalan = True
        self.skin_random = False
        self.notif = None
        self.notif_after = None
        self.art_pil = None
        self.art_tk = None
        self.art_status = ""
        self.art_token = 0
        self.art_q = queue.Queue()
        self.lirik_data = None
        self.lirik_waktu = []
        self.lirik_nomor = []
        self.lirik_aktif = -2
        self.lirik_scroll_untuk = -2
        self.lirik_manual = 0.0
        self.lirik_token = 0
        self.lirik_q = queue.Queue()

        self.muat_config()
        self.skin = self.bersih_skin(self.skin)
        pakai_skin(self.skin)
        root.configure(bg=BG)
        self.buat_ui()
        self.refresh_list()
        self.update_volume()
        self.tick()
        root.bind("<space>", self.tombol_spasi)
        root.protocol("WM_DELETE_WINDOW", self.keluar)

    # ----------------------------------------------------------------- UI
    def tombol_spasi(self, e):
        if isinstance(e.widget, (tk.Button, tk.Menubutton)):
            return  # tombol yang sedang fokus sudah bereaksi sendiri terhadap spasi
        self.toggle()

    def buat_ui(self):
        r = self.root
        self.ikon = {n: muat_ikon(n) for n in IKON_B64}
        head = tk.Frame(r, bg=HEAD)
        head.pack(fill="x")
        tk.Label(head, text="LCG Jukebox", bg=HEAD, fg=HEAD_FG,
                 font=F(11, "bold")).pack(side="left", expand=True, pady=4)
        kanan_head = tk.Frame(head, bg=HEAD)
        kanan_head.place(relx=1.0, x=-4, rely=0.5, anchor="e")
        self.ikon_art = tk.Canvas(kanan_head, width=28, height=26, bg=HEAD,
                                  highlightthickness=0, cursor="hand2")
        self.ikon_art.pack(side="left", padx=(0, 4))
        self.ikon_art.bind("<Button-1>", lambda e: self.toggle_art())
        self.btn_timer = tk.Button(kanan_head, image=self.ikon["timer"], text="",
                                   compound="left", font=F(9, "bold"), bg=HEAD, fg=HEAD_FG,
                                   activebackground=HEAD, activeforeground=HEAD_FG,
                                   relief="flat", bd=0, padx=2, pady=0,
                                   command=self.popup_timer)
        self.btn_timer.pack(side="left")
        self.ikon_lirik = tk.Canvas(head, width=28, height=26, bg=HEAD,
                                    highlightthickness=0, cursor="hand2")
        self.ikon_lirik.place(x=4, rely=0.5, anchor="w")
        self.ikon_lirik.bind("<Button-1>", lambda e: self.toggle_lirik())
        self.ikon_skin = tk.Canvas(head, width=28, height=26, bg=HEAD,
                                   highlightthickness=0, cursor="hand2")
        self.ikon_skin.place(x=36, rely=0.5, anchor="w")
        self.ikon_skin.bind("<Button-1>", lambda e: self.skin_berikutnya(1))
        self.ikon_skin.bind("<Button-3>", lambda e: self.skin_berikutnya(-1))
        self.gambar_ikon_skin()

        body = tk.Frame(r, bg=BG)
        body.pack(fill="both", expand=True, padx=5, pady=(1, 3))

        # blok atas: gambar sampul, spektrum, waktu, ACAK/BOOST, volume
        blok = tk.Frame(body, bg=BG, height=138)
        blok.pack(fill="x", pady=(0, 3))
        self.thumb = tk.Canvas(blok, width=100, height=76, bg=BG, highlightthickness=0)
        self.thumb.place(x=0, y=0)
        self.cover_img = None
        pill = panel(blok)
        pill.place(x=0, y=86, width=134, height=23)
        self.lbl_maju = tk.Label(pill.isi, text="0:00", bg=PANEL, fg=aksen(), font=F(9, "bold"))
        self.lbl_mundur = tk.Label(pill.isi, text="-0:00", bg=PANEL, fg=TEXT, font=F(9, "bold"))
        self.lbl_total = tk.Label(pill.isi, text="0:00", bg=PANEL, fg=TEXT, font=F(9, "bold"))
        for lb in (self.lbl_maju, self.lbl_mundur, self.lbl_total):
            lb.pack(side="left", expand=True)
        baris_ab = tk.Frame(blok, bg=BG)
        baris_ab.place(x=0, y=113)
        self.cv_acak, self.id_acak = self.tombol_dot(baris_ab, "ACAK", self.toggle_acak)
        self.cv_boost, self.id_boost = self.tombol_dot(baris_ab, "BOOST", self.toggle_boost)

        self.wave = tk.Canvas(blok, bg=BG, highlightthickness=0)
        self.wave.place(relx=1.0, x=0, y=0, anchor="ne", width=156, height=56)
        self.lbl_vol = tk.Label(blok, text="50", bg=BG, fg=TEXT, font=F(13, "bold"))
        self.lbl_vol.place(relx=1.0, x=-57, y=55, anchor="n")
        self.bars = tk.Canvas(blok, width=34, height=60, bg=BG, highlightthickness=0)
        self.bars.place(relx=1.0, x=-40, y=76, anchor="ne")
        self.tombol_speaker(blok, 2, 10, 74)
        self.tombol_speaker(blok, 1, -10, 106)

        # info lagu
        info = panel(body)
        info.pack(fill="x")
        self.lbl_bitrate = tk.Label(info.isi, text="", bg=PANEL, fg=TEXT,
                                    font=F(7), anchor="e")
        self.lbl_bitrate.pack(fill="x", padx=5)
        self.lbl_artis = tk.Label(info.isi, text="Artist: -", bg=PANEL, fg=TEXT,
                                  font=F(8), anchor="w")
        self.lbl_artis.pack(fill="x", padx=5)
        self.lbl_judul = tk.Label(info.isi, text="Title: -", bg=PANEL, fg=TEXT,
                                  font=F(8, "bold"), anchor="w")
        self.lbl_judul.pack(fill="x", padx=5, pady=(0, 3))

        # slider posisi
        self.seek = SeekBar(body)
        self.seek.pack(fill="x", pady=2)
        self.seek.bind("<ButtonPress-1>", lambda e: setattr(self, "dragging", True), add="+")
        self.seek.bind("<ButtonRelease-1>", self.lepas_seek)

        # berikutnya
        nxt = panel(body)
        nxt.pack(fill="x")
        baris = tk.Frame(nxt.isi, bg=PANEL)
        baris.pack(fill="x", padx=5, pady=(2, 0))
        tk.Label(baris, text="Next:", bg=PANEL, fg=TEXT,
                 font=F(8, "italic")).pack(side="left")
        self.lbl_track = tk.Label(baris, text="Track: 0/0", bg=PANEL, fg=TEXT,
                                  font=F(8))
        self.lbl_track.pack(side="right")
        self.lbl_next = tk.Label(nxt.isi, text="-", bg=PANEL, fg=TEXT,
                                 font=F(8, "bold"), anchor="w")
        self.lbl_next.pack(fill="x", padx=5, pady=(0, 3))

        # bilah bawah (dipasang dulu agar selalu terlihat)
        bawah = tk.Frame(r, bg=HEAD)
        bawah.pack(fill="x", side="bottom")
        body.pack_forget()  # pasang ulang setelah bilah bawah agar tidak terpotong
        body.pack(fill="both", expand=True, padx=5, pady=3)
        self.bawah = bawah
        self.btn_menu = tk.Button(bawah, text="Menu", bg=HEAD, fg=HEAD_FG, relief="flat",
                                  activebackground=HEAD, activeforeground=HEAD_FG,
                                  font=F(11, "bold"), command=self.buka_menu)
        self.btn_menu.pack(side="left", padx=4, pady=3)
        tk.Button(bawah, text="Exit", bg=HEAD, fg=HEAD_FG, relief="flat",
                  activebackground=HEAD, activeforeground=HEAD_FG,
                  font=F(11, "bold"), command=self.keluar).pack(side="right", padx=4)
        tengah_b = tk.Frame(bawah, bg=HEAD)
        tengah_b.pack(expand=True)
        for teks, cmd in (("|◀", self.prev), ("▶", self.toggle), ("▶|", self.next)):
            b = tk.Button(tengah_b, text=teks, bg=HEAD, fg=HEAD_FG, relief="flat",
                          activebackground=HEAD, activeforeground=HEAD_FG,
                          font=F(11, "bold"), command=cmd)
            b.pack(side="left", padx=3)
            if cmd == self.toggle:
                self.btn_play = b

        # area daftar lagu / lirik (mengisi sisa ruang)
        self.area = tk.Frame(body, bg=BG)
        self.area.pack(fill="both", expand=True)

        self.frame_daftar = tk.Frame(self.area, bg=BG)
        self.lbl_daftar = tk.Label(self.frame_daftar, text="Daftar Lagu (0)", bg=BG, fg=TEXT,
                                   font=F(8, "bold"), anchor="w")
        self.lbl_daftar.pack(fill="x", pady=(3, 1))
        kotak = panel(self.frame_daftar)
        kotak.pack(fill="both", expand=True)
        sb = GreenScroll(kotak.isi)
        sb.pack(side="right", fill="y")
        self.listbox = tk.Listbox(kotak.isi, bg=PANEL, fg=TEXT, font=F(8), height=3,
                                  selectbackground=SEL_BG, selectforeground=SEL_FG,
                                  activestyle="none", borderwidth=0,
                                  highlightthickness=0, yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.command = self.listbox.yview
        self.listbox.bind("<Double-Button-1>", self.klik_ganda)
        self.menu_idx = -1
        self.listbox.bind("<Button-3>", self.klik_kanan)

        # mode lirik (menggantikan daftar lagu saat diaktifkan)
        self.frame_lirik = tk.Frame(self.area, bg=BG)
        tk.Label(self.frame_lirik, text="Lirik", bg=BG, fg=TEXT, font=F(8, "bold"),
                 anchor="w").pack(fill="x", pady=(3, 1))
        kl = panel(self.frame_lirik)
        kl.pack(fill="both", expand=True)
        bar = tk.Frame(kl.isi, bg=PANEL)
        bar.pack(fill="x", padx=3, pady=3)
        merah = BTN if BTN.lower() != SEL_BG.lower() else "#c0392b"
        for i, (teks, cmd, warna, fg) in enumerate((
                ("Download", self.unduh_lirik, SEL_BG, SEL_FG),
                ("Save As", self.simpan_lirik, SEL_BG, SEL_FG),
                ("Delete", self.hapus_lirik, merah, kontras(merah)))):
            TombolBulat(bar, teks, cmd, warna, fg, F(8, "bold"),
                        tinggi=22).grid(row=0, column=i, sticky="ew", padx=2)
            bar.grid_columnconfigure(i, weight=1, uniform="tb")
        sbl = GreenScroll(kl.isi)
        sbl.pack(side="right", fill="y")
        self.txt_lirik = tk.Text(kl.isi, bg=PANEL, fg=TEXT, font=F(9), wrap="word",
                                 borderwidth=0, highlightthickness=0, padx=6, pady=2,
                                 spacing1=2, spacing3=2, height=3,
                                 yscrollcommand=sbl.set, state="disabled")
        self.txt_lirik.pack(side="left", fill="both", expand=True)
        sbl.command = self.txt_lirik.yview
        self.txt_lirik.tag_config("tengah", justify="center")
        self.txt_lirik.tag_config("lalu", foreground=campur(TEXT, PANEL, 0.55))
        self.txt_lirik.tag_config("aktif", foreground=aksen(), font=F(10, "bold"))
        self.txt_lirik.bind("<MouseWheel>", self.lirik_manual_set, add="+")
        self.btn_jalan = tk.Canvas(kl.isi, width=34, height=34, bg=PANEL,
                                   highlightthickness=0, cursor="hand2")
        self.btn_jalan.place(relx=1.0, x=-18, y=34, anchor="ne")
        self.btn_jalan.bind("<Button-1>", lambda e: self.toggle_jalan())
        self.gambar_btn_jalan()
        sbl.bind("<Button-1>", self.lirik_manual_set, add="+")
        sbl.bind("<B1-Motion>", self.lirik_manual_set, add="+")
        # mode album art (menggantikan daftar lagu saat diaktifkan)
        self.frame_art = tk.Frame(self.area, bg=BG)
        hdr2 = tk.Frame(self.frame_art, bg=BG)
        hdr2.pack(fill="x", pady=(3, 1))
        for teks, cmd, warna, fg in (
                ("Delete", self.hapus_art, BTN, BTN_FG),
                ("Save As", self.simpan_art, VOLBTN, kontras(VOLBTN)),
                ("Save", self.simpan_art_ke_file, VOLBTN, kontras(VOLBTN)),
                ("Insert", self.sisip_art, VOLBTN, kontras(VOLBTN)),
                ("Download", self.unduh_art, VOLBTN, kontras(VOLBTN))):
            TombolBulat(hdr2, teks, cmd, warna, fg, F(7, "bold"), tinggi=19,
                        padx=6, radius=6).pack(side="right", padx=1)
        kp = panel(self.frame_art)
        kp.pack(fill="both", expand=True)
        self.cv_art = tk.Canvas(kp.isi, bg=PANEL, highlightthickness=0, height=60)
        self.cv_art.pack(fill="both", expand=True)
        self.cv_art.bind("<Configure>", lambda e: self.gambar_art())
        self.terapkan_mode_lirik()

    def tombol_dot(self, parent, teks, cmd):
        b = TombolBulat(parent, teks, cmd, BTN, BTN_FG, F(8, "bold"), tinggi=22, lebar=58)
        b.pack(side="left")
        c = tk.Canvas(parent, width=14, height=14, bg=BG, highlightthickness=0)
        c.pack(side="left", padx=(3, 10))
        dot = c.create_oval(2, 2, 12, 12, fill=DOT_OFF, outline=BORDER, width=1)
        return c, dot

    def tombol_speaker(self, parent, gelombang, delta, y):
        """Tombol volume bulat dengan ikon speaker."""
        c = tk.Canvas(parent, width=32, height=32, bg=BG, highlightthickness=0,
                      cursor="hand2")
        c.place(relx=1.0, x=0, y=y, anchor="ne")
        fg = kontras(VOLBTN)
        c.create_oval(1, 1, 31, 31, fill=VOLBTN, outline="")
        c.create_polygon(8, 13, 12, 13, 17, 9, 17, 23, 12, 19, 8, 19, fill=fg, outline=fg)
        c.create_arc(14, 11, 22, 21, start=-55, extent=110, style="arc", outline=fg, width=2)
        if gelombang >= 2:
            c.create_arc(14, 7, 27, 25, start=-55, extent=110, style="arc", outline=fg, width=2)
        c.bind("<Button-1>", lambda e: self.ubah_volume(delta))
        return c

    # ------------------------------------------------------------- daftar
    def tambah_lagu(self):
        files = filedialog.askopenfilenames(
            title="Pilih lagu",
            filetypes=[("Audio", "*.mp3 *.wav *.flac *.ogg"), ("Semua", "*.*")])
        self.tambah(list(files))

    def tambah_folder(self):
        d = filedialog.askdirectory(title="Pilih folder musik")
        if not d:
            return
        files = []
        for root_dir, _, names in os.walk(d):
            for n in names:
                if n.lower().endswith(EXT):
                    files.append(os.path.join(root_dir, n))
        self.tambah(files)

    def cari_semua(self):
        if not messagebox.askyesno(
                "Cari semua lagu",
                "Cari semua file MP3 di drive komputer ini (hard disk dan flashdisk)?\n\n"
                "Folder sistem dan folder pemrograman dilewati. Anda bisa menekan Berhenti "
                "kapan saja, lagu yang sudah ditemukan tetap ditambahkan."):
            return
        self.scan_hasil = []
        self.scan_batal = False
        self.scan_user = False
        self.scan_selesai = False
        self.scan_dir = ""
        self.scan_folder = 0
        self.scan_mulai = time.time()
        dlg = tk.Toplevel(self.root)
        dlg.title("Mencari lagu…")
        dlg.configure(bg=BG)
        dlg.transient(self.root)
        dlg.resizable(False, False)
        dlg.protocol("WM_DELETE_WINDOW", self.hentikan_scan)
        lbl = tk.Label(dlg, text="Ditemukan: 0 lagu", bg=BG, fg=TEXT, font=F(10, "bold"))
        lbl.pack(padx=14, pady=(12, 2))
        lbl2 = tk.Label(dlg, text="", bg=BG, fg=TEXT, font=F(8), width=44, anchor="w")
        lbl2.pack(padx=14)
        lbl3 = tk.Label(dlg, text="", bg=BG, fg=TEXT, font=F(8, "bold"), anchor="w")
        lbl3.pack(padx=14, pady=(2, 0), anchor="w")
        TombolBulat(dlg, "Berhenti", self.hentikan_scan, BTN, BTN_FG,
                    F(9, "bold"), tinggi=26, lebar=90).pack(pady=10)
        x = self.root.winfo_rootx() + 10
        y = self.root.winfo_rooty() + 120
        dlg.geometry("+%d+%d" % (x, y))
        threading.Thread(target=self._scan_mp3, daemon=True).start()
        self.cek_scan(dlg, lbl, lbl2, lbl3)

    def hentikan_scan(self):
        self.scan_user = True
        self.scan_batal = True

    def _drive_dipindai(self):
        """Hanya hard disk dan flashdisk; drive jaringan, CD/DVD, dan disket dilewati
        karena bisa membuat pencarian macet."""
        hasil = []
        try:
            import ctypes
            tipe = ctypes.windll.kernel32.GetDriveTypeW
            for h in "CDEFGHIJKLMNOPQRSTUVWXYZ":
                d = h + ":\\"
                if tipe(d) in (2, 3):  # 2 = removable (USB), 3 = hard disk
                    hasil.append(d)
        except Exception:
            hasil = [h + ":\\" for h in "CDEFGHIJKLMNOPQRSTUVWXYZ"
                     if os.path.exists(h + ":\\")]
        return hasil

    def _scan_mp3(self):
        lewati = {"windows", "program files", "program files (x86)", "programdata",
                  "appdata", "system volume information", "node_modules", "build",
                  "gradle", "venv", "site-packages", "__pycache__", "cache", "temp"}
        rumah = os.path.expanduser("~")
        awal = [os.path.join(rumah, n) for n in ("Music", "Musik", "Downloads", "Desktop", "Documents")]
        akar = [d for d in awal if os.path.isdir(d)] + self._drive_dipindai()
        dilihat = set()
        try:
            for a in akar:
                tumpukan = [a]
                while tumpukan:
                    if self.scan_batal:
                        return
                    folder = tumpukan.pop()
                    kunci = os.path.normcase(os.path.normpath(folder))
                    if kunci in dilihat:
                        continue
                    dilihat.add(kunci)
                    self.scan_dir = folder
                    self.scan_folder += 1
                    try:
                        with os.scandir(folder) as it:
                            for ent in it:
                                if self.scan_batal:
                                    return
                                try:
                                    if ent.is_dir(follow_symlinks=False):
                                        nama = ent.name.lower()
                                        if nama in lewati or nama.startswith((".", "$")):
                                            continue
                                        attr = getattr(ent.stat(follow_symlinks=False),
                                                       "st_file_attributes", 0)
                                        if attr & 0x400:  # junction/reparse point: bisa berputar
                                            continue
                                        tumpukan.append(ent.path)
                                    elif ent.name.lower().endswith(".mp3"):
                                        self.scan_hasil.append(ent.path)
                                except OSError:
                                    continue
                    except OSError:
                        continue
        finally:
            self.scan_selesai = True

    def cek_scan(self, dlg, lbl, lbl2, lbl3):
        lbl.config(text="Ditemukan: %d lagu" % len(self.scan_hasil))
        lbl2.config(text=potong(self.scan_dir, 48))
        lbl3.config(text="%d folder diperiksa  ·  %s" % (
            self.scan_folder, fmt(time.time() - self.scan_mulai)))
        if self.scan_selesai or self.scan_batal:
            dihentikan = self.scan_user
            self.scan_batal = True  # hentikan thread jika masih jalan
            dlg.destroy()
            jumlah = len(self.scan_hasil)
            self.tambah(list(self.scan_hasil))
            messagebox.showinfo("Selesai", ("Pencarian dihentikan.\n" if dihentikan else "")
                                + "%d file MP3 ditemukan dan ditambahkan ke daftar." % jumlah)
            return
        self.root.after(200, self.cek_scan, dlg, lbl, lbl2, lbl3)

    def tambah(self, files):
        ada = set(self.playlist)
        baru = [f for f in files if f not in ada and f.lower().endswith(EXT)]
        if not baru:
            return
        self.playlist.extend(baru)
        self.playlist.sort(key=lambda p: os.path.basename(p).lower())
        self.refresh_list()
        self.simpan_config()

    def hapus_daftar(self):
        if not messagebox.askyesno("Hapus daftar", "Kosongkan daftar lagu?"):
            return
        self.eng.close()
        self.playlist = []
        self.idx = -1
        self.btn_play.config(text="▶")
        self.refresh_list()
        self.tampil_info()
        self.simpan_config()

    def isi_list(self):
        self.listbox.delete(0, "end")
        for i, p in enumerate(self.playlist, 1):
            nama = os.path.splitext(os.path.basename(p))[0]
            self.listbox.insert("end", "%d. %s" % (i, nama))
        self.lbl_daftar.config(text="Daftar Lagu (%d)" % len(self.playlist))

    def refresh_list(self):
        self.isi_list()
        self.buat_urutan()
        self.tampil_info()
        if 0 <= self.idx < len(self.playlist):
            self.listbox.selection_set(self.idx)
        self.root.after(30, self.gulir_ke_lagu)

    def buat_urutan(self):
        n = len(self.playlist)
        self.order = list(range(n))
        if self.shuffle:
            random.shuffle(self.order)
            if self.idx in self.order:
                self.order.remove(self.idx)
                self.order.insert(0, self.idx)
        self.opos = self.order.index(self.idx) if self.idx in self.order else 0

    def klik_kanan(self, e):
        i = self.listbox.nearest(e.y)
        box = self.listbox.bbox(i) if i >= 0 else None
        if i < 0 or i >= len(self.playlist) or not box or e.y > box[1] + box[3]:
            return
        self.menu_idx = i
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(i)
        if self.popup is not None:
            self.popup.tutup()
        items = [("Hapus lagu permanen (file asli ikut terhapus)", self.hapus_lagu,
                  {"fg": MERAH_MENU}),
                 ("Ganti nama judul lagu", self.ganti_nama),
                 ("Cari lokasi lagu", self.cari_lokasi)]
        self.popup = PopMenu(self, items, e.x_root, e.y_root, bawah=False,
                             saat_tutup=self.pulihkan_pilihan)

    def gulir_ke_lagu(self):
        """Pastikan lagu yang sedang diputar (dan lagu sesudahnya) selalu terlihat di daftar."""
        n = len(self.playlist)
        if 0 <= self.idx < n:
            try:
                self.listbox.see(min(self.idx + 1, n - 1))
                self.listbox.see(self.idx)
            except tk.TclError:
                pass

    def pulihkan_pilihan(self):
        self.listbox.selection_clear(0, "end")
        if 0 <= self.idx < len(self.playlist):
            self.listbox.selection_set(self.idx)

    def hapus_lagu(self):
        i = self.menu_idx
        if not (0 <= i < len(self.playlist)):
            return
        path = self.playlist[i]
        nama = os.path.basename(path)
        if not messagebox.askyesno(
                "Hapus permanen",
                "File ini akan DIHAPUS PERMANEN dari komputer dan tidak bisa "
                "dikembalikan:\n\n%s\n\nLanjutkan?" % nama, icon="warning"):
            return
        if i == self.idx:
            self.eng.close()
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except Exception as ex:
            messagebox.showerror("Gagal menghapus", "%s\n\n%s" % (nama, ex))
            if i == self.idx:
                self.putar(i, mulai_jeda=True)
            return
        del self.playlist[i]
        if i == self.idx:
            self.idx = -1
            self.btn_play.config(text="▶")
        elif i < self.idx:
            self.idx -= 1
        self.refresh_list()
        self.simpan_config()

    def ganti_nama(self):
        i = self.menu_idx
        if not (0 <= i < len(self.playlist)):
            return
        lama = self.playlist[i]
        folder, berkas = os.path.split(lama)
        stem, ext = os.path.splitext(berkas)
        baru_stem = simpledialog.askstring("Ganti nama judul", "Judul baru:",
                                           initialvalue=stem, parent=self.root)
        if baru_stem is None:
            return
        baru_stem = baru_stem.strip().strip(".")
        for ch in '<>:"/\\|?*':
            baru_stem = baru_stem.replace(ch, "")
        if not baru_stem or baru_stem == stem:
            return
        baru = os.path.join(folder, baru_stem + ext)
        if os.path.exists(baru):
            messagebox.showerror("Gagal", "Sudah ada file dengan nama itu.")
            return
        sedang = (i == self.idx and self.eng.file is not None)
        if sedang:
            pos, jeda = self.eng.position(), self.eng.paused
            self.eng.close()
        try:
            os.rename(lama, baru)
            try:  # perbarui juga judul di tag lagu (jika ada)
                m = MutagenFile(baru, easy=True)
                if m is not None:
                    if m.tags is None:
                        m.add_tags()
                    m["title"] = [baru_stem]
                    m.save()
            except Exception:
                pass
            self.playlist[i] = baru
        except Exception as ex:
            messagebox.showerror("Gagal mengganti nama", str(ex))
        if sedang:
            self.putar(i, mulai_jeda=jeda)
            self.eng.seek(pos)
        self.refresh_list()
        self.simpan_config()

    def cari_lokasi(self):
        i = self.menu_idx
        if not (0 <= i < len(self.playlist)):
            return
        path = os.path.normpath(self.playlist[i])
        if not os.path.exists(path):
            messagebox.showerror("Tidak ditemukan", "File tidak ada lagi:\n" + path)
            return
        try:
            if os.name == "nt":
                subprocess.Popen('explorer /select,"%s"' % path)
            else:
                subprocess.Popen(["xdg-open", os.path.dirname(path)])
        except Exception as ex:
            messagebox.showerror("Gagal membuka lokasi", str(ex))

    def klik_ganda(self, _e):
        sel = self.listbox.curselection()
        if sel:
            self.putar(sel[0])

    # ----------------------------------------------------------- pemutaran
    def putar(self, i, mulai_jeda=False):
        if not (0 <= i < len(self.playlist)):
            return
        lama = self.idx
        try:
            self.eng.load(self.playlist[i], paused=mulai_jeda)
        except Exception as ex:
            messagebox.showerror("Gagal memutar",
                                 "%s\n\n%s" % (os.path.basename(self.playlist[i]), ex))
            return
        self.idx = i
        if i in self.order:
            self.opos = self.order.index(i)
        self.update_gain()
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set(i)
        self.gulir_ke_lagu()
        self.tampil_info()
        self.btn_play.config(text="▶" if mulai_jeda else "▮▮")
        if self.skin_random and i != lama:
            self.root.after(60, self.skin_acak)  # ganti lagu -> ganti skin

    def toggle(self):
        if self.idx < 0:
            if self.playlist:
                self.putar(self.order[0] if self.order else 0)
            return
        if self.eng.file is None:
            self.putar(self.idx)
            return
        self.eng.paused = not self.eng.paused
        self.btn_play.config(text="▶" if self.eng.paused else "▮▮")

    def next(self):
        if not self.playlist:
            return
        self.putar(self.order[(self.opos + 1) % len(self.order)])

    def prev(self):
        if not self.playlist:
            return
        if self.eng.position() > 3:
            self.eng.seek(0)
            return
        self.putar(self.order[(self.opos - 1) % len(self.order)])

    def selesai_lagu(self):
        # akhir daftar -> berhenti dalam mode PAUSE di lagu pertama
        if self.opos + 1 >= len(self.order):
            self.putar(self.order[0], mulai_jeda=True)
        else:
            self.putar(self.order[self.opos + 1])

    def lepas_seek(self, _e):
        if self.eng.file is not None:
            self.eng.seek(self.seek.get() / 1000.0 * self.eng.duration())
        self.dragging = False

    # --------------------------------------------------- ACAK / BOOST / VOL
    def toggle_acak(self):
        self.shuffle = not self.shuffle
        self.buat_urutan()
        self.warna_dot()

    def toggle_boost(self):
        self.boost = not self.boost
        self.update_gain()
        self.warna_dot()

    def warna_dot(self):
        self.cv_acak.itemconfig(self.id_acak, fill=LIT if self.shuffle else DOT_OFF)
        self.cv_boost.itemconfig(self.id_boost, fill=LIT if self.boost else DOT_OFF)

    def ubah_volume(self, d):
        self.volume = max(0, min(100, self.volume + d))
        self.update_volume()
        self.simpan_config()

    def update_gain(self):
        self.eng.gain = (self.volume / 100.0) * (4.0 if self.boost else 1.0)

    def update_volume(self):
        self.lbl_vol.config(text=str(self.volume))
        self.update_gain()
        self.bars.delete("all")
        nyala = self.volume // 10
        for k in range(10):  # k=0 paling bawah
            lebar = 14 + k * 2
            y2 = 59 - k * 6
            y1 = y2 - 4
            warna = LIT if k < nyala else UNLIT
            self.bars.create_rectangle(0, y1, lebar, y2, fill=warna, outline="")

    # --------------------------------------------------------------- timer
    def set_timer(self, menit):
        self.timer_end = time.time() + menit * 60 if menit > 0 else None
        if menit <= 0:
            self.btn_timer.config(text="")

    def timer_sendiri(self):
        m = simpledialog.askinteger("Timer", "Berhenti setelah berapa menit?",
                                    minvalue=1, maxvalue=1440, parent=self.root)
        if m:
            self.set_timer(m)

    # ---------------------------------------------------------------- tampil
    def tampil_info(self):
        n = len(self.playlist)
        if 0 <= self.idx < n:
            judul, artis, info = baca_info(self.playlist[self.idx])
            self.lbl_judul.config(text="Title: %d. %s" % (self.idx + 1, potong(judul, 34)))
            self.lbl_artis.config(text="Artist: " + potong(artis, 40))
            self.lbl_bitrate.config(text=info)
            self.lbl_track.config(text="Track: %d/%d" % (self.idx + 1, n))
            nxt = self.order[(self.opos + 1) % len(self.order)] if self.order else 0
            nama = os.path.splitext(os.path.basename(self.playlist[nxt]))[0]
            self.lbl_next.config(text=potong(nama, 42))
        else:
            self.lbl_judul.config(text="Title: -")
            self.lbl_artis.config(text="Artist: -")
            self.lbl_bitrate.config(text="")
            self.lbl_track.config(text="Track: 0/%d" % n)
            self.lbl_next.config(text="-")
        self.gambar_cover()
        self.art_status = ""
        self.tampil_art()
        self.muat_lirik()

    def logo_kecil(self):
        if getattr(self, "_logo_kecil", None) is None:
            try:
                im = Image.open(resource("icon.png")).convert("RGB").resize((62, 62), Image.LANCZOS)
                self._logo_kecil = ImageTk.PhotoImage(im)
            except Exception:
                self._logo_kecil = False
        return self._logo_kecil

    def gambar_cover(self):
        c = self.thumb
        c.delete("all")
        self.cover_img = None
        c.create_polygon(kotak_bulat(1, 1, 98, 74, 10), smooth=True, fill=THUMB_BG,
                         outline=BORDER, width=2)
        data = None
        if 0 <= self.idx < len(self.playlist):
            data = self.data_gambar(self.playlist[self.idx])
        if data:
            try:
                im = Image.open(io.BytesIO(data)).convert("RGB")
                im.thumbnail((88, 64), Image.LANCZOS)
                self.cover_img = ImageTk.PhotoImage(im)
                c.create_image(50, 38, image=self.cover_img)
                return
            except Exception:
                pass
        logo = self.logo_kecil()
        if logo:
            c.create_image(50, 38, image=logo)
        else:
            c.create_text(50, 38, text="♪", fill="white", font=F(30))

    def gambar_gelombang(self):
        """Penampil spektrum (equalizer) dari suara yang sedang diputar."""
        c = self.wave
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        if w < 30 or h < 20:
            return
        c.create_polygon(kotak_bulat(1, 1, w - 2, h - 2, 9), smooth=True, fill=WAVE_BG,
                         outline=BORDER, width=1)
        n, baris = 16, 10
        e = self.eng
        v = e.vis if (e.file is not None and not e.paused) else None
        tinggi = np.zeros(n)
        if v is not None and len(v) >= 256:
            x = np.asarray(v[-2048:], dtype=np.float32)
            x = x * np.hanning(len(x))
            mag = np.abs(np.fft.rfft(x)) / (len(x) / 4.0)
            freq = np.fft.rfftfreq(len(x), 1.0 / e.sr)
            tepi = np.geomspace(40, min(14000, e.sr / 2 - 100), n + 1)
            for i in range(n):
                m = (freq >= tepi[i]) & (freq < tepi[i + 1])
                if m.any():
                    db = 20 * np.log10(mag[m].max() + 1e-6)
                    tinggi[i] = min(max((db + 60) / 50.0, 0.0), 1.0)
        self.spek = np.maximum(tinggi, self.spek - 0.07)
        self.puncak = np.maximum(self.spek, self.puncak - 0.02)
        lebar = (w - 8) / n
        tb = (h - 6) / baris
        for i in range(n):
            x0 = 4 + i * lebar
            for r in range(int(self.spek[i] * baris + 0.5)):
                y1 = h - 3 - r * tb
                c.create_rectangle(x0 + 1, y1 - tb + 1, x0 + lebar - 1, y1,
                                   fill=campur(WAVE_FG, BTN, r / (baris - 1)), outline="")
            p = int(self.puncak[i] * baris + 0.5)
            if p > int(self.spek[i] * baris + 0.5) and p > 0:
                y1 = h - 3 - (p - 1) * tb
                c.create_rectangle(x0 + 1, y1 - tb + 1, x0 + lebar - 1, y1,
                                   fill=WAVE_FG, outline="")

    def tick(self):
        try:
            self.tick_isi()
        except Exception:
            catat()
        finally:
            self.root.after(60, self.tick)

    def set_waktu(self, maju, mundur, total):
        self.lbl_maju.config(text=maju)
        self.lbl_mundur.config(text=mundur)
        self.lbl_total.config(text=total)

    def tick_isi(self):
        self.proses_lirik_q()
        self.proses_art_q()
        self.sinkron_lirik()
        e = self.eng
        if e.file is not None:
            e.pulih()
            if e.ended:
                e.ended = False
                self.selesai_lagu()
            dur = e.duration()
            pos = e.position()
            self.set_waktu(fmt(pos), "-" + fmt(dur - pos), fmt(dur))
            if not self.dragging and dur > 0:
                self.seek.set(int(pos / dur * 1000))
        else:
            self.set_waktu("0:00", "-0:00", "0:00")
        # timer berhenti
        if self.timer_end is not None:
            sisa = self.timer_end - time.time()
            if sisa <= 0:
                self.timer_end = None
                if not e.paused:
                    e.paused = True
                    self.btn_play.config(text="▶")
                self.btn_timer.config(text="")
            else:
                self.btn_timer.config(text=" " + fmt(sisa))
        self.gambar_gelombang()

    # ------------------------------------------------------------------ menu
    def buka_menu(self):
        if self.popup is not None:
            self.popup.tutup()
            return
        x = self.area.winfo_rootx()
        y = self.bawah.winfo_rooty()  # tepi bawah kotak musik = tepi atas bilah bawah
        self.popup = PopMenu(self, self.items_menu(), x, y, bawah=True)

    def items_menu(self):
        return [
            ("Tambah lagu…", self.tambah_lagu),
            ("Tambah folder…", self.tambah_folder),
            ("Cari semua lagu di perangkat", self.cari_semua),
            ("Hapus daftar", self.hapus_daftar, {"fg": MERAH_MENU}),
            ("-",),
            ("Lirik", self.toggle_lirik, {"cek": self.mode_lirik}),
            ("Album Art", self.toggle_art, {"cek": self.mode_art}),
            ("Skin", self.items_skin()),
            ("Timer", self.items_timer()),
            ("-",),
            ("Tentang", self.tentang),
        ]

    def items_timer(self):
        return [
            ("10 menit", lambda: self.set_timer(10)),
            ("15 menit", lambda: self.set_timer(15)),
            ("30 menit", lambda: self.set_timer(30)),
            ("1 jam", lambda: self.set_timer(60)),
            ("Atur sendiri…", self.timer_sendiri),
            ("-",),
            ("Batalkan timer", lambda: self.set_timer(0)),
        ]

    def popup_timer(self):
        if self.popup is not None:
            self.popup.tutup()
            return
        x = self.btn_timer.winfo_rootx() + self.btn_timer.winfo_width()
        y = self.btn_timer.winfo_rooty() + self.btn_timer.winfo_height()
        self.popup = PopMenu(self, self.items_timer(), x, y, bawah=False, kanan=True)

    # ------------------------------------------------------------------ skin
    def items_skin(self):
        def paket(kumpulan):
            return [(n, (lambda n=n, d=d: self.ganti_skin(d, n)),
                     {"cek": n == self.skin_nama}) for n, d in kumpulan.items()]

        items = [("Skin Random: " + ("ON" if self.skin_random else "OFF"),
                  self.toggle_skin_random, {"cek": self.skin_random}),
                 ("-",),
                 ("Modern", paket(SKINS_MODERN)), ("Klasik", paket(SKINS_KLASIK))]
        saya = self.daftar_skin_saya()
        if saya:
            items.append(("Skin saya", paket(saya)))
        items += [("-",),
                  ("Atur warna…", self.atur_warna),
                  ("Save as skin…", self.simpan_skin),
                  ("Muat skin dari file…", self.muat_skin_file)]
        return items

    def daftar_skin_saya(self):
        hasil = {}
        for folder in (SKIN_CADANGAN, SKIN_DIR):
            try:
                for n in sorted(os.listdir(folder)):
                    if n.lower().endswith(".json"):
                        try:
                            with open(os.path.join(folder, n), "r", encoding="utf-8") as f:
                                d = json.load(f)
                            if isinstance(d, dict):
                                hasil[os.path.splitext(n)[0]] = d
                        except Exception:
                            pass
            except Exception:
                pass
        return hasil

    def bersih_skin(self, d):
        hasil = dict(SKIN_ASLI)
        if isinstance(d, dict):
            for k in KUNCI:
                v = d.get(k)
                if isinstance(v, str):
                    try:
                        self.root.winfo_rgb(v)
                        hasil[k] = v
                    except tk.TclError:
                        pass
        return hasil

    def ganti_skin(self, d, nama):
        self.skin = self.bersih_skin(d)
        self.skin_nama = nama
        pakai_skin(self.skin)
        self.bangun_ulang()
        self.simpan_config()
        self.tampil_notif("Skin: " + nama)

    def bangun_ulang(self):
        """Bangun ulang tampilan dengan warna skin yang baru (lagu tetap berjalan)."""
        r = self.root
        r.configure(bg=BG)
        for w in list(r.winfo_children()):
            if isinstance(w, (tk.Frame, tk.Menu)):
                w.destroy()
        self.buat_ui()
        self.isi_list()
        self.tampil_info()
        self.pulihkan_pilihan()
        self.root.after(30, self.gulir_ke_lagu)
        self.update_volume()
        self.warna_dot()
        jeda = self.eng.file is None or self.eng.paused
        self.btn_play.config(text="▶" if jeda else "▮▮")

    def turunan(self, d):
        d = dict(d)
        d["head_fg"] = kontras(d["head"])
        d["btn_fg"] = kontras(d["btn"])
        d["wave_bg"] = d["head"]
        d["wave_fg"] = kontras(d["head"])
        d["sel_bg"] = d["btn"]
        d["sel_fg"] = kontras(d["btn"])
        d["dot_off"] = d["btn"]
        d["border"] = d["head"] if d["head"] != d["panel"] else d["text"]
        return d

    def atur_warna(self):
        kerja = dict(self.skin)
        dlg = tk.Toplevel(self.root)
        dlg.title("Atur warna")
        dlg.configure(bg=BG)
        dlg.transient(self.root)
        dlg.resizable(False, False)
        swatch = {}

        def pilih(k):
            c = colorchooser.askcolor(color=kerja[k], parent=dlg, title="Pilih warna")
            if c and c[1]:
                kerja[k] = c[1]
                swatch[k].bgc = c[1]
                swatch[k].gambar()

        baris = (("Latar", "bg"), ("Bilah atas/bawah", "head"), ("Panel", "panel"),
                 ("Teks", "text"), ("Tombol", "btn"), ("Indikator/bar", "lit"))
        for i, (lbl, k) in enumerate(baris):
            tk.Label(dlg, text=lbl, bg=BG, fg=TEXT, font=F(9), anchor="w",
                     width=16).grid(row=i, column=0, padx=10, pady=3)
            b = TombolBulat(dlg, "", lambda k=k: pilih(k), kerja[k], kerja[k], F(9),
                            tinggi=22, lebar=70)
            b.grid(row=i, column=1, padx=10)
            swatch[k] = b

        def terapkan():
            d = self.turunan(kerja)
            dlg.destroy()
            self.ganti_skin(d, "Kustom")

        tombol = tk.Frame(dlg, bg=BG)
        tombol.grid(row=len(baris), column=0, columnspan=2, pady=10)
        TombolBulat(tombol, "Terapkan", terapkan, BTN, BTN_FG, F(9, "bold"),
                    tinggi=26, lebar=84).pack(side="left", padx=4)
        TombolBulat(tombol, "Tutup", dlg.destroy, VOLBTN, kontras(VOLBTN), F(9),
                    tinggi=26, lebar=70).pack(side="left", padx=4)
        dlg.geometry("+%d+%d" % (self.root.winfo_rootx() + 20, self.root.winfo_rooty() + 60))

    def simpan_skin(self):
        folder = self.folder_skin_tulis()
        awal = self.skin_nama if self.skin_nama not in ("Kustom", "") else "Skin saya"
        f = filedialog.asksaveasfilename(
            title="Save as skin", initialdir=folder, defaultextension=".json",
            initialfile=awal.replace(" ", "_") + ".json",
            filetypes=[("Skin Jukebox-PC", "*.json")])
        if not f:
            return
        nama = os.path.splitext(os.path.basename(f))[0]
        try:
            with open(f, "w", encoding="utf-8") as fh:
                json.dump(self.skin, fh, indent=2)
        except Exception as ex:
            messagebox.showerror("Gagal menyimpan skin", str(ex))
            return
        self.skin_nama = nama
        self.simpan_config()
        messagebox.showinfo("Skin tersimpan",
                            "Skin disimpan sebagai:\n%s\n\nSkin di folder ini otomatis "
                            "muncul di Menu → Skin → Skin saya." % f)

    def muat_skin_file(self):
        f = filedialog.askopenfilename(
            title="Muat skin", initialdir=SKIN_DIR if os.path.isdir(SKIN_DIR) else SKIN_CADANGAN,
            filetypes=[("Skin Jukebox-PC", "*.json")])
        if not f:
            return
        try:
            with open(f, "r", encoding="utf-8") as fh:
                d = json.load(fh)
            if not isinstance(d, dict):
                raise ValueError("Format skin tidak dikenali")
        except Exception as ex:
            messagebox.showerror("Gagal memuat skin", str(ex))
            return
        self.ganti_skin(d, os.path.splitext(os.path.basename(f))[0])

    # ----------------------------------------------------------------- lirik
    def kunci_lagu(self, path):
        stem = os.path.splitext(os.path.basename(path))[0].lower()
        return hashlib.md5(stem.encode("utf-8")).hexdigest()[:16]

    def berkas_lirik(self, key):
        return berkas_data(LIRIK_DIR, LIRIK_CADANGAN, key + ".json")

    def toggle_lirik(self):
        self.mode_lirik = not self.mode_lirik
        if self.mode_lirik:
            self.mode_art = False
        self.terapkan_mode_lirik()
        if self.mode_lirik:
            self.muat_lirik()

    def terapkan_mode_lirik(self):
        for f in (self.frame_daftar, self.frame_lirik, self.frame_art):
            f.pack_forget()
        self.lirik_aktif = -2
        self.lirik_scroll_untuk = -2
        if self.mode_lirik:
            self.frame_lirik.pack(fill="both", expand=True)
            self.tulis_lirik(self.lirik_teks or "Putar atau pilih lagu untuk mencari lirik.")
        elif self.mode_art:
            self.frame_art.pack(fill="both", expand=True)
            self.tampil_art()
        else:
            self.frame_daftar.pack(fill="both", expand=True)
            self.root.after(30, self.gulir_ke_lagu)
        self.warna_ikon_lirik()
        self.warna_ikon_art()

    def tulis_lirik(self, teks):
        t = self.txt_lirik
        t.config(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", teks)
        t.tag_add("tengah", "1.0", "end")
        t.config(state="disabled")
        t.yview_moveto(0)
        self.lirik_aktif = -2
        self.lirik_scroll_untuk = -2

    def set_lirik(self, teks, ada=False):
        """Tampilkan pesan biasa (mis. 'Mencari lirik…') tanpa sinkronisasi."""
        self.lirik_data = None
        self.lirik_waktu, self.lirik_nomor = [], []
        self.lirik_teks = teks
        self.lirik_ada = ada
        if self.mode_lirik:
            self.tulis_lirik(teks)

    def set_data(self, data):
        """Tampilkan lirik; jika ada versi bertanda waktu, baris aktif akan menyala."""
        self.lirik_data = data
        baris, waktu, nomor = [], [], []
        kepala = data.get("kepala", "")
        if kepala:
            baris += [kepala, ""]
        if data.get("lrc"):
            for w, teks in parse_lrc(data["lrc"]):
                baris.append(teks)
                waktu.append(w)
                nomor.append(len(baris))  # nomor baris di kotak teks (mulai dari 1)
        else:
            baris += (data.get("plain") or "").splitlines()
        self.lirik_waktu, self.lirik_nomor = waktu, nomor
        self.lirik_teks = "\n".join(baris)
        self.lirik_ada = True
        if self.mode_lirik:
            self.tulis_lirik(self.lirik_teks)

    def muat_lirik(self, paksa=False):
        if not self.mode_lirik:
            return
        if not (0 <= self.idx < len(self.playlist)):
            self.set_lirik("Putar atau pilih lagu untuk mencari lirik.")
            return
        path = self.playlist[self.idx]
        key = self.kunci_lagu(path)
        if not paksa:
            if key == self.lirik_key and self.lirik_teks:
                self.tulis_lirik(self.lirik_teks)
                return
            try:
                with open(self.berkas_lirik(key), "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, dict) and (data.get("plain") or data.get("lrc")):
                    self.lirik_key = key
                    self.set_data(data)
                    return
            except Exception:
                pass
        self.lirik_key = key
        self.lirik_token += 1
        self.set_lirik("Mencari lirik…")
        judul, artis, _ = baca_info(path)
        dur = self.eng.duration() if self.eng.file is not None else 0
        nama = os.path.splitext(os.path.basename(path))[0]
        threading.Thread(target=self._cari_lirik,
                         args=(self.lirik_token, key, judul, artis, nama, dur),
                         daemon=True).start()

    def _cari_lirik(self, token, key, judul, artis, nama, dur):
        try:
            data = cari_lirik_online(judul, artis, nama, dur)
            self.lirik_q.put((token, key, data, False))
        except Exception:
            self.lirik_q.put((token, key, None, True))

    def proses_lirik_q(self):
        while True:
            try:
                token, key, data, gagal = self.lirik_q.get_nowait()
            except queue.Empty:
                return
            if token != self.lirik_token or key != self.lirik_key:
                continue
            if data:
                self.simpan_cache_lirik(key, data)
                self.set_data(data)
            elif gagal:
                self.set_lirik("Tidak bisa terhubung ke internet.\n\n"
                               "Klik Download untuk mencari lirik yang pas.")
            else:
                self.set_lirik("Lirik tidak ditemukan.\n\n"
                               "Klik Download untuk mencari lirik yang pas.")

    def lirik_manual_set(self, _e=None):
        """Pengguna menggulung sendiri: hentikan gulir otomatis selama beberapa detik."""
        self.lirik_manual = time.time() + 6

    def sinkron_lirik(self):
        """Nyalakan baris lirik yang sedang dinyanyikan dan gulir otomatis."""
        if not (self.mode_lirik and self.lirik_jalan and self.lirik_ada
                and self.eng.file is not None):
            return
        t = self.txt_lirik
        p = self.eng.posisi_dengar()
        boleh_gulir = time.time() >= self.lirik_manual
        if self.lirik_waktu:  # lirik bertanda waktu: sorot baris yang sedang dinyanyikan
            i = bisect.bisect_right(self.lirik_waktu, p) - 1
            if i != self.lirik_aktif:
                self.lirik_aktif = i
                t.tag_remove("aktif", "1.0", "end")
                t.tag_remove("lalu", "1.0", "end")
                if i >= 0:
                    ln = self.lirik_nomor[i]
                    t.tag_add("aktif", "%d.0" % ln, "%d.end" % ln)
                    t.tag_add("lalu", "1.0", "%d.0" % ln)
            if boleh_gulir and i != self.lirik_scroll_untuk:
                self.lirik_scroll_untuk = i
                if i >= 0:
                    t.yview("%d.0" % max(self.lirik_nomor[i] - 1, 1))
                else:
                    t.yview_moveto(0)
        elif boleh_gulir:  # tanpa waktu: gulir perlahan mengikuti jalannya lagu
            dur = self.eng.duration()
            first, last = t.yview()
            lihat = last - first
            if dur > 0 and lihat < 1.0:
                frac = min(max((p - 0.06 * dur) / (0.88 * dur), 0.0), 1.0)
                t.yview_moveto(frac * (1.0 - lihat))

    def simpan_cache_lirik(self, key, data):
        try:
            tujuan = os.path.join(folder_tulis(LIRIK_DIR, LIRIK_CADANGAN), key + ".json")
            with open(tujuan, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False)
        except Exception:
            pass

    def unduh_lirik(self):
        """Tombol Download: buka pencarian lirik agar bisa memilih lirik yang paling pas."""
        if not (0 <= self.idx < len(self.playlist)):
            messagebox.showinfo("Lirik", "Putar atau pilih lagu dulu.")
            return
        path = self.playlist[self.idx]
        key = self.kunci_lagu(path)
        nama = os.path.splitext(os.path.basename(path))[0]
        dur = self.eng.duration() if self.eng.file is not None else 0
        hasil_list = []
        qq = queue.Queue()

        dlg = tk.Toplevel(self.root)
        dlg.title("Cari lirik")
        dlg.configure(bg=BG)
        dlg.transient(self.root)
        dlg.geometry("%dx%d+%d+%d" % (max(self.root.winfo_width() - 10, 280), 330,
                                      self.root.winfo_rootx() + 5, self.root.winfo_rooty() + 60))
        tk.Label(dlg, text="Cari lirik (artis dan judul):", bg=BG, fg=TEXT, font=F(9, "bold"),
                 anchor="w").pack(fill="x", padx=8, pady=(8, 2))
        baris = tk.Frame(dlg, bg=BG)
        baris.pack(fill="x", padx=8)
        var = tk.StringVar(value=bersihkan_judul(nama).replace(" - ", " "))
        kolom = PanelBulat(baris, radius=8)
        kolom.pack(side="left", fill="x", expand=True, padx=(0, 4))
        entry = tk.Entry(kolom.isi, textvariable=var, font=F(9), bd=0, relief="flat",
                         bg=PANEL, fg=TEXT, insertbackground=TEXT, highlightthickness=0)
        entry.pack(fill="x", padx=2)
        status = tk.Label(dlg, text="", bg=BG, fg=TEXT, font=F(8), anchor="w")
        status.pack(fill="x", padx=8, pady=2)
        kotak = panel(dlg)
        kotak.pack(fill="both", expand=True, padx=8)
        lb = tk.Listbox(kotak.isi, bg=PANEL, fg=TEXT, font=F(8), selectbackground=SEL_BG,
                        selectforeground=SEL_FG, activestyle="none", borderwidth=0,
                        highlightthickness=0)
        lb.pack(fill="both", expand=True)

        def kerja(q):
            try:
                qq.put(("ok", q, cari_daftar_lirik(q)))
            except Exception:
                qq.put(("err", q, None))

        def cek():
            try:
                jenis, q, data = qq.get_nowait()
            except queue.Empty:
                try:
                    dlg.after(150, cek)
                except tk.TclError:
                    pass
                return
            try:
                if jenis == "err":
                    status.config(text="Tidak bisa terhubung ke internet.")
                    return
                urut = urutkan_hasil(data, kata_kunci(q), dur)[:30]
                hasil_list[:] = urut
                lb.delete(0, "end")
                for h in urut:
                    d = int(h.get("duration") or 0)
                    tanda = "sinkron" if sinkron_ok(h, dur) else "teks"
                    if sinkron_ok(h, dur) and durasi_beda(h, dur):
                        tanda = "sinkron, durasi beda"
                    lb.insert("end", "%s - %s  (%d:%02d, %s)" % (
                        h.get("artistName", ""), h.get("trackName", ""), d // 60, d % 60, tanda))
                if urut:
                    lb.selection_set(0)
                    status.config(text="%d hasil. Pilih yang pas lalu klik Pakai." % len(urut))
                else:
                    status.config(text="Tidak ditemukan. Ubah kata kunci lalu klik Cari.")
            except tk.TclError:
                pass

        def cari(_e=None):
            q = var.get().strip()
            if not q:
                return
            status.config(text="Mencari…")
            lb.delete(0, "end")
            hasil_list.clear()
            threading.Thread(target=kerja, args=(q,), daemon=True).start()
            cek()

        def pakai(_e=None):
            sel = lb.curselection()
            if not sel or sel[0] >= len(hasil_list):
                return
            data = buat_data(hasil_list[sel[0]], dur)
            self.lirik_token += 1  # batalkan pencarian otomatis yang mungkin masih berjalan
            self.lirik_key = key
            self.simpan_cache_lirik(key, data)
            dlg.destroy()
            if not self.mode_lirik:
                self.mode_lirik = True
                self.mode_art = False
                self.terapkan_mode_lirik()
            self.set_data(data)

        TombolBulat(baris, "Cari", cari, VOLBTN, kontras(VOLBTN), F(8, "bold"),
                    tinggi=26, lebar=54).pack(side="left")
        tombol = tk.Frame(dlg, bg=BG)
        tombol.pack(fill="x", padx=8, pady=8)
        TombolBulat(tombol, "Pakai", pakai, BTN, BTN_FG, F(9, "bold"),
                    tinggi=26, lebar=80).pack(side="right", padx=(4, 0))
        TombolBulat(tombol, "Tutup", dlg.destroy, VOLBTN, kontras(VOLBTN), F(9),
                    tinggi=26, lebar=70).pack(side="right")
        entry.bind("<Return>", cari)
        lb.bind("<Double-Button-1>", pakai)
        entry.focus_set()
        cari()

    def simpan_lirik(self):
        if not self.lirik_ada:
            messagebox.showinfo("Lirik", "Belum ada lirik untuk disimpan.")
            return
        awal = "lirik"
        if 0 <= self.idx < len(self.playlist):
            awal = os.path.splitext(os.path.basename(self.playlist[self.idx]))[0]
        f = filedialog.asksaveasfilename(
            title="Save As lirik", defaultextension=".txt", initialfile=awal + ".txt",
            filetypes=[("Teks", "*.txt"), ("LRC (bertanda waktu)", "*.lrc"),
                       ("Semua", "*.*")])
        if not f:
            return
        isi = self.lirik_teks
        data = self.lirik_data or {}
        if f.lower().endswith(".lrc") and data.get("lrc"):
            isi = data["lrc"]
        try:
            with open(f, "w", encoding="utf-8") as fh:
                fh.write(isi)
        except Exception as ex:
            messagebox.showerror("Gagal menyimpan", str(ex))

    def hapus_lirik(self):
        if not self.lirik_ada:
            return
        if not messagebox.askyesno("Hapus lirik", "Hapus lirik lagu ini dari penyimpanan?"):
            return
        if self.lirik_key:
            try:
                hapus_berkas_data(LIRIK_DIR, LIRIK_CADANGAN, self.lirik_key + ".json")
            except Exception:
                pass
        self.set_lirik("Lirik dihapus.\n\nKlik Download untuk mencari lirik yang pas.")

    # ------------------------------------------------------------- album art
    def kunci_art(self):
        if 0 <= self.idx < len(self.playlist):
            return self.kunci_lagu(self.playlist[self.idx])
        return None

    def berkas_art(self, key):
        return berkas_data(ART_DIR, ART_CADANGAN, key + ".jpg")

    def data_gambar(self, path):
        """Gambar sampul lagu: yang diunduh/disisipkan lewat aplikasi lebih dulu,
        lalu gambar yang tertanam di file lagu."""
        try:
            with open(self.berkas_art(self.kunci_lagu(path)), "rb") as f:
                return f.read()
        except Exception:
            pass
        return ambil_cover(path)

    def simpan_art_cache(self, key, data):
        try:
            im = Image.open(io.BytesIO(data)).convert("RGB")
            im.thumbnail((800, 800), Image.LANCZOS)
            tujuan = os.path.join(folder_tulis(ART_DIR, ART_CADANGAN), key + ".jpg")
            im.save(tujuan, "JPEG", quality=90)
            return True
        except Exception:
            return False

    def toggle_art(self):
        self.mode_art = not self.mode_art
        if self.mode_art:
            self.mode_lirik = False
        self.terapkan_mode_lirik()
        if self.mode_art:
            self.tampil_art()

    def tampil_art(self):
        if not self.mode_art:
            return
        self.art_pil = None
        if 0 <= self.idx < len(self.playlist):
            data = self.data_gambar(self.playlist[self.idx])
            if data:
                try:
                    self.art_pil = Image.open(io.BytesIO(data)).convert("RGB")
                except Exception:
                    self.art_pil = None
        self.gambar_art()

    def gambar_art(self):
        c = self.cv_art
        c.delete("all")
        self.art_tk = None
        w, h = c.winfo_width(), c.winfo_height()
        if w < 20 or h < 20:
            return
        if self.art_pil is not None:
            im = self.art_pil.copy()
            im.thumbnail((w - 8, h - 8), Image.LANCZOS)
            self.art_tk = ImageTk.PhotoImage(im)
            c.create_image(w // 2, h // 2, image=self.art_tk)
        else:
            if self.art_status:
                teks = self.art_status
            elif 0 <= self.idx < len(self.playlist):
                teks = "Belum ada gambar sampul.\n\nKlik Download atau Insert."
            else:
                teks = "Putar atau pilih lagu dulu."
            c.create_text(w // 2, h // 2, text=teks, fill=TEXT, font=F(8),
                          width=w - 20, justify="center")

    def segarkan_gambar(self):
        self.gambar_cover()
        self.tampil_art()

    def unduh_art(self):
        key = self.kunci_art()
        if key is None:
            messagebox.showinfo("Album Art", "Putar atau pilih lagu dulu.")
            return
        if self.art_pil is not None:  # sudah ada gambar: langsung ke pencarian manual untuk menggantinya
            self.dialog_cari_art()
            return
        path = self.playlist[self.idx]
        self.art_token += 1
        self.art_status = "Mencari gambar sampul…"
        self.gambar_art()
        judul, artis, _ = baca_info(path)
        nama = os.path.splitext(os.path.basename(path))[0]
        threading.Thread(target=self._cari_art, args=(self.art_token, key, judul, artis, nama),
                         daemon=True).start()

    def dialog_cari_art(self):
        """Pencarian gambar sampul manual: ubah kata kunci, lihat pratinjau, pilih yang pas."""
        if not (0 <= self.idx < len(self.playlist)):
            messagebox.showinfo("Album Art", "Putar atau pilih lagu dulu.")
            return
        path = self.playlist[self.idx]
        key = self.kunci_lagu(path)
        nama = os.path.splitext(os.path.basename(path))[0]
        hasil_list = []
        cache_kecil = {}
        qq = queue.Queue()
        ref = []

        dlg = tk.Toplevel(self.root)
        dlg.title("Cari gambar album")
        dlg.configure(bg=BG)
        dlg.transient(self.root)
        dlg.geometry("%dx%d+%d+%d" % (max(self.root.winfo_width() - 10, 290), 470,
                                      self.root.winfo_rootx() + 5, self.root.winfo_rooty() + 40))
        tk.Label(dlg, text="Cari gambar album (artis dan judul):", bg=BG, fg=TEXT,
                 font=F(9, "bold"), anchor="w").pack(fill="x", padx=8, pady=(8, 2))
        baris = tk.Frame(dlg, bg=BG)
        baris.pack(fill="x", padx=8)
        var = tk.StringVar(value=bersihkan_judul(nama).replace(" - ", " "))
        kolom = PanelBulat(baris, radius=8)
        kolom.pack(side="left", fill="x", expand=True, padx=(0, 4))
        entry = tk.Entry(kolom.isi, textvariable=var, font=F(9), bd=0, relief="flat",
                         bg=PANEL, fg=TEXT, insertbackground=TEXT, highlightthickness=0)
        entry.pack(fill="x", padx=2)
        status = tk.Label(dlg, text="", bg=BG, fg=TEXT, font=F(8), anchor="w")
        status.pack(fill="x", padx=8, pady=2)
        kotak = panel(dlg)
        kotak.pack(fill="both", expand=True, padx=8)
        lb = tk.Listbox(kotak.isi, bg=PANEL, fg=TEXT, font=F(8), selectbackground=SEL_BG,
                        selectforeground=SEL_FG, activestyle="none", borderwidth=0,
                        highlightthickness=0, height=6)
        lb.pack(fill="both", expand=True)
        pv = tk.Canvas(dlg, width=116, height=116, bg=BG, highlightthickness=0)
        pv.pack(pady=4)

        def gambar_pv(data):
            pv.delete("all")
            pv.create_polygon(kotak_bulat(1, 1, 114, 114, 10), smooth=True, fill=THUMB_BG,
                              outline=BORDER, width=2)
            if not data:
                return
            try:
                im = Image.open(io.BytesIO(data)).convert("RGB")
                im.thumbnail((104, 104), Image.LANCZOS)
                foto = ImageTk.PhotoImage(im)
                ref[:] = [foto]
                pv.create_image(58, 58, image=foto)
            except Exception:
                pass

        gambar_pv(None)

        def kerja_cari(q):
            try:
                qq.put(("hasil", q, cari_daftar_art(q)))
            except Exception:
                qq.put(("galat", q, None))

        def kerja_img(url, kunci):
            try:
                qq.put((kunci, url, http_bytes(url)))
            except Exception:
                qq.put((kunci, url, None))

        def terpilih():
            sel = lb.curselection()
            return hasil_list[sel[0]] if sel and sel[0] < len(hasil_list) else None

        def pilih_item(_e=None):
            h = terpilih()
            if h is None:
                return
            if h["kecil"] in cache_kecil:
                gambar_pv(cache_kecil[h["kecil"]])
            else:
                gambar_pv(None)
                threading.Thread(target=kerja_img, args=(h["kecil"], "kecil"), daemon=True).start()

        def cek():
            try:
                if not dlg.winfo_exists():
                    return
                while True:
                    try:
                        jenis, a, b = qq.get_nowait()
                    except queue.Empty:
                        break
                    if jenis == "galat":
                        status.config(text="Tidak bisa terhubung ke internet.")
                    elif jenis == "hasil":
                        hasil_list[:] = b
                        lb.delete(0, "end")
                        for h in b:
                            lb.insert("end", h["label"])
                        if b:
                            lb.selection_set(0)
                            status.config(text="%d hasil. Pilih yang pas lalu klik Pakai." % len(b))
                            pilih_item()
                        else:
                            status.config(text="Tidak ditemukan. Ubah kata kunci lalu klik Cari.")
                    elif jenis == "kecil":
                        if b:
                            cache_kecil[a] = b
                        h = terpilih()
                        if h is not None and h["kecil"] == a and b:
                            gambar_pv(b)
                    elif jenis == "besar":
                        if b and self.simpan_art_cache(key, b):
                            dlg.destroy()
                            self.art_status = ""
                            self.segarkan_gambar()
                            return
                        status.config(text="Gagal mengunduh gambar. Coba pilihan lain.")
                dlg.after(150, cek)
            except tk.TclError:
                return

        def cari(_e=None):
            q = var.get().strip()
            if not q:
                return
            status.config(text="Mencari…")
            lb.delete(0, "end")
            hasil_list.clear()
            gambar_pv(None)
            threading.Thread(target=kerja_cari, args=(q,), daemon=True).start()

        def pakai(_e=None):
            h = terpilih()
            if h is None:
                return
            status.config(text="Mengunduh gambar…")
            threading.Thread(target=kerja_img, args=(h["besar"], "besar"), daemon=True).start()

        TombolBulat(baris, "Cari", cari, VOLBTN, kontras(VOLBTN), F(8, "bold"),
                    tinggi=26, lebar=54).pack(side="left")
        tombol = tk.Frame(dlg, bg=BG)
        tombol.pack(fill="x", padx=8, pady=8)
        TombolBulat(tombol, "Pakai", pakai, BTN, BTN_FG, F(9, "bold"),
                    tinggi=26, lebar=80).pack(side="right", padx=(4, 0))
        TombolBulat(tombol, "Tutup", dlg.destroy, VOLBTN, kontras(VOLBTN), F(9),
                    tinggi=26, lebar=70).pack(side="right")
        entry.bind("<Return>", cari)
        lb.bind("<<ListboxSelect>>", pilih_item)
        lb.bind("<Double-Button-1>", pakai)
        entry.focus_set()
        cek()
        cari()

    def _cari_art(self, token, key, judul, artis, nama):
        try:
            data = cari_art_online(judul, artis, nama)
            self.art_q.put((token, key, data, False))
        except Exception:
            self.art_q.put((token, key, None, True))

    def proses_art_q(self):
        while True:
            try:
                token, key, data, gagal = self.art_q.get_nowait()
            except queue.Empty:
                return
            if data and self.simpan_art_cache(key, data):
                self.art_status = ""
                self.segarkan_gambar()
            elif key == self.kunci_art() and token == self.art_token:
                if gagal:
                    self.art_status = ("Tidak bisa terhubung ke internet.\n\n"
                                       "Klik Download untuk mencoba lagi.")
                    self.gambar_art()
                else:
                    self.art_status = "Tidak ditemukan otomatis.\n\nMembuka pencarian manual…"
                    self.gambar_art()
                    self.root.after(250, self.dialog_cari_art)

    def sisip_art(self):
        key = self.kunci_art()
        if key is None:
            messagebox.showinfo("Album Art", "Putar atau pilih lagu dulu.")
            return
        f = filedialog.askopenfilename(
            title="Insert",
            filetypes=[("Gambar", "*.jpg *.jpeg *.png *.bmp *.webp"), ("Semua", "*.*")])
        if not f:
            return
        try:
            with open(f, "rb") as fh:
                data = fh.read()
        except Exception as ex:
            messagebox.showerror("Gagal membuka gambar", str(ex))
            return
        if not self.simpan_art_cache(key, data):
            messagebox.showerror("Gagal", "File itu bukan gambar yang bisa dibaca.")
            return
        self.art_status = ""
        self.segarkan_gambar()

    def simpan_art(self):
        if self.art_pil is None:
            messagebox.showinfo("Album Art", "Belum ada gambar untuk disimpan.")
            return
        awal = "album_art"
        if 0 <= self.idx < len(self.playlist):
            awal = os.path.splitext(os.path.basename(self.playlist[self.idx]))[0]
        f = filedialog.asksaveasfilename(
            title="Save As gambar", defaultextension=".png", initialfile=awal + ".png",
            filetypes=[("PNG", "*.png"), ("JPEG", "*.jpg"), ("Semua", "*.*")])
        if not f:
            return
        try:
            im = self.art_pil
            if f.lower().endswith((".jpg", ".jpeg")):
                im = im.convert("RGB")
            im.save(f)
        except Exception as ex:
            messagebox.showerror("Gagal menyimpan", str(ex))

    def hapus_art(self):
        key = self.kunci_art()
        if key is None:
            return
        berkas = self.berkas_art(key)
        if os.path.exists(berkas):
            if not messagebox.askyesno("Hapus gambar",
                                       "Hapus gambar sampul yang disimpan aplikasi untuk lagu ini?"):
                return
            try:
                hapus_berkas_data(ART_DIR, ART_CADANGAN, key + ".jpg")
            except Exception as ex:
                messagebox.showerror("Gagal menghapus", str(ex))
                return
            self.art_status = ""
            self.segarkan_gambar()
        elif ambil_cover(self.playlist[self.idx]):
            messagebox.showinfo(
                "Album Art",
                "Gambar ini tertanam di dalam file lagu, jadi tidak dihapus dari file.\n\n"
                "Tombol Delete hanya menghapus gambar yang diunduh atau disisipkan lewat "
                "aplikasi.")

    def warna_ikon_art(self):
        c = self.ikon_art
        c.config(bg=HEAD)
        c.delete("all")
        c.create_image(14, 13, image=self.ikon["art"])

    def warna_ikon_lirik(self):
        c = self.ikon_lirik
        c.config(bg=HEAD)
        c.delete("all")
        c.create_image(14, 13, image=self.ikon["lirik"])

    # ------------------------------------------------- skin random & notifikasi
    def toggle_skin_random(self):
        self.skin_random = not self.skin_random
        self.simpan_config()
        self.tampil_notif("Skin Random: " + ("ON" if self.skin_random else "OFF"))

    def skin_acak(self):
        pilihan = [(n, d) for n, d in self.semua_skin() if n != self.skin_nama]
        if pilihan:
            n, d = random.choice(pilihan)
            self.ganti_skin(d, n)

    def tampil_notif(self, teks):
        """Notifikasi mengambang di bagian atas jendela, hilang sendiri setelah beberapa detik."""
        self.hapus_notif()
        fnt = F(9, "bold")
        w = tkfont.Font(font=fnt).measure(teks) + 30
        self.notif = tk.Canvas(self.root, width=w, height=28, bg=HEAD, highlightthickness=0, bd=0)
        self.notif.create_polygon(kotak_bulat(1, 1, w - 2, 26, 11), smooth=True,
                                  fill=SEL_BG, outline=SEL_FG, width=1)
        self.notif.create_text(w / 2, 14, text=teks, fill=SEL_FG, font=fnt)
        self.notif.place(relx=0.5, y=3, anchor="n")
        self.notif_after = self.root.after(2500, self.hapus_notif)  # hilang setelah 2,5 detik
        try:
            tk.Misc.lift(self.notif)  # (Canvas.lift() biasa berarti hal lain, jadi dipanggil lewat Misc)
        except tk.TclError:
            pass

    def hapus_notif(self):
        if self.notif_after is not None:
            try:
                self.root.after_cancel(self.notif_after)
            except Exception:
                pass
            self.notif_after = None
        if self.notif is not None:
            try:
                self.notif.destroy()
            except Exception:
                pass
            self.notif = None

    # ------------------------------------------------------ ganti skin cepat
    def semua_skin(self):
        return (list(SKINS_MODERN.items()) + list(SKINS_KLASIK.items())
                + list(self.daftar_skin_saya().items()))

    def skin_berikutnya(self, arah=1):
        daftar = self.semua_skin()
        nama = [n for n, _ in daftar]
        i = nama.index(self.skin_nama) if self.skin_nama in nama else (0 if arah > 0 else 1)
        n, d = daftar[(i + arah) % len(daftar)]
        self.root.after(10, lambda: self.ganti_skin(d, n))

    def gambar_ikon_skin(self):
        c = self.ikon_skin
        c.config(bg=HEAD)
        c.delete("all")
        c.create_image(14, 13, image=self.ikon["skin"])

    # ------------------------------------------------- tombol ON/OFF lirik
    def gambar_btn_jalan(self):
        c = self.btn_jalan
        c.delete("all")
        c.create_oval(2, 2, 32, 32, fill="#f5c518", outline="#c99a00", width=1)
        c.create_text(17, 17, text="ON" if self.lirik_jalan else "OFF", fill="white",
                      font=F(8, "bold"))

    def toggle_jalan(self):
        self.lirik_jalan = not self.lirik_jalan
        self.gambar_btn_jalan()
        self.lirik_aktif = -2
        self.lirik_scroll_untuk = -2
        if not self.lirik_jalan:
            self.txt_lirik.tag_remove("aktif", "1.0", "end")
            self.txt_lirik.tag_remove("lalu", "1.0", "end")
        self.simpan_config()

    # ----------------------------------------- simpan gambar ke file lagu
    def simpan_art_ke_file(self):
        if not (0 <= self.idx < len(self.playlist)):
            messagebox.showinfo("Album Art", "Putar atau pilih lagu dulu.")
            return
        if self.art_pil is None:
            messagebox.showinfo("Album Art", "Belum ada gambar untuk disimpan.")
            return
        path = self.playlist[self.idx]
        if not path.lower().endswith((".mp3", ".flac", ".ogg")):
            messagebox.showinfo("Album Art", "Format file lagu ini tidak mendukung gambar sampul.")
            return
        if not messagebox.askyesno(
                "Simpan ke file lagu",
                "Gambar ini akan ditanamkan ke dalam file lagu aslinya "
                "(isi file MP3 diubah):\n\n%s\n\nLanjutkan?" % os.path.basename(path)):
            return
        buf = io.BytesIO()
        self.art_pil.convert("RGB").save(buf, "JPEG", quality=90)
        data = buf.getvalue()
        sedang = self.eng.file is not None
        pos, jeda = self.eng.position(), self.eng.paused
        if sedang:
            self.eng.close()  # Windows tidak mengizinkan menulis file yang sedang dibuka
        galat = None
        try:
            tanam_gambar(path, data)
        except Exception as ex:
            galat = ex
        if sedang:
            self.putar(self.idx, mulai_jeda=jeda)
            self.eng.seek(pos)
        if galat is not None:
            messagebox.showerror("Gagal menyimpan ke file", str(galat))
        else:
            messagebox.showinfo("Tersimpan", "Gambar sudah ditanamkan ke file lagu.")

    def folder_skin_tulis(self):
        """Folder skin di folder aplikasi; kalau tidak boleh ditulis, pakai AppData."""
        for d in (SKIN_DIR, SKIN_CADANGAN):
            try:
                os.makedirs(d, exist_ok=True)
                uji = os.path.join(d, ".uji")
                with open(uji, "w") as f:
                    f.write("x")
                os.remove(uji)
                return d
            except Exception:
                continue
        return SKIN_CADANGAN

    # ---------------------------------------------------------------- lain
    def tentang(self):
        messagebox.showinfo(
            "Tentang",
            "LCG Jukebox For PC\n"
            "Aplikasi ini hanya untuk hiburan Pribadi tidak dijual belikan.\n"
            "Versi saat ini : " + VERSI + "\n"
            "By.Anonim 12/2026\n"
            "Abang R")

    def muat_config(self):
        try:
            with open(CONFIG, "r", encoding="utf-8") as f:
                d = json.load(f)
            self.playlist = [p for p in d.get("playlist", []) if os.path.exists(p)]
            self.volume = int(d.get("volume", 50))
            self.skin_nama = str(d.get("skin_nama", "Klasik LCG"))
            self.lirik_jalan = bool(d.get("lirik_jalan", True))
            self.skin_random = bool(d.get("skin_random", False))
            if isinstance(d.get("skin"), dict):
                self.skin = d["skin"]
        except Exception:
            pass

    def simpan_config(self):
        try:
            with open(CONFIG, "w", encoding="utf-8") as f:
                json.dump({"playlist": self.playlist, "volume": self.volume,
                           "skin_nama": self.skin_nama, "skin": self.skin,
                           "lirik_jalan": self.lirik_jalan,
                           "skin_random": self.skin_random}, f)
        except Exception:
            pass

    def keluar(self):
        self.simpan_config()
        self.eng.close()
        self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
