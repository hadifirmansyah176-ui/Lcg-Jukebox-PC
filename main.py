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
import math
import sys
import os
import queue
import random
import subprocess
import threading
import time
import traceback
import tkinter as tk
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
LIRIK_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                         "Jukebox-PC", "lyrics")
MERAH_MENU = "#ff3b3b"
ART_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                       "Jukebox-PC", "art")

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
    return tk.Frame(parent, bg=PANEL, highlightbackground=BORDER,
                    highlightthickness=1, **kw)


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
        self.create_rectangle(self.PAD, cy - 3, w - self.PAD, cy + 3,
                              fill=TROUGH, outline="")
        x = self.PAD + (w - 2 * self.PAD) * self.value / 1000
        self.create_rectangle(x - 7, cy - 8, x + 7, cy + 8, fill=LIT, outline="")


class GreenScroll(tk.Canvas):
    """Scrollbar vertikal dengan gagang berwarna hijau."""

    def __init__(self, parent):
        super().__init__(parent, width=12, bg=TROUGH, highlightthickness=0)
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
        y1 = self.first * h
        y2 = max(self.last * h, y1 + 20)
        self.create_rectangle(1, y1, w - 1, y2, fill=LIT, outline="")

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


def pilih_hasil(hasil, dur):
    if not isinstance(hasil, list):
        return None
    bagus = [h for h in hasil if isinstance(h, dict) and not h.get("instrumental")
             and (h.get("plainLyrics") or h.get("syncedLyrics"))]
    if dur:
        bagus = [h for h in bagus if abs((h.get("duration") or 0) - dur) <= 45]
        bagus.sort(key=lambda h: abs((h.get("duration") or 0) - dur))
    if not bagus:
        return None
    h = next((x for x in bagus if x.get("syncedLyrics")), bagus[0])
    lrc = h.get("syncedLyrics") or ""
    plain = h.get("plainLyrics") or hapus_waktu(lrc)
    kepala = ("%s - %s" % (h.get("artistName", ""), h.get("trackName", ""))).strip(" -")
    return {"kepala": kepala, "plain": plain.strip(), "lrc": lrc.strip()}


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


def cari_lirik_online(judul, artis, nama_file, dur):
    """Cari lirik di lrclib.net (layanan lirik gratis). Mengembalikan teks atau None."""
    for a, t in kandidat_judul(judul, artis, nama_file):
        if a:
            urls = [{"track_name": t, "artist_name": a}, {"q": a + " " + t}]
        else:
            urls = [{"q": t}]
        for params in urls:
            hasil = http_json("https://lrclib.net/api/search?" + urllib.parse.urlencode(params))
            teks = pilih_hasil(hasil, dur)
            if teks:
                return teks
    return None


