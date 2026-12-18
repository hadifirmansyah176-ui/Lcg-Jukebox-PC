"""LCG Jukebox - versi PC (Windows)
Pemutar musik bertema LCG Jukebox. Format: mp3, wav, flac, ogg.
Jalankan:  python main.py
"""
import base64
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
from tkinter import filedialog, messagebox, simpledialog

import numpy as np
import sounddevice as sd
import soundfile as sf
from mutagen import File as MutagenFile
from mutagen.flac import FLAC, Picture
from mutagen.id3 import ID3
from mutagen.oggvorbis import OggVorbis
from PIL import Image, ImageTk

VERSI = "V1.0"
EXT = (".mp3", ".wav", ".flac", ".ogg")
CONFIG = os.path.join(os.path.expanduser("~"), ".lcgjukebox_pc.json")

NAVY = "#1a2a6c"
BG = "#b4bfee"
PANEL = "#e6ebfb"
RED = "#d62f2f"
TEAL = "#7fe5d4"
GREEN = "#30c040"
GREY = "#4a5380"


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
    return tk.Frame(parent, bg=PANEL, highlightbackground=NAVY,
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
                              fill="#8d97c7", outline="")
        x = self.PAD + (w - 2 * self.PAD) * self.value / 1000
        self.create_rectangle(x - 7, cy - 8, x + 7, cy + 8, fill=GREEN, outline="")


