"""أبو حاتم - مسجّل الصوت: تسجيل من المايك ثم تنظيف الصوت تلقائياً."""
import json
import os
import sys

# pythonw.exe (بدون نافذة) ما عنده stdout/stderr، ومكتبات الذكاء الاصطناعي تطبع نصوص
# فنحولها لملف log بدل ما يطلع خطأ 'NoneType' object has no attribute 'write'
_log = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "log.txt"), "a",
            encoding="utf-8", buffering=1)
for _n in ("stdout", "stderr", "__stdout__", "__stderr__"):
    if getattr(sys, _n, None) is None:
        setattr(sys, _n, _log)
import queue
import shutil
import subprocess
import threading
import time
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox, ttk

import numpy as np
import sounddevice as sd
import soundfile as sf

import engine
from premiere_preset import load_prfpset

HERE = os.path.dirname(os.path.abspath(__file__))
try:
    with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as _vf:
        VERSION = _vf.read().strip()
except OSError:
    VERSION = "dev"
PRESETS = os.path.join(HERE, "presets")
SETTINGS = os.path.join(HERE, "settings.json")
SR = engine.SR

DEFAULTS = {"out_dir": os.path.join(os.path.expanduser("~"), "Documents", "Abo Hatem Voice"), "preset": "audio-bo-hatem.json",
            "dereverb": 0.3, "engine": "mossformer", "strength": 0.9, "lufs": "مثل الأصلي", "device": None,
            "enhance": True, "out_format": "wav"}