class PopMenu(tk.Toplevel):
    """Menu popup buatan sendiri: bisa terbuka ke atas (rata dengan batas kotak
    musik), mengikuti warna skin, dan sub-menu (tanda ▸) terbuka otomatis ke
    samping saat kursor mouse diarahkan ke sana."""

    def __init__(self, app, items, x, y, bawah=True, kanan=False, induk=None, kiri_x=None):
        super().__init__(induk if induk is not None else app.root)
        self.app = app
        self.items = items
        self.induk = induk
        self.x, self.y, self.bawah, self.kanan, self.kiri_x = x, y, bawah, kanan, kiri_x
        self.anak = None
        self.anak_sumber = None
        self.anak_warnai = None
        self.jadwal = None
        self.overrideredirect(True)
        self.configure(bg=BORDER)
        try:
            self.attributes("-topmost", True)
        except Exception:
            pass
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

        self.skin_nama = "Klasik LCG"
        self.skin = dict(SKIN_ASLI)
        self.popup = None
        self.mode_lirik = False
        self.lirik_key = None
        self.lirik_teks = ""
        self.lirik_ada = False
        self.mode_art = False
        self.lirik_jalan = True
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
        head = tk.Frame(r, bg=HEAD)
        head.pack(fill="x")
        tk.Label(head, text="LCG Jukebox", bg=HEAD, fg=HEAD_FG,
                 font=F(11, "bold")).pack(side="left", expand=True, pady=4)
        kanan_head = tk.Frame(head, bg=HEAD)
        kanan_head.place(relx=1.0, x=-4, rely=0.5, anchor="e")
        self.ikon_art = tk.Canvas(kanan_head, width=26, height=22, bg=PANEL,
                                  highlightthickness=0, cursor="hand2")
        self.ikon_art.pack(side="left", padx=(0, 4))
        self.ikon_art.bind("<Button-1>", lambda e: self.toggle_art())
        self.btn_timer = tk.Button(kanan_head, text="⏱", font=F(9), bg=PANEL, fg=TEXT,
                                   relief="flat", padx=2, pady=0,
                                   command=self.popup_timer)
        self.btn_timer.pack(side="left")
        self.ikon_lirik = tk.Canvas(head, width=26, height=22, bg=PANEL,
                                    highlightthickness=0, cursor="hand2")
        self.ikon_lirik.place(x=4, rely=0.5, anchor="w")
        self.ikon_lirik.bind("<Button-1>", lambda e: self.toggle_lirik())
        self.ikon_skin = tk.Canvas(head, width=26, height=22, bg=PANEL,
                                   highlightthickness=0, cursor="hand2")
        self.ikon_skin.place(x=34, rely=0.5, anchor="w")
        self.ikon_skin.bind("<Button-1>", lambda e: self.skin_berikutnya(1))
        self.ikon_skin.bind("<Button-3>", lambda e: self.skin_berikutnya(-1))
        self.gambar_ikon_skin()

        body = tk.Frame(r, bg=BG)
        body.pack(fill="both", expand=True, padx=5, pady=3)

        # baris atas: waktu + gelombang
        atas = tk.Frame(body, bg=BG)
        atas.pack(fill="x")
        p = panel(atas)
        p.pack(side="left", fill="y")
        self.lbl_time = tk.Label(p, text="-0:00", bg=PANEL, fg=TEXT,
                                 font=F(11, "bold"), width=6)
        self.lbl_time.pack(padx=4, pady=2)
        self.wave = tk.Canvas(atas, height=26, bg=WAVE_BG, highlightbackground=BORDER,
                              highlightthickness=1)
        self.wave.pack(side="left", fill="x", expand=True, padx=(5, 0))

        # baris tengah: gambar, tombol, volume
        tengah = tk.Frame(body, bg=BG)
        tengah.pack(fill="x", pady=3)
        self.thumb = tk.Canvas(tengah, width=62, height=62, bg=THUMB_BG,
                               highlightbackground=BORDER, highlightthickness=2)
        self.thumb.pack(side="left")
        self.cover_img = None

        mid = tk.Frame(tengah, bg=BG)
        mid.pack(side="left", expand=True)
        self.lbl_vol = tk.Label(mid, text="50", bg=BG, fg=TEXT, font=F(11, "bold"))
        self.lbl_vol.grid(row=0, column=0, sticky="ew")
        self.cv_acak, self.id_acak = self.tombol_dot(mid, "ACAK", self.toggle_acak, 1)
        self.cv_boost, self.id_boost = self.tombol_dot(mid, "BOOST", self.toggle_boost, 2)

        kanan = tk.Frame(tengah, bg=BG)
        kanan.pack(side="left")
        self.bars = tk.Canvas(kanan, width=44, height=64, bg=BG, highlightthickness=0)
        self.bars.pack(side="left")
        tombol_v = tk.Frame(kanan, bg=BG)
        tombol_v.pack(side="left", padx=(3, 0))
        for teks, d in (("🔊", 10), ("🔉", -10)):
            tk.Button(tombol_v, text=teks, font=F(9), bg=VOLBTN, fg=kontras(VOLBTN), relief="flat",
                      width=3, pady=0,
                      command=lambda d=d: self.ubah_volume(d)).pack(pady=2)

        # info lagu
        info = panel(body)
        info.pack(fill="x")
        self.lbl_bitrate = tk.Label(info, text="", bg=PANEL, fg=TEXT,
                                    font=F(7), anchor="e")
        self.lbl_bitrate.pack(fill="x", padx=5)
        self.lbl_artis = tk.Label(info, text="Artist: -", bg=PANEL, fg=TEXT,
                                  font=F(8), anchor="w")
        self.lbl_artis.pack(fill="x", padx=5)
        self.lbl_judul = tk.Label(info, text="Title: -", bg=PANEL, fg=TEXT,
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
        baris = tk.Frame(nxt, bg=PANEL)
        baris.pack(fill="x", padx=5, pady=(2, 0))
        tk.Label(baris, text="Next:", bg=PANEL, fg=TEXT,
                 font=F(8, "italic")).pack(side="left")
        self.lbl_track = tk.Label(baris, text="Track: 0/0", bg=PANEL, fg=TEXT,
                                  font=F(8))
        self.lbl_track.pack(side="right")
        self.lbl_next = tk.Label(nxt, text="-", bg=PANEL, fg=TEXT,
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
        sb = GreenScroll(kotak)
        sb.pack(side="right", fill="y")
        self.listbox = tk.Listbox(kotak, bg=PANEL, fg=TEXT, font=F(8), height=3,
                                  selectbackground=SEL_BG, selectforeground=SEL_FG,
                                  activestyle="none", borderwidth=0,
                                  highlightthickness=0, yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True)
        sb.command = self.listbox.yview
        self.listbox.bind("<Double-Button-1>", self.klik_ganda)
        self.menu_lagu = tk.Menu(self.root, tearoff=0)
        self.menu_lagu.add_command(label="Hapus lagu permanen (file asli ikut terhapus)",
                                   command=self.hapus_lagu)
        self.menu_lagu.add_command(label="Ganti nama judul lagu", command=self.ganti_nama)
        self.menu_lagu.add_command(label="Cari lokasi lagu", command=self.cari_lokasi)
        self.menu_idx = -1
        self.listbox.bind("<Button-3>", self.klik_kanan)

        # mode lirik (menggantikan daftar lagu saat diaktifkan)
        self.frame_lirik = tk.Frame(self.area, bg=BG)
        hdr = tk.Frame(self.frame_lirik, bg=BG)
        hdr.pack(fill="x", pady=(3, 1))
        tk.Label(hdr, text="Lirik", bg=BG, fg=TEXT, font=F(8, "bold")).pack(side="left")
        for teks, cmd, warna, fg in (
                ("Hapus", self.hapus_lirik, BTN, BTN_FG),
                ("Save As", self.simpan_lirik, VOLBTN, kontras(VOLBTN)),
                ("Download", self.unduh_lirik, VOLBTN, kontras(VOLBTN))):
            tk.Button(hdr, text=teks, font=F(7, "bold"), bg=warna, fg=fg,
                      activebackground=warna, activeforeground=fg, relief="flat",
                      padx=5, pady=0, command=cmd).pack(side="right", padx=1)
        kl = panel(self.frame_lirik)
        kl.pack(fill="both", expand=True)
        sbl = GreenScroll(kl)
        sbl.pack(side="right", fill="y")
        self.txt_lirik = tk.Text(kl, bg=PANEL, fg=TEXT, font=F(8), wrap="word",
                                 borderwidth=0, highlightthickness=0, padx=6, pady=4,
                                 height=3, yscrollcommand=sbl.set, state="disabled")
        self.txt_lirik.pack(side="left", fill="both", expand=True)
        sbl.command = self.txt_lirik.yview
        self.txt_lirik.tag_config("aktif", background=SEL_BG, foreground=SEL_FG,
                                  font=F(8, "bold"))
        self.txt_lirik.bind("<MouseWheel>", self.lirik_manual_set, add="+")
        self.btn_jalan = tk.Canvas(kl, width=34, height=34, bg=PANEL,
                                   highlightthickness=0, cursor="hand2")
        self.btn_jalan.place(relx=1.0, x=-16, y=2, anchor="ne")
        self.btn_jalan.bind("<Button-1>", lambda e: self.toggle_jalan())
        self.gambar_btn_jalan()
        sbl.bind("<Button-1>", self.lirik_manual_set, add="+")
        sbl.bind("<B1-Motion>", self.lirik_manual_set, add="+")
        # mode album art (menggantikan daftar lagu saat diaktifkan)
        self.frame_art = tk.Frame(self.area, bg=BG)
        hdr2 = tk.Frame(self.frame_art, bg=BG)
        hdr2.pack(fill="x", pady=(3, 1))
        for teks, cmd, warna, fg in (
                ("Hapus", self.hapus_art, BTN, BTN_FG),
                ("Save As", self.simpan_art, VOLBTN, kontras(VOLBTN)),
                ("Save", self.simpan_art_ke_file, VOLBTN, kontras(VOLBTN)),
                ("Download", self.unduh_art, VOLBTN, kontras(VOLBTN)),
                ("Insert Pictures", self.sisip_art, VOLBTN, kontras(VOLBTN))):
            tk.Button(hdr2, text=teks, font=F(7, "bold"), bg=warna, fg=fg,
                      activebackground=warna, activeforeground=fg, relief="flat",
                      padx=3, pady=0, command=cmd).pack(side="right", padx=1)
        kp = panel(self.frame_art)
        kp.pack(fill="both", expand=True)
        self.cv_art = tk.Canvas(kp, bg=PANEL, highlightthickness=0, height=60)
        self.cv_art.pack(fill="both", expand=True)
        self.cv_art.bind("<Configure>", lambda e: self.gambar_art())
        self.terapkan_mode_lirik()

    def tombol_dot(self, parent, teks, cmd, baris):
        b = tk.Button(parent, text=teks, bg=BTN, fg=BTN_FG, font=F(8, "bold"),
                      relief="raised", bd=2, width=6, pady=0, command=cmd)
        b.grid(row=baris, column=0, pady=2)
        c = tk.Canvas(parent, width=14, height=14, bg=BG, highlightthickness=0)
        c.grid(row=baris, column=1, padx=3)
        dot = c.create_oval(2, 2, 12, 12, fill=DOT_OFF, outline=BORDER, width=1)
        return c, dot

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
                "Cari semua file MP3 di seluruh drive komputer ini?\n"
                "Proses bisa memakan waktu beberapa menit."):
            return
        self.scan_hasil = []
        self.scan_batal = False
        self.scan_selesai = False
        self.scan_dir = ""
        dlg = tk.Toplevel(self.root)
        dlg.title("Mencari lagu…")
        dlg.configure(bg=BG)
        dlg.transient(self.root)
        dlg.resizable(False, False)
        dlg.protocol("WM_DELETE_WINDOW", lambda: setattr(self, "scan_batal", True))
        lbl = tk.Label(dlg, text="Ditemukan: 0 lagu", bg=BG, fg=TEXT, font=F(10, "bold"))
        lbl.pack(padx=14, pady=(12, 2))
        lbl2 = tk.Label(dlg, text="", bg=BG, fg=TEXT, font=F(8), width=44, anchor="w")
        lbl2.pack(padx=14)
        tk.Button(dlg, text="Batal", bg=BTN, fg=BTN_FG, font=F(9, "bold"),
                  command=lambda: setattr(self, "scan_batal", True)
                  ).pack(pady=10)
        x = self.root.winfo_rootx() + 10
        y = self.root.winfo_rooty() + 120
        dlg.geometry("+%d+%d" % (x, y))
        threading.Thread(target=self._scan_mp3, daemon=True).start()
        self.cek_scan(dlg, lbl, lbl2)

    def _scan_mp3(self):
        lewati = {"windows", "program files", "program files (x86)", "programdata",
                  "appdata", "$recycle.bin", "system volume information"}
        drives = ["%s:\\" % h for h in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                  if os.path.exists("%s:\\" % h)]
        try:
            for d in drives:
                for folder, dirs, files in os.walk(d):
                    if self.scan_batal:
                        return
                    dirs[:] = [x for x in dirs if x.lower() not in lewati]
                    self.scan_dir = folder
                    for n in files:
                        if n.lower().endswith(".mp3"):
                            self.scan_hasil.append(os.path.join(folder, n))
        finally:
            self.scan_selesai = True

    def cek_scan(self, dlg, lbl, lbl2):
        lbl.config(text="Ditemukan: %d lagu" % len(self.scan_hasil))
        lbl2.config(text=potong(self.scan_dir, 48))
        if self.scan_selesai or self.scan_batal:
            self.scan_batal = True  # hentikan thread jika masih jalan
            dlg.destroy()
            jumlah = len(self.scan_hasil)
            self.tambah(list(self.scan_hasil))
            messagebox.showinfo("Selesai", "%d file MP3 ditemukan dan ditambahkan ke daftar." % jumlah)
            return
        self.root.after(200, self.cek_scan, dlg, lbl, lbl2)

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
        try:
            self.menu_lagu.tk_popup(e.x_root, e.y_root)
        finally:
            self.menu_lagu.grab_release()
            self.pulihkan_pilihan()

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
        self.listbox.see(i)
        self.tampil_info()
        self.btn_play.config(text="▶" if mulai_jeda else "▮▮")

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
            lebar = 16 + k * 2
            y2 = 63 - k * 6
            y1 = y2 - 4
            warna = LIT if k < nyala else UNLIT
            self.bars.create_rectangle(44 - lebar, y1, 44, y2, fill=warna, outline="")

    # --------------------------------------------------------------- timer
    def set_timer(self, menit):
        self.timer_end = time.time() + menit * 60 if menit > 0 else None
        if menit <= 0:
            self.btn_timer.config(text="⏱")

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
                im = Image.open(resource("icon.png")).convert("RGB").resize((56, 56), Image.LANCZOS)
                self._logo_kecil = ImageTk.PhotoImage(im)
            except Exception:
                self._logo_kecil = False
        return self._logo_kecil

    def gambar_cover(self):
        c = self.thumb
        c.delete("all")
        self.cover_img = None
        data = None
        if 0 <= self.idx < len(self.playlist):
            data = self.data_gambar(self.playlist[self.idx])
        if data:
            try:
                im = Image.open(io.BytesIO(data)).convert("RGB")
                im.thumbnail((58, 58), Image.LANCZOS)
                self.cover_img = ImageTk.PhotoImage(im)
                c.create_image(31, 31, image=self.cover_img)
                return
            except Exception:
                pass
        logo = self.logo_kecil()
        if logo:
            c.create_image(31, 31, image=logo)
        else:
            c.create_text(31, 31, text="♪", fill="white", font=F(26))

    def gambar_gelombang(self):
        c = self.wave
        c.delete("all")
        w = max(c.winfo_width(), 50)
        h = max(c.winfo_height(), 20)
        mid = h / 2
        aktif = self.eng.file is not None and not self.eng.paused
        amp = min(1.0, self.eng.level * 6) * (h / 2 - 4) if aktif else 0
        self.phase += 0.35
        pts = []
        for x in range(0, w, 4):
            y = mid + math.sin(x / 14.0 + self.phase) * (2 + amp) if aktif \
                else mid + math.sin(x / 14.0) * 2
            pts += [x, y]
        if len(pts) >= 4:
            c.create_line(*pts, fill=WAVE_FG, width=2, smooth=True)

    def tick(self):
        try:
            self.tick_isi()
        except Exception:
            catat()
        finally:
            self.root.after(60, self.tick)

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
            self.lbl_time.config(text="-" + fmt(dur - pos))
            if not self.dragging and dur > 0:
                self.seek.set(int(pos / dur * 1000))
        else:
            self.lbl_time.config(text="-0:00")
        # timer berhenti
        if self.timer_end is not None:
            sisa = self.timer_end - time.time()
            if sisa <= 0:
                self.timer_end = None
                if not e.paused:
                    e.paused = True
                    self.btn_play.config(text="▶")
                self.btn_timer.config(text="⏱")
            else:
                self.btn_timer.config(text="⏱ " + fmt(sisa))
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

        items = [("Modern", paket(SKINS_MODERN)), ("Klasik", paket(SKINS_KLASIK))]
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
                swatch[k].config(bg=c[1], activebackground=c[1])

        baris = (("Latar", "bg"), ("Bilah atas/bawah", "head"), ("Panel", "panel"),
                 ("Teks", "text"), ("Tombol", "btn"), ("Indikator/bar", "lit"))
        for i, (lbl, k) in enumerate(baris):
            tk.Label(dlg, text=lbl, bg=BG, fg=TEXT, font=F(9), anchor="w",
                     width=16).grid(row=i, column=0, padx=10, pady=3)
            b = tk.Button(dlg, width=8, bg=kerja[k], activebackground=kerja[k],
                          command=lambda k=k: pilih(k))
            b.grid(row=i, column=1, padx=10)
            swatch[k] = b

        def terapkan():
            d = self.turunan(kerja)
            dlg.destroy()
            self.ganti_skin(d, "Kustom")

        tombol = tk.Frame(dlg, bg=BG)
        tombol.grid(row=len(baris), column=0, columnspan=2, pady=10)
        tk.Button(tombol, text="Terapkan", bg=BTN, fg=BTN_FG, font=F(9, "bold"),
                  command=terapkan).pack(side="left", padx=4)
        tk.Button(tombol, text="Tutup", font=F(9), command=dlg.destroy).pack(side="left", padx=4)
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
        return os.path.join(LIRIK_DIR, key + ".json")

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
        self.warna_ikon_lirik()
        self.warna_ikon_art()

    def tulis_lirik(self, teks):
        t = self.txt_lirik
        t.config(state="normal")
        t.delete("1.0", "end")
        t.insert("1.0", teks)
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
                try:
                    os.makedirs(LIRIK_DIR, exist_ok=True)
                    with open(self.berkas_lirik(key), "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False)
                except Exception:
                    pass
                self.set_data(data)
            elif gagal:
                self.set_lirik("Tidak bisa terhubung ke internet.\n\n"
                               "Klik Download untuk mencoba lagi.")
            else:
                self.set_lirik("Lirik tidak ditemukan.\n\n"
                               "Klik Download untuk mencoba lagi.")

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
                if i >= 0:
                    ln = self.lirik_nomor[i]
                    t.tag_add("aktif", "%d.0" % ln, "%d.end" % ln)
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

    def unduh_lirik(self):
        self.muat_lirik(paksa=True)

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
                os.remove(self.berkas_lirik(self.lirik_key))
            except Exception:
                pass
        self.set_lirik("Lirik dihapus.\n\nKlik Download untuk mengunduh lagi.")

    # ------------------------------------------------------------- album art
    def kunci_art(self):
        if 0 <= self.idx < len(self.playlist):
            return self.kunci_lagu(self.playlist[self.idx])
        return None

    def berkas_art(self, key):
        return os.path.join(ART_DIR, key + ".jpg")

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
            os.makedirs(ART_DIR, exist_ok=True)
            im.save(self.berkas_art(key), "JPEG", quality=90)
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
                teks = "Belum ada gambar sampul.\n\nKlik Download atau Insert Pictures."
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
        path = self.playlist[self.idx]
        self.art_token += 1
        self.art_status = "Mencari gambar sampul…"
        self.gambar_art()
        judul, artis, _ = baca_info(path)
        nama = os.path.splitext(os.path.basename(path))[0]
        threading.Thread(target=self._cari_art, args=(self.art_token, key, judul, artis, nama),
                         daemon=True).start()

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
                self.art_status = ("Tidak bisa terhubung ke internet.\n\n"
                                   "Klik Download untuk mencoba lagi." if gagal else
                                   "Gambar sampul tidak ditemukan.\n\n"
                                   "Coba Insert Pictures untuk memilih gambar sendiri.")
                self.gambar_art()

    def sisip_art(self):
        key = self.kunci_art()
        if key is None:
            messagebox.showinfo("Album Art", "Putar atau pilih lagu dulu.")
            return
        f = filedialog.askopenfilename(
            title="Insert Pictures",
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
                os.remove(berkas)
            except Exception as ex:
                messagebox.showerror("Gagal menghapus", str(ex))
                return
            self.art_status = ""
            self.segarkan_gambar()
        elif ambil_cover(self.playlist[self.idx]):
            messagebox.showinfo(
                "Album Art",
                "Gambar ini tertanam di dalam file lagu, jadi tidak dihapus dari file.\n\n"
                "Tombol Hapus hanya menghapus gambar yang diunduh atau disisipkan lewat "
                "aplikasi.")

    def warna_ikon_art(self):
        c = self.ikon_art
        aktif = self.mode_art
        bg = SEL_BG if aktif else PANEL
        fg = SEL_FG if aktif else TEXT
        c.config(bg=bg)
        c.delete("all")
        c.create_rectangle(4, 4, 22, 19, outline=fg, width=2)          # bingkai foto
        c.create_oval(15, 7, 19, 11, outline=fg, width=1)                # matahari
        c.create_polygon(6, 17, 11, 10, 15, 15, 17, 13, 20, 17, fill=fg, outline=fg)  # gunung

    def warna_ikon_lirik(self):
        c = self.ikon_lirik
        aktif = self.mode_lirik
        bg = SEL_BG if aktif else PANEL
        fg = SEL_FG if aktif else TEXT
        c.config(bg=bg)
        c.delete("all")
        c.create_rectangle(6, 4, 20, 18, outline=fg, width=2)
        c.create_line(9, 8, 17, 8, fill=fg, width=2)
        c.create_line(9, 11, 17, 11, fill=fg, width=2)
        c.create_line(9, 14, 14, 14, fill=fg, width=2)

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
        c.delete("all")
        c.create_oval(4, 4, 22, 19, outline=TEXT, width=2)
        c.create_oval(8, 8, 12, 12, fill=BTN, outline="")
        c.create_oval(13, 7, 17, 11, fill=LIT, outline="")
        c.create_oval(15, 12, 19, 16, fill=WAVE_FG, outline="")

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
            if isinstance(d.get("skin"), dict):
                self.skin = d["skin"]
        except Exception:
            pass

    def simpan_config(self):
        try:
            with open(CONFIG, "w", encoding="utf-8") as f:
                json.dump({"playlist": self.playlist, "volume": self.volume,
                           "skin_nama": self.skin_nama, "skin": self.skin,
                           "lirik_jalan": self.lirik_jalan}, f)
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
