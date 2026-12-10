"""لوحة تحكم Parametric Equalizer - شبيهة بلوحة Premiere / Audition.

- اسحب النقاط بالماوس: يمين/يسار = التردد، فوق/تحت = الكسب
- عجلة الماوس على النقطة = عرض النطاق (Q)
- دبل كليك على نقطة = ترجع 0 dB
- كليك يمين على نقطة = تشغيل/إطفاء النطاق
- تشغيل مباشر: تسمع التغيير وأنت تعدّل، مع زر A/B للمقارنة
"""
import json
import os
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import numpy as np
import sounddevice as sd
from scipy import signal

import eq

F_MIN, F_MAX = 20.0, 20000.0
COLORS = {"HP": "#9aa0a6", "L": "#f9ab00", "1": "#e8453c", "2": "#fa7b17", "3": "#34a853",
          "4": "#1a73e8", "5": "#a142f4", "H": "#00acc1", "LP": "#9aa0a6"}
GRID_F = [20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000]
SLOPES = [6, 12, 18, 24, 36, 48]


def fmt_hz(f):
    return f"{f / 1000:.1f}k" if f >= 1000 else f"{f:.0f}"


class EQWindow(tk.Toplevel):
    def __init__(self, master, preset_path, preview_file=None, on_saved=None, load_audio=None):
        super().__init__(master)
        self.title("Parametric Equalizer")
        self.configure(bg="#1e1f22")
        self.geometry("960x660")
        self.minsize(940, 620)
        self.preset_path = preset_path
        self.on_saved = on_saved
        self.load_audio = load_audio

        with open(preset_path, encoding="utf-8") as f:
            self.preset = json.load(f)
        step = next((s for s in self.preset.get("chain", []) if s.get("type") == "eq"), None)
        self.slots = eq.to_slots(step.get("bands", []) if step else [])
        self.master_db = tk.DoubleVar(value=step.get("master_db", 0.0) if step else 0.0)
        self.range_db = tk.IntVar(value=24)
        self.sel = "3"
        self.drag = None
        self.freqs = np.geomspace(F_MIN, F_MAX, 400)

        # تشغيل
        self.audio = None
        self.pos = 0
        self.stream = None
        self.bypass = tk.BooleanVar(value=False)
        self.sos = None
        self.zi = None
        self.gain_lin = 1.0
        self.spec = None
        self.preview_file = preview_file

        self._build()
        self._update_all()
        if preview_file:
            threading.Thread(target=self._load_preview, args=(preview_file,), daemon=True).start()
        self.protocol("WM_DELETE_WINDOW", self._close)
        self._spec_tick()

    # ------------------------------------------------------------ الواجهة
    def _build(self):
        top = tk.Frame(self, bg="#1e1f22")
        top.pack(fill="x", padx=10, pady=(10, 4))
        tk.Label(top, text=f"البريسيت: {os.path.basename(self.preset_path)}", fg="#e8eaed", bg="#1e1f22",
                 font=("Segoe UI", 10, "bold")).pack(side="right")
        tk.Label(top, text="المدى:", fg="#bdc1c6", bg="#1e1f22").pack(side="left")
        for r in (12, 24, 36):
            tk.Radiobutton(top, text=f"±{r} dB", value=r, variable=self.range_db, command=self._update_all,
                           fg="#bdc1c6", bg="#1e1f22", selectcolor="#3c4043", activebackground="#1e1f22").pack(side="left")

        self.cv = tk.Canvas(self, bg="#202124", highlightthickness=0, height=330)
        self.cv.pack(fill="both", expand=True, padx=10, pady=4)
        self.cv.bind("<Configure>", lambda e: self._update_all())
        self.cv.bind("<Button-1>", self._press)
        self.cv.bind("<B1-Motion>", self._move)
        self.cv.bind("<ButtonRelease-1>", lambda e: setattr(self, "drag", None))
        self.cv.bind("<Double-Button-1>", self._reset_gain)
        self.cv.bind("<Button-3>", self._toggle_band)
        self.cv.bind("<MouseWheel>", self._wheel)
        self.cv.bind("<Button-4>", lambda e: self._wheel(e, 120))
        self.cv.bind("<Button-5>", lambda e: self._wheel(e, -120))

        # أزرار النطاقات
        bar = tk.Frame(self, bg="#1e1f22")
        bar.pack(fill="x", padx=10, pady=4)
        self.band_btns = {}
        for name, _ in eq.SLOTS:
            b = tk.Button(bar, text=name, width=4, relief="flat", font=("Segoe UI", 10, "bold"),
                          command=lambda n=name: self._select(n))
            b.pack(side="left", padx=2)
            self.band_btns[name] = b

        # تحكم النطاق المختار
        ctl = tk.Frame(self, bg="#2a2b2e")
        ctl.pack(fill="x", padx=10, pady=4)
        self.on_var = tk.BooleanVar()
        tk.Checkbutton(ctl, text="مفعّل", variable=self.on_var, command=self._from_controls, fg="#e8eaed",
                       bg="#2a2b2e", selectcolor="#3c4043", activebackground="#2a2b2e").pack(side="right", padx=8)
        self.sel_lbl = tk.Label(ctl, text="", fg="#e8eaed", bg="#2a2b2e", font=("Segoe UI", 11, "bold"), width=12)
        self.sel_lbl.pack(side="right", padx=6)

        def spin(label, frm, to, inc, width=8):
            tk.Label(ctl, text=label, fg="#bdc1c6", bg="#2a2b2e").pack(side="left", padx=(10, 2), pady=8)
            v = tk.StringVar()
            sp = tk.Spinbox(ctl, from_=frm, to=to, increment=inc, textvariable=v, width=width,
                            command=self._from_controls)
            sp.pack(side="left")
            sp.bind("<Return>", lambda e: self._from_controls())
            sp.bind("<FocusOut>", lambda e: self._from_controls())
            return v, sp

        self.hz_var, _ = spin("Hz", 10, 21600, 1)
        self.db_var, self.db_sp = spin("dB", -36, 36, 0.1, 6)
        self.q_var, self.q_sp = spin("Q", 0.1, 30, 0.05, 6)
        tk.Label(ctl, text="Slope", fg="#bdc1c6", bg="#2a2b2e").pack(side="left", padx=(10, 2))
        self.slope_var = tk.StringVar()
        self.slope_box = ttk.Combobox(ctl, textvariable=self.slope_var, values=[f"{s} dB/oct" for s in SLOPES],
                                      width=9, state="readonly")
        self.slope_box.pack(side="left")
        self.slope_box.bind("<<ComboboxSelected>>", lambda e: self._from_controls())

        # الكسب العام + التشغيل
        bot = tk.Frame(self, bg="#1e1f22")
        bot.pack(fill="x", padx=10, pady=(4, 10))
        tk.Label(bot, text="Master Gain", fg="#bdc1c6", bg="#1e1f22").pack(side="right")
        self.master_lbl = tk.Label(bot, text="0.0 dB", fg="#e8eaed", bg="#1e1f22", width=7)
        self.master_lbl.pack(side="right")
        ttk.Scale(bot, from_=-12, to=12, variable=self.master_db, length=110,
                  command=lambda v: self._update_all()).pack(side="right", padx=6)

        tk.Button(bot, text="💾 حفظ", command=self.save, bg="#1a73e8", fg="white", relief="flat",
                  font=("Segoe UI", 10, "bold"), padx=10).pack(side="left", padx=2)
        tk.Button(bot, text="حفظ باسم...", command=self.save_as, relief="flat").pack(side="left", padx=2)
        tk.Button(bot, text="تصفير الكل", command=self._reset_all, relief="flat").pack(side="left", padx=2)
        tk.Frame(bot, width=16, bg="#1e1f22").pack(side="left")
        self.play_btn = tk.Button(bot, text="▶ تشغيل", command=self.toggle_play, bg="#34a853", fg="white",
                                  relief="flat", font=("Segoe UI", 10, "bold"), padx=10)
        self.play_btn.pack(side="left", padx=2)
        tk.Checkbutton(bot, text="A/B بدون EQ", variable=self.bypass, command=self._sos_changed, fg="#e8eaed",
                       bg="#1e1f22", selectcolor="#3c4043", activebackground="#1e1f22").pack(side="left", padx=4)
        tk.Button(bot, text="📂 ملف للمعاينة", command=self._pick_preview, relief="flat").pack(side="left", padx=2)

        self.info = tk.Label(self, text="", fg="#9aa0a6", bg="#1e1f22", anchor="w")
        self.info.pack(fill="x", padx=12, pady=(0, 6))
        self.info.config(text="اسحب النقاط • العجلة = Q • دبل كليك = 0 dB • كليك يمين = تشغيل/إطفاء النطاق")

    # ------------------------------------------------------------ تحويل الإحداثيات
    def _wh(self):
        return max(self.cv.winfo_width(), 100), max(self.cv.winfo_height(), 100)

    def f2x(self, f):
        w, _ = self._wh()
        return 40 + (np.log10(f / F_MIN) / np.log10(F_MAX / F_MIN)) * (w - 60)

    def x2f(self, x):
        w, _ = self._wh()
        t = (x - 40) / (w - 60)
        return float(np.clip(F_MIN * (F_MAX / F_MIN) ** t, 10, 21600))

    def d2y(self, d):
        _, h = self._wh()
        r = self.range_db.get()
        return 15 + (1 - (d + r) / (2 * r)) * (h - 40)

    def y2d(self, y):
        _, h = self._wh()
        r = self.range_db.get()
        return float(np.clip((1 - (y - 15) / (h - 40)) * 2 * r - r, -r, r))

    def _node_xy(self, name):
        b = self.slots[name]
        d = 0.0 if b["kind"] in ("highpass", "lowpass") else b.get("db", 0.0)
        return self.f2x(b["hz"]), self.d2y(d)

    # ------------------------------------------------------------ الرسم
    def _update_all(self):
        self._draw()
        self._sync_controls()
        self._sos_changed()
        self.master_lbl.config(text=f"{self.master_db.get():+.1f} dB")

    def _draw(self):
        c = self.cv
        c.delete("all")
        w, h = self._wh()
        r = self.range_db.get()
        step = 6 if r <= 24 else 12
        for d in range(-r, r + 1, step):
            y = self.d2y(d)
            c.create_line(40, y, w - 20, y, fill="#3c4043" if d else "#5f6368")
            c.create_text(20, y, text=f"{d:+d}" if d else "0", fill="#9aa0a6", font=("Segoe UI", 8))
        for f in GRID_F:
            x = self.f2x(f)
            c.create_line(x, 15, x, h - 25, fill="#3c4043")
            c.create_text(x, h - 12, text=fmt_hz(f), fill="#9aa0a6", font=("Segoe UI", 8))

        # الطيف (أثناء التشغيل)
        self._draw_spec()

        bands = eq.from_slots(self.slots)
        # منحنى كل نطاق (خفيف) + المنحنى الكلي
        for name, _ in eq.SLOTS:
            b = self.slots[name]
            if not b.get("on", True):
                continue
            resp = eq.band_response(dict(b), self.freqs)
            pts = []
            for f, d in zip(self.freqs[::4], resp[::4]):
                pts += [self.f2x(f), self.d2y(np.clip(d, -r, r))]
            c.create_line(*pts, fill=COLORS[name], width=1, stipple="gray50", smooth=True)
        total = eq.response(bands, self.freqs) + self.master_db.get()
        pts = []
        for f, d in zip(self.freqs, total):
            pts += [self.f2x(f), self.d2y(np.clip(d, -r, r))]
        c.create_line(*pts, fill="#ffffff", width=2.5, smooth=True)

        # النقاط
        for name, _ in eq.SLOTS:
            b = self.slots[name]
            x, y = self._node_xy(name)
            on = b.get("on", True)
            rr = 9 if name == self.sel else 7
            c.create_oval(x - rr, y - rr, x + rr, y + rr, fill=COLORS[name] if on else "#202124",
                          outline=COLORS[name], width=2)
            c.create_text(x, y - 16, text=name, fill=COLORS[name], font=("Segoe UI", 8, "bold"))

        for name, btn in self.band_btns.items():
            on = self.slots[name].get("on", True)
            btn.config(bg=COLORS[name] if on else "#3c4043", fg="white" if on else "#9aa0a6",
                       relief="sunken" if name == self.sel else "flat")

    def _draw_spec(self):
        self.cv.delete("spec")
        if self.spec is None or self.stream is None:
            return
        f, mag = self.spec
        _, h = self._wh()
        pts = [self.f2x(F_MIN), h - 25]
        for fi, m in zip(f, mag):
            if F_MIN <= fi <= F_MAX:
                # -90..0 dBFS على ارتفاع الرسم
                y = 15 + (1 - (np.clip(m, -90, 0) + 90) / 90) * (h - 40)
                pts += [self.f2x(fi), y]
        pts += [self.f2x(F_MAX), h - 25]
        if len(pts) > 8:
            item = self.cv.create_polygon(*pts, fill="#1b2b45", outline="#2b4d80", tags="spec")
            self.cv.tag_lower(item)

    def _spec_tick(self):
        if self.stream is not None:
            self._draw_spec()
        self.after(70, self._spec_tick)

    # ------------------------------------------------------------ الماوس
    def _hit(self, e):
        best, bd = None, 15
        for name, _ in eq.SLOTS:
            x, y = self._node_xy(name)
            d = np.hypot(e.x - x, e.y - y)
            if d < bd:
                best, bd = name, d
        return best

    def _press(self, e):
        n = self._hit(e)
        if n:
            self.sel = n
            self.drag = n
            self._update_all()

    def _move(self, e):
        if not self.drag:
            return
        b = self.slots[self.drag]
        b["hz"] = round(self.x2f(e.x), 1)
        if b["kind"] not in ("highpass", "lowpass"):
            b["db"] = round(self.y2d(e.y), 1)
        self._update_all()

    def _wheel(self, e, delta=None):
        n = self._hit(e) or self.sel
        b = self.slots[n]
        if b["kind"] in ("highpass", "lowpass"):
            i = SLOPES.index(b.get("slope", 12)) if b.get("slope", 12) in SLOPES else 1
            i = min(len(SLOPES) - 1, max(0, i + (1 if (delta or e.delta) > 0 else -1)))
            b["slope"] = SLOPES[i]
        else:
            k = 1.1 if (delta or e.delta) > 0 else 1 / 1.1
            b["q"] = round(float(np.clip(b.get("q", 1.0) * k, 0.1, 30)), 2)
        self.sel = n
        self._update_all()

    def _reset_gain(self, e):
        n = self._hit(e)
        if n and "db" in self.slots[n]:
            self.slots[n]["db"] = 0.0
            self._update_all()

    def _toggle_band(self, e):
        n = self._hit(e)
        if n:
            self.slots[n]["on"] = not self.slots[n].get("on", True)
            self.sel = n
            self._update_all()

    def _select(self, n):
        self.sel = n
        self._update_all()

    # ------------------------------------------------------------ التحكم الرقمي
    def _sync_controls(self):
        b = self.slots[self.sel]
        names = {"highpass": "High-Pass", "lowshelf": "Low Shelf", "peak": f"Band {self.sel}",
                 "highshelf": "High Shelf", "lowpass": "Low-Pass"}
        self.sel_lbl.config(text=names[b["kind"]], fg=COLORS[self.sel])
        self.on_var.set(b.get("on", True))
        self.hz_var.set(f"{b['hz']:.1f}")
        is_pass = b["kind"] in ("highpass", "lowpass")
        self.db_var.set("" if is_pass else f"{b.get('db', 0):.1f}")
        self.q_var.set("" if is_pass else f"{b.get('q', 1.0):.2f}")
        self.db_sp.config(state="disabled" if is_pass else "normal")
        self.q_sp.config(state="disabled" if is_pass else "normal")
        self.slope_box.config(state="readonly" if is_pass else "disabled")
        self.slope_var.set(f"{b.get('slope', 12)} dB/oct" if is_pass else "")

    def _from_controls(self):
        b = self.slots[self.sel]
        try:
            b["hz"] = float(np.clip(float(self.hz_var.get()), 10, 21600))
            if b["kind"] not in ("highpass", "lowpass"):
                b["db"] = float(np.clip(float(self.db_var.get()), -36, 36))
                b["q"] = float(np.clip(float(self.q_var.get()), 0.1, 30))
            else:
                b["slope"] = int(self.slope_var.get().split()[0])
        except ValueError:
            pass
        b["on"] = bool(self.on_var.get())
        self._update_all()

    def _reset_all(self):
        if messagebox.askyesno("تصفير", "ترجع كل النطاقات لـ 0 dB؟", parent=self):
            self.slots = eq.to_slots([])
            self.master_db.set(0.0)
            self._update_all()

    # ------------------------------------------------------------ التشغيل المباشر
    def _load_preview(self, path):
        try:
            x = self.load_audio(path)
            self.audio = x.astype(np.float32)
            self.pos = 0
            self.after(0, lambda: self.info.config(text=f"ملف المعاينة: {os.path.basename(path)}"))
        except Exception as e:
            err = str(e)
            self.after(0, lambda: self.info.config(text=f"ما قدرت أحمل ملف المعاينة: {err}"))

    def _pick_preview(self):
        from engine import AUDIO_EXT
        p = filedialog.askopenfilename(parent=self, filetypes=[("صوت أو فيديو", " ".join("*." + e for e in AUDIO_EXT))])
        if p:
            self.info.config(text="يحمّل الملف...")
            threading.Thread(target=self._load_preview, args=(p,), daemon=True).start()

    def _sos_changed(self):
        if self.bypass.get():
            self.sos = None
        else:
            self.sos = eq.make_sos(eq.from_slots(self.slots))
        self.gain_lin = 10 ** (float(self.master_db.get()) / 20)

    def _callback(self, out, frames, t, status):
        x = self.audio
        n = len(x)
        idx = (np.arange(frames) + self.pos) % n
        block = x[idx]
        self.pos = (self.pos + frames) % n
        sos = self.sos
        if sos is not None:
            if self.zi is None or self.zi.shape[0] != sos.shape[0]:
                self.zi = np.zeros((sos.shape[0], 2))
            block, self.zi = signal.sosfilt(sos, block, zi=self.zi)
            block = block * self.gain_lin
        block = np.clip(block, -1, 1).astype(np.float32)
        out[:, 0] = block
        # الطيف
        win = np.hanning(len(block))
        mag = 20 * np.log10(np.abs(np.fft.rfft(block * win)) / (len(block) / 4) + 1e-9)
        f = np.fft.rfftfreq(len(block), 1 / eq.SR)
        if self.spec is not None and len(self.spec[1]) == len(mag):
            mag = np.maximum(mag, self.spec[1] - 3)        # نزول ناعم
        self.spec = (f, mag)

    def toggle_play(self):
        if self.stream is not None:
            self._stop()
            return
        if self.audio is None:
            messagebox.showinfo("المعاينة", "ما في ملف للمعاينة. سجّل أول أو اختر ملف من زر \"ملف للمعاينة\".", parent=self)
            return
        self._sos_changed()
        self.stream = sd.OutputStream(samplerate=eq.SR, channels=1, blocksize=2048, callback=self._callback)
        self.stream.start()
        self.play_btn.config(text="■ إيقاف", bg="#d93025")

    def _stop(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None
        self.play_btn.config(text="▶ تشغيل", bg="#34a853")
        self.cv.delete("spec")

    # ------------------------------------------------------------ الحفظ
    def _write(self, path, preset):
        bands = eq.from_slots(self.slots)
        chain = preset.setdefault("chain", [])
        step = next((s for s in chain if s.get("type") == "eq"), None)
        if step is None:
            step = {"type": "eq"}
            # الـ EQ قبل الكومبريسر/الليميتر الأخير إذا موجود
            chain.append(step)
        step["bands"] = bands
        step["master_db"] = round(float(self.master_db.get()), 2)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(preset, f, ensure_ascii=False, indent=2)

    def save(self):
        self._write(self.preset_path, self.preset)
        self.info.config(text=f"انحفظ ✓  {os.path.basename(self.preset_path)}")
        if self.on_saved:
            self.on_saved(os.path.basename(self.preset_path))

    def save_as(self):
        name = simpledialog.askstring("حفظ باسم", "اسم البريسيت الجديد:", parent=self)
        if not name:
            return
        name = "".join(ch for ch in name if ch.isalnum() or ch in " -_").strip() or "eq-preset"
        path = os.path.join(os.path.dirname(self.preset_path), name + ".json")
        preset = json.loads(json.dumps(self.preset))
        preset["name"] = name
        self._write(path, preset)
        self.preset_path, self.preset = path, preset
        self.info.config(text=f"انحفظ ✓  {name}.json")
        if self.on_saved:
            self.on_saved(name + ".json")

    def _close(self):
        self._stop()
        self.destroy()