def load_settings():
    s = dict(DEFAULTS)
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            old = json.load(f)
        if isinstance(old.get("lufs"), (int, float)) and "level_v2" not in old:
            old["lufs"] = "مثل الأصلي"      # الافتراضي الجديد: بدون رفع للصوت
        old["level_v2"] = True
        if "engine" not in old:            # إعدادات النسخة القديمة: نرجع الصدى للقيمة الجديدة
            old.pop("dereverb", None)
            old.pop("denoise", None)
        s.update(old)
    except Exception:
        pass
    return s


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"Abo Hatem Voice v{VERSION} - مسجّل الصوت")
        try:
            self.iconbitmap(os.path.join(HERE, "assets", "icon.ico"))
        except Exception:
            pass
        self.geometry("620x720")
        self.minsize(520, 520)
        try:                                   # ثيم Windows 11 (Sun Valley) الداكن
            import sv_ttk
            sv_ttk.set_theme("dark")
        except Exception:
            pass
        self.s = load_settings()
        os.makedirs(self.s["out_dir"], exist_ok=True)

        self.recording = False
        self.q = queue.Queue()
        self.level = 0.0
        self.t0 = 0
        self.last_raw = None
        self.last_clean = None

        self._build()
        self._refresh_presets()
        self._tick()

    # ------------------------------------------------------------ الواجهة
    def _build(self):
        pad = {"padx": 12, "pady": 4}
        f = ttk.Frame(self)
        f.pack(fill="both", expand=True, padx=10, pady=10)

        ttk.Label(f, text="المايك:").pack(anchor="e", **pad)
        self.dev_var = tk.StringVar()
        self.inputs = [(i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
        names = [f"{i}: {n}" for i, n in self.inputs]
        self.dev_box = ttk.Combobox(f, textvariable=self.dev_var, values=names, state="readonly")
        self.dev_box.pack(fill="x", **pad)
        default_in = self.s.get("device")
        if default_in is None:
            default_in = sd.default.device[0]
        for n in names:
            if n.startswith(f"{default_in}:"):
                self.dev_var.set(n)
        if not self.dev_var.get() and names:
            self.dev_var.set(names[0])

        self.meter = ttk.Progressbar(f, maximum=100)
        self.meter.pack(fill="x", **pad)

        self.time_lbl = ttk.Label(f, text="00:00", font=("Segoe UI", 28, "bold"))
        self.time_lbl.pack(pady=6)

        self.rec_btn = tk.Button(f, text="● تسجيل", font=("Segoe UI", 16, "bold"), bg="#d93025", fg="white",
                                 activebackground="#a52714", relief="flat", height=1, command=self.toggle)
        self.rec_btn.pack(fill="x", padx=12, pady=6)

        # تحسين الصوت اختياري
        self.enhance = tk.BooleanVar(value=self.s.get("enhance", True))
        ttk.Checkbutton(f, text="حسّن الصوت تلقائياً بعد التسجيل", variable=self.enhance,
                        command=self._toggle_enhance).pack(anchor="e", padx=12, pady=(2, 0))

        # الإعدادات
        box = ttk.LabelFrame(f, text="المعالجة")
        self.box = box
        box.pack(fill="x", padx=12, pady=8)

        row = ttk.Frame(box)
        row.pack(fill="x", padx=8, pady=4)
        ttk.Button(row, text="استيراد بريسيت Premiere", command=self.import_preset).pack(side="left")
        ttk.Button(row, text="🎛 لوحة EQ", command=self.open_eq).pack(side="left", padx=(6, 0))
        self.preset_var = tk.StringVar()
        self.preset_box = ttk.Combobox(row, textvariable=self.preset_var, state="readonly")
        self.preset_box.pack(side="right", fill="x", expand=True, padx=(8, 0))

        r = ttk.Frame(box)
        r.pack(fill="x", padx=8, pady=4)
        ttk.Label(r, text="محرك إزالة الضجيج:").pack(side="right")
        self.engine_names = list(engine.ENGINES.items())
        self.engine_var = tk.StringVar(value=engine.ENGINES.get(self.s.get("engine"), engine.ENGINES["mossformer"]))
        ttk.Combobox(r, textvariable=self.engine_var, values=[v for _, v in self.engine_names],
                     state="readonly").pack(side="left", fill="x", expand=True, padx=(0, 8))

        self.derev = tk.DoubleVar(value=self.s["dereverb"])
        self.strength = tk.DoubleVar(value=self.s.get("strength", 0.9))
        self.lufs = tk.StringVar(value=str(self.s["lufs"]))
        self._slider(box, "قوة إزالة الضجيج", self.strength, 0, 1, lambda v: f"{int(float(v) * 100)}%")
        self._slider(box, "إزالة صدى الغرفة", self.derev, 0, 1, lambda v: f"{int(float(v) * 100)}%")
        r = ttk.Frame(box)
        r.pack(fill="x", padx=8, pady=4)
        ttk.Label(r, text="مستوى الصوت:").pack(side="right")
        ttk.Combobox(r, textvariable=self.lufs, values=["مثل الأصلي", "-14", "-16", "-18", "-20", "-23"],
                     width=10).pack(side="right", padx=6)
        self.fmt = tk.StringVar(value=self.s.get("out_format", "wav"))
        ttk.Combobox(r, textvariable=self.fmt, values=list(engine.OUT_FORMATS), width=6,
                     state="readonly").pack(side="left")
        ttk.Label(r, text="صيغة الملف النظيف:").pack(side="left", padx=6)

        # تشغيل/ملفات
        pr = ttk.Frame(f)
        pr.pack(fill="x", padx=12, pady=6)
        ttk.Button(pr, text="▶ بعد التنظيف", command=lambda: self.play(self.last_clean)).pack(side="right", padx=2)
        ttk.Button(pr, text="▶ الأصلي", command=lambda: self.play(self.last_raw)).pack(side="right", padx=2)
        ttk.Button(pr, text="■ إيقاف", command=sd.stop).pack(side="right", padx=2)
        pr2 = ttk.Frame(f)
        pr2.pack(fill="x", padx=12, pady=2)
        ttk.Button(pr2, text="فتح المجلد", command=self.open_folder).pack(side="left", padx=2)
        ttk.Button(pr2, text="مجلد الحفظ...", command=self.choose_folder).pack(side="left", padx=2)
        ttk.Button(pr2, text="عالج ملف موجود", command=self.process_file).pack(side="right", padx=2)
        self.enh_btn = ttk.Button(pr2, text="✨ حسّن آخر تسجيل", command=self.enhance_last)
        self.enh_btn.pack(side="right", padx=2)

        self.status = ttk.Label(f, text="جاهز", foreground="#888")
        self.status.pack(fill="x", padx=12, pady=6)
        try:                                   # شعار صناعة سورية
            self._logo = tk.PhotoImage(file=os.path.join(HERE, "assets", "syrian-made-small.png"))
            ttk.Label(f, image=self._logo).pack(side="bottom", anchor="w", padx=12, pady=(4, 0))
        except Exception:
            pass
        self._toggle_enhance()

    def _toggle_enhance(self):
        on = self.enhance.get()
        if not self.recording:
            self.rec_btn.config(text="● تسجيل")
        self.s["enhance"] = on

    def _slider(self, parent, text, var, a, b, fmt):
        r = ttk.Frame(parent)
        r.pack(fill="x", padx=8, pady=4)
        lbl = ttk.Label(r, text=fmt(var.get()), width=6)
        ttk.Label(r, text=text).pack(side="right")
        lbl.pack(side="left")
        ttk.Scale(r, from_=a, to=b, variable=var, command=lambda v: lbl.config(text=fmt(v))).pack(
            side="left", fill="x", expand=True, padx=6)

    def _refresh_presets(self, select=None):
        files = sorted(p for p in os.listdir(PRESETS) if p.endswith(".json"))
        self.preset_files = files
        self.preset_box["values"] = files
        want = select or self.s.get("preset")
        self.preset_var.set(want if want in files else (files[0] if files else ""))

    def set_status(self, msg):
        self.after(0, lambda: self.status.config(text=msg))

    # ------------------------------------------------------------ التسجيل
    def toggle(self):
        if self.recording:
            self.stop()
        else:
            self.start()

    def _callback(self, indata, frames, t, status):
        mono = indata.mean(axis=1) if indata.shape[1] > 1 else indata[:, 0]
        self.q.put(mono.copy())
        self.level = float(np.abs(mono).max())

    def start(self):
        try:
            dev = int(self.dev_var.get().split(":")[0])
        except ValueError:
            dev = None
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self.last_raw = os.path.join(self.s["out_dir"], f"{stamp}_raw.wav")
        self.last_clean = None
        self.writer = sf.SoundFile(self.last_raw, "w", samplerate=SR, channels=1, subtype="PCM_24")
        try:
            ch = min(2, sd.query_devices(dev)["max_input_channels"]) if dev is not None else 1
            self.stream = sd.InputStream(device=dev, samplerate=SR, channels=ch, dtype="float32",
                                         callback=self._callback, blocksize=1024)
            self.stream.start()
        except Exception as e:
            self.writer.close()
            messagebox.showerror("خطأ بالمايك", str(e))
            return
        self.s["device"] = dev
        self.recording = True
        self.t0 = time.time()
        self.rec_btn.config(text="■ إيقاف وتنظيف" if self.enhance.get() else "■ إيقاف", bg="#333")
        self.set_status("يسجّل...")
        threading.Thread(target=self._writer_loop, daemon=True).start()

    def _writer_loop(self):
        while self.recording or not self.q.empty():
            try:
                self.writer.write(self.q.get(timeout=0.2))
            except queue.Empty:
                pass

    def stop(self):
        self.stream.stop()
        self.stream.close()
        self.recording = False
        time.sleep(0.3)
        self.writer.close()
        self.rec_btn.config(text="● تسجيل", bg="#d93025")
        if self.enhance.get():
            self._run_processing(self.last_raw)
        else:
            self._save_settings()
            self.set_status(f"انحفظ التسجيل بدون تحسين ✓  {os.path.basename(self.last_raw)}")

    def enhance_last(self):
        if self.recording:
            return
        if not self.last_raw or not os.path.exists(self.last_raw):
            self.set_status("ما في تسجيل بعد - سجّل أول أو استخدم \"عالج ملف موجود\"")
            return
        self._run_processing(self.last_raw)

    # ------------------------------------------------------------ المعالجة
    def _current_preset(self):
        name = self.preset_var.get()
        if not name:
            return {"chain": []}
        with open(os.path.join(PRESETS, name), encoding="utf-8") as f:
            return json.load(f)

    def _lufs_value(self):
        """None = بدون رفع (نفس مستوى التسجيل الأصلي)."""
        try:
            return float(self.lufs.get())
        except ValueError:
            return None

    def _engine_key(self):
        for k, v in self.engine_names:
            if v == self.engine_var.get():
                return k
        return "mossformer"

    def _run_processing(self, raw):
        self._save_settings()
        ext = self.fmt.get() or "wav"
        base = os.path.splitext(os.path.basename(raw))[0]
        if base.endswith("_raw"):
            base = base[:-4]
        out = os.path.join(self.s["out_dir"], f"{base}_clean.{ext}")
        preset = self._current_preset()
        args = (raw, out, preset, float(self.derev.get()), self._engine_key(), float(self.strength.get()),
                self._lufs_value())
        self.rec_btn.config(state="disabled")
        self.enh_btn.config(state="disabled")

        def work():
            try:
                engine.process(*args, cb=self.set_status)
                self.last_clean = out
                self.set_status(f"خلص ✓  {os.path.basename(out)}")
            except Exception as e:
                import traceback
                _log.write("\n==== " + datetime.now().isoformat() + "\n" + traceback.format_exc())
                self.set_status(f"صار خطأ: {e}  (التفاصيل في log.txt)")
            finally:
                self.after(0, lambda: (self.rec_btn.config(state="normal"), self.enh_btn.config(state="normal")))

        threading.Thread(target=work, daemon=True).start()

    def process_file(self):
        types_ = " ".join("*." + e for e in engine.AUDIO_EXT)
        p = filedialog.askopenfilename(filetypes=[("صوت أو فيديو", types_), ("كل الملفات", "*.*")])
        if p:
            self.last_raw = p
            self._run_processing(p)

    def open_eq(self):
        from eq_window import EQWindow
        name = self.preset_var.get()
        path = os.path.join(PRESETS, name) if name else ""
        if not name or name == "none.json":
            # ننشئ بريسيت جديد للـ EQ بدل ما نعدل "بدون بريسيت"
            name = "my-eq.json"
            path = os.path.join(PRESETS, name)
            if not os.path.exists(path):
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"name": "my-eq", "chain": [{"type": "eq", "bands": []}]}, f, ensure_ascii=False, indent=2)
            self._refresh_presets(select=name)
        preview = self.last_raw if self.last_raw and os.path.exists(self.last_raw) else self._latest_raw()
        EQWindow(self, path, preview_file=preview, on_saved=lambda n: self._refresh_presets(select=n),
                 load_audio=engine.load_mono)

    def _latest_raw(self):
        d = self.s["out_dir"]
        try:
            raws = sorted((f for f in os.listdir(d) if f.endswith("_raw.wav")), reverse=True)
        except OSError:
            return None
        return os.path.join(d, raws[0]) if raws else None

    def import_preset(self):
        p = filedialog.askopenfilename(filetypes=[("Premiere preset", "*.prfpset")])
        if not p:
            return
        try:
            preset, report = load_prfpset(p)
        except Exception as e:
            messagebox.showerror("ما قدرت أقرأ البريسيت", str(e))
            return
        name = "".join(c for c in preset["name"] if c.isalnum() or c in " -_").strip() or "premiere"
        dst = os.path.join(PRESETS, name + ".json")
        with open(dst, "w", encoding="utf-8") as f:
            json.dump(preset, f, ensure_ascii=False, indent=2)
        self._refresh_presets(select=name + ".json")
        icons = {"دقيق": "✅", "تقريبي": "🟡", "متجاهل": "⛔"}
        lines = [f"{icons.get(st, '')} {fx} - {st}" + (f" ({note})" if note else "") for fx, st, note in report]
        msg = f"انضاف البريسيت: {name}\n\n" + "\n".join(lines)
        msg += "\n\n✅ دقيق = نفس قيم Premiere\n🟡 تقريبي = محسوب، تقدر تعدله في ملف JSON\n⛔ متجاهل"
        messagebox.showinfo("تقرير الاستيراد", msg)

    # ------------------------------------------------------------ أدوات
    def play(self, path):
        if not path or not os.path.exists(path):
            self.set_status("ما في ملف للتشغيل بعد")
            return
        sd.stop()
        try:
            x = engine.load_mono(path)
        except Exception as e:
            self.set_status(str(e))
            return
        sd.play(x, SR)

    def choose_folder(self):
        d = filedialog.askdirectory(initialdir=self.s["out_dir"], title="وين تنحفظ التسجيلات؟")
        if d:
            self.s["out_dir"] = d
            os.makedirs(d, exist_ok=True)
            self._save_settings()
            self.set_status(f"التسجيلات تنحفظ في: {d}")

    def open_folder(self):
        d = self.s["out_dir"]
        if sys.platform.startswith("win"):
            os.startfile(d)
        elif shutil.which("xdg-open"):
            subprocess.Popen(["xdg-open", d])

    def _save_settings(self):
        self.s.update({"preset": self.preset_var.get(), "dereverb": round(float(self.derev.get()), 2),
                       "strength": round(float(self.strength.get()), 2),
                       "engine": self._engine_key(), "lufs": self.lufs.get(),
                       "enhance": bool(self.enhance.get()), "out_format": self.fmt.get()})
        with open(SETTINGS, "w", encoding="utf-8") as f:
            json.dump(self.s, f, ensure_ascii=False, indent=2)

    def _tick(self):
        if self.recording:
            el = int(time.time() - self.t0)
            self.time_lbl.config(text=f"{el // 60:02d}:{el % 60:02d}")
            db = 20 * np.log10(self.level + 1e-9)
            self.meter["value"] = max(0, min(100, (db + 60) / 60 * 100))
            if db > -1:
                self.set_status("⚠ الصوت عالي كثير - نزّل حساسية المايك")
        else:
            self.meter["value"] = 0
        self.after(50, self._tick)

    def destroy(self):
        try:
            self._save_settings()
        except Exception:
            pass
        super().destroy()


if __name__ == "__main__":
    App().mainloop()