class GreenScroll(tk.Canvas):
    """Scrollbar vertikal dengan gagang berwarna hijau."""

    def __init__(self, parent):
        super().__init__(parent, width=12, bg="#c3cbee", highlightthickness=0)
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
        self.create_rectangle(1, y1, w - 1, y2, fill=GREEN, outline="")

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

        self.muat_config()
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
        head = tk.Frame(r, bg=NAVY)
        head.pack(fill="x")
        tk.Label(head, text="LCG Jukebox", bg=NAVY, fg="white",
                 font=F(11, "bold")).pack(side="left", expand=True, pady=4)
        self.btn_timer = tk.Button(head, text="⏱", font=F(9), bg="#dfe8ff",
                                   relief="flat", padx=2, pady=0,
                                   command=self.popup_timer)
        self.btn_timer.place(relx=1.0, x=-4, rely=0.5, anchor="e")

        body = tk.Frame(r, bg=BG)
        body.pack(fill="both", expand=True, padx=5, pady=3)

        # baris atas: waktu + gelombang
        atas = tk.Frame(body, bg=BG)
        atas.pack(fill="x")
        p = panel(atas)
        p.pack(side="left", fill="y")
        self.lbl_time = tk.Label(p, text="-0:00", bg=PANEL, fg=NAVY,
                                 font=F(11, "bold"), width=6)
        self.lbl_time.pack(padx=4, pady=2)
        self.wave = tk.Canvas(atas, height=26, bg=NAVY, highlightbackground=NAVY,
                              highlightthickness=1)
        self.wave.pack(side="left", fill="x", expand=True, padx=(5, 0))

        # baris tengah: gambar, tombol, volume
        tengah = tk.Frame(body, bg=BG)
        tengah.pack(fill="x", pady=3)
        self.thumb = tk.Canvas(tengah, width=62, height=62, bg="#6b7fc9",
                               highlightbackground=NAVY, highlightthickness=2)
        self.thumb.pack(side="left")
        self.cover_img = None

        mid = tk.Frame(tengah, bg=BG)
        mid.pack(side="left", expand=True)
        self.lbl_vol = tk.Label(mid, text="50", bg=BG, fg=NAVY, font=F(11, "bold"))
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
            tk.Button(tombol_v, text=teks, font=F(9), bg=TEAL, relief="flat",
                      width=3, pady=0,
                      command=lambda d=d: self.ubah_volume(d)).pack(pady=2)

        # info lagu
        info = panel(body)
        info.pack(fill="x")
        self.lbl_bitrate = tk.Label(info, text="", bg=PANEL, fg=NAVY,
                                    font=F(7), anchor="e")
        self.lbl_bitrate.pack(fill="x", padx=5)
        self.lbl_artis = tk.Label(info, text="Artist: -", bg=PANEL, fg=NAVY,
                                  font=F(8), anchor="w")
        self.lbl_artis.pack(fill="x", padx=5)
        self.lbl_judul = tk.Label(info, text="Title: -", bg=PANEL, fg=NAVY,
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
        tk.Label(baris, text="Next:", bg=PANEL, fg=NAVY,
                 font=F(8, "italic")).pack(side="left")
        self.lbl_track = tk.Label(baris, text="Track: 0/0", bg=PANEL, fg=NAVY,
                                  font=F(8))
        self.lbl_track.pack(side="right")
        self.lbl_next = tk.Label(nxt, text="-", bg=PANEL, fg=NAVY,
                                 font=F(8, "bold"), anchor="w")
        self.lbl_next.pack(fill="x", padx=5, pady=(0, 3))

        # bilah bawah (dipasang dulu agar selalu terlihat)
        bawah = tk.Frame(r, bg=NAVY)
        bawah.pack(fill="x", side="bottom")
        body.pack_forget()  # pasang ulang setelah bilah bawah agar tidak terpotong
        body.pack(fill="both", expand=True, padx=5, pady=3)
        mb = tk.Menubutton(bawah, text="Menu", bg=NAVY, fg="white", relief="flat",
                           activebackground=NAVY, activeforeground="white",
                           font=F(11, "bold"))
        menu = tk.Menu(mb, tearoff=0)
        menu.add_command(label="Tambah lagu…", command=self.tambah_lagu)
        menu.add_command(label="Tambah folder…", command=self.tambah_folder)
        menu.add_command(label="Cari semua lagu di perangkat", command=self.cari_semua)
        menu.add_command(label="Hapus daftar", command=self.hapus_daftar)
        menu.add_separator()
        self.menu_timer = self.buat_menu_timer(menu)
        menu.add_cascade(label="Timer", menu=self.menu_timer)
        menu.add_separator()
        menu.add_command(label="Tentang", command=self.tentang)
        mb["menu"] = menu
        mb.pack(side="left", padx=4, pady=3)
        tk.Button(bawah, text="Exit", bg=NAVY, fg="white", relief="flat",
                  activebackground=NAVY, activeforeground="white",
                  font=F(11, "bold"), command=self.keluar).pack(side="right", padx=4)
        tengah_b = tk.Frame(bawah, bg=NAVY)
        tengah_b.pack(expand=True)
        for teks, cmd in (("|◀", self.prev), ("▶", self.toggle), ("▶|", self.next)):
            b = tk.Button(tengah_b, text=teks, bg=NAVY, fg="white", relief="flat",
                          activebackground=NAVY, activeforeground="white",
                          font=F(11, "bold"), command=cmd)
            b.pack(side="left", padx=3)
            if cmd == self.toggle:
                self.btn_play = b

        # daftar lagu (mengisi sisa ruang)
        self.lbl_daftar = tk.Label(body, text="Daftar Lagu (0)", bg=BG, fg=NAVY,
                                   font=F(8, "bold"), anchor="w")
        self.lbl_daftar.pack(fill="x", pady=(3, 1))
        kotak = panel(body)
        kotak.pack(fill="both", expand=True)
        sb = GreenScroll(kotak)
        sb.pack(side="right", fill="y")
        self.listbox = tk.Listbox(kotak, bg=PANEL, fg=NAVY, font=F(8), height=3,
                                  selectbackground=NAVY, selectforeground="white",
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

    def tombol_dot(self, parent, teks, cmd, baris):
        b = tk.Button(parent, text=teks, bg=RED, fg="white", font=F(8, "bold"),
                      relief="raised", bd=2, width=6, pady=0, command=cmd)
        b.grid(row=baris, column=0, pady=2)
        c = tk.Canvas(parent, width=14, height=14, bg=BG, highlightthickness=0)
        c.grid(row=baris, column=1, padx=3)
        dot = c.create_oval(2, 2, 12, 12, fill=RED, outline=NAVY, width=1)
        return c, dot

    def buat_menu_timer(self, parent):
        m = tk.Menu(parent, tearoff=0)
        for label, mnt in (("10 menit", 10), ("15 menit", 15), ("30 menit", 30), ("1 jam", 60)):
            m.add_command(label=label, command=lambda mnt=mnt: self.set_timer(mnt))
        m.add_command(label="Atur sendiri…", command=self.timer_sendiri)
        m.add_separator()
        m.add_command(label="Batalkan timer", command=lambda: self.set_timer(0))
        return m

    def popup_timer(self):
        x = self.btn_timer.winfo_rootx()
        y = self.btn_timer.winfo_rooty() + self.btn_timer.winfo_height()
        self.menu_timer.tk_popup(x, y)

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
        lbl = tk.Label(dlg, text="Ditemukan: 0 lagu", bg=BG, fg=NAVY, font=F(10, "bold"))
        lbl.pack(padx=14, pady=(12, 2))
        lbl2 = tk.Label(dlg, text="", bg=BG, fg=NAVY, font=F(8), width=44, anchor="w")
        lbl2.pack(padx=14)
        tk.Button(dlg, text="Batal", bg=RED, fg="white", font=F(9, "bold"),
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

    def refresh_list(self):
        self.listbox.delete(0, "end")
        for i, p in enumerate(self.playlist, 1):
            nama = os.path.splitext(os.path.basename(p))[0]
            self.listbox.insert("end", "%d. %s" % (i, nama))
        self.lbl_daftar.config(text="Daftar Lagu (%d)" % len(self.playlist))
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
        self.cv_acak.itemconfig(self.id_acak, fill=GREEN if self.shuffle else RED)
        self.cv_boost.itemconfig(self.id_boost, fill=GREEN if self.boost else RED)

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
            warna = GREEN if k < nyala else GREY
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
            self.lbl_judul.config(text="Title: " + potong(judul, 38))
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

    def gambar_cover(self):
        c = self.thumb
        c.delete("all")
        self.cover_img = None
        data = None
        if 0 <= self.idx < len(self.playlist):
            data = ambil_cover(self.playlist[self.idx])
        if data:
            try:
                im = Image.open(io.BytesIO(data)).convert("RGB")
                im.thumbnail((58, 58), Image.LANCZOS)
                self.cover_img = ImageTk.PhotoImage(im)
                c.create_image(31, 31, image=self.cover_img)
                return
            except Exception:
                pass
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
            c.create_line(*pts, fill="white", width=2, smooth=True)

    def tick(self):
        try:
            self.tick_isi()
        except Exception:
            catat()
        finally:
            self.root.after(60, self.tick)

    def tick_isi(self):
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
        except Exception:
            pass

    def simpan_config(self):
        try:
            with open(CONFIG, "w", encoding="utf-8") as f:
                json.dump({"playlist": self.playlist, "volume": self.volume}, f)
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
