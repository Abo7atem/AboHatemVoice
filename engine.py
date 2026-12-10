"""معالجة الصوت: إزالة صدى الغرفة -> إزالة الضجيج -> البريسيت -> ضبط مستوى الصوت."""
import os
import subprocess
import sys
import tempfile
import types

import numpy as np
import soundfile as sf
from scipy import signal

SR = 48000


def log(cb, msg):
    if cb:
        cb(msg)
    else:
        print(msg)


# ---------------------------------------------------------------- تحميل/حفظ (أي صيغة عبر ffmpeg)
HERE = os.path.dirname(os.path.abspath(__file__))
AUDIO_EXT = ("wav", "mp3", "aac", "m4a", "flac", "ogg", "opus", "wma", "aiff", "aif", "ac3", "amr",
             "mp4", "mov", "mkv", "webm", "avi", "m4v", "3gp", "caf")
OUT_FORMATS = {"wav": ["-c:a", "pcm_s24le"], "flac": ["-c:a", "flac"],
               "mp3": ["-c:a", "libmp3lame", "-b:a", "320k"], "m4a": ["-c:a", "aac", "-b:a", "256k"]}


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def _run(cmd, **kw):
    flags = 0x08000000 if os.name == "nt" else 0      # بدون نافذة سوداء على ويندوز
    return subprocess.run(cmd, capture_output=True, creationflags=flags, **kw)


def load_mono(path):
    """يقرأ أي ملف صوت أو فيديو (mp3, aac, m4a, mp4, ...) ويحوله مونو 48kHz."""
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext in ("wav", "flac", "aiff", "aif"):
        try:
            x, sr = sf.read(path, dtype="float32", always_2d=True)
            x = x.mean(axis=1)
            if sr != SR:
                from math import gcd
                g = gcd(sr, SR)
                x = signal.resample_poly(x, SR // g, sr // g).astype(np.float32)
            return x
        except Exception:
            pass
    r = _run([ffmpeg_exe(), "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"])
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError("ما قدرت أقرأ الملف: " + r.stderr.decode("utf-8", "ignore")[-300:])
    return np.frombuffer(r.stdout, dtype=np.float32).copy()


def save(path, x):
    """يحفظ حسب امتداد الملف: wav / flac / mp3 / m4a."""
    x = np.clip(x, -1, 1).astype(np.float32)
    ext = os.path.splitext(path)[1].lower().lstrip(".")
    if ext == "wav":
        sf.write(path, x, SR, subtype="PCM_24")
        return path
    fd, tmp = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        sf.write(tmp, x, SR, subtype="FLOAT")
        r = _run([ffmpeg_exe(), "-v", "error", "-y", "-i", tmp] + OUT_FORMATS.get(ext, []) + [path])
        if r.returncode != 0:
            raise RuntimeError("ما قدرت أحفظ الملف: " + r.stderr.decode("utf-8", "ignore")[-300:])
    finally:
        os.remove(tmp)
    return path


def highpass(x, hz=70):
    sos = signal.butter(4, hz, "highpass", fs=SR, output="sos")
    return signal.sosfiltfilt(sos, x).astype(np.float32)


# ---------------------------------------------------------------- 1) صدى الغرفة (WPE)
def dereverb(x, strength=1.0, cb=None):
    """WPE: خوارزمية معروفة لإزالة الصدى/الريفيرب. strength من 0 إلى 1."""
    if strength <= 0:
        return x
    from nara_wpe.wpe import wpe
    from nara_wpe.utils import stft, istft

    log(cb, "إزالة صدى الغرفة...")
    size, shift = 1024, 256
    out = np.zeros_like(x)
    chunk = SR * 30                      # نعالج كل 30 ثانية لوحدها حتى ما تثقل الذاكرة
    pad = SR // 2
    for start in range(0, len(x), chunk):
        a, b = max(0, start - pad), min(len(x), start + chunk + pad)
        seg = x[a:b]
        Y = stft(seg[None, :], size=size, shift=shift).transpose(2, 0, 1)
        Z = wpe(Y, taps=10, delay=3, iterations=3, statistics_mode="full")
        y = istft(Z.transpose(1, 2, 0), size=size, shift=shift)[0][: len(seg)]
        s0 = start - a
        n = min(chunk, len(x) - start)
        out[start:start + n] = y[s0:s0 + n]
    return (strength * out + (1 - strength) * x).astype(np.float32)


# ---------------------------------------------------------------- 2) الضجيج بالذكاء الاصطناعي
ENGINES = {
    "mossformer": "MossFormer2 48k (الأقوى - صوت طبيعي)",
    "deepfilter": "DeepFilterNet3 (سريع)",
    "none": "بدون إزالة ضجيج",
}
_df = None
_cv = None


def _load_deepfilter():
    global _df
    if _df is not None:
        return _df
    # توافق DeepFilterNet مع إصدارات torchaudio الجديدة
    import torchaudio  # noqa: F401
    if "torchaudio.backend.common" not in sys.modules:
        m = types.ModuleType("torchaudio.backend.common")

        class AudioMetaData:
            pass

        m.AudioMetaData = AudioMetaData
        sys.modules.setdefault("torchaudio.backend", types.ModuleType("torchaudio.backend"))
        sys.modules["torchaudio.backend.common"] = m
    from df.enhance import init_df
    model, state, _ = init_df(log_level="ERROR")
    _df = (model, state)
    return _df


def _deepfilter(x, atten_db):
    import torch
    model, state = _load_deepfilter()      # لازم قبل استيراد df
    from df.enhance import enhance
    y = enhance(model, state, torch.from_numpy(x)[None, :], atten_lim_db=atten_db)
    return y[0].cpu().numpy().astype(np.float32)[: len(x)]


class _quiet:
    """يمنع المكتبات من الكتابة على شاشة غير موجودة (لما البرنامج يشتغل بدون نافذة)."""

    def __enter__(self):
        import io
        self.saved = (sys.stdout, sys.stderr)
        sys.stdout = sys.stdout or io.StringIO()
        sys.stderr = sys.stderr or io.StringIO()
        return self

    def __exit__(self, *a):
        sys.stdout, sys.stderr = self.saved
        return False


def _mossformer(x):
    """MossFormer2_SE_48K من ClearerVoice-Studio (علي بابا) - تحسين كلام بجودة 48kHz."""
    global _cv
    cwd = os.getcwd()
    os.chdir(HERE)                     # النموذج ينحفظ في مجلد البرنامج/checkpoints
    try:
        if _cv is None:
            with _quiet():
                from clearvoice import ClearVoice
                _cv = ClearVoice(task="speech_enhancement", model_names=["MossFormer2_SE_48K"])
        fd, tmp = tempfile.mkstemp(suffix=".wav")
        os.close(fd)
        sf.write(tmp, x, SR, subtype="FLOAT")
        try:
            with _quiet():
                y = _cv(input_path=tmp, online_write=False)
        finally:
            os.remove(tmp)
    finally:
        os.chdir(cwd)
    y = np.asarray(y, dtype=np.float32).reshape(-1)
    if len(y) < len(x):
        y = np.pad(y, (0, len(x) - len(y)))
    return y[: len(x)]


def denoise(x, engine="mossformer", strength=0.9, cb=None):
    """strength من 0 إلى 1: كم نعتمد على الصوت المنظف مقابل الأصلي.
    1 = نظيف تماماً، 0.85 مثلاً = يبقى شوي من الصوت الأصلي حتى ما يحس مخنوق."""
    if engine == "none" or strength <= 0:
        return x
    try:
        import torch
        dev = "GPU" if torch.cuda.is_available() else "CPU"
    except Exception:
        dev = "CPU"
    log(cb, f"إزالة الضجيج: {ENGINES.get(engine, engine)} على {dev}...")
    try:
        if engine == "deepfilter":
            y = _deepfilter(x, 100.0)
        else:
            y = _mossformer(x)
    except (Exception, SystemExit) as e:
        raise RuntimeError(f"نموذج {engine} ما اشتغل: {e}") from e
    # نطابق المستوى قبل الخلط حتى ما يتغير الحجم
    rx, ry = np.sqrt(np.mean(x ** 2) + 1e-12), np.sqrt(np.mean(y ** 2) + 1e-12)
    xm = x * (ry / rx)
    return (strength * y + (1 - strength) * xm).astype(np.float32)


# ---------------------------------------------------------------- 3) البريسيت
def _deesser(x, threshold_db=-40.0, center_hz=5000.0, bandwidth_hz=3000.0, ratio=4.0, max_red_db=12.0):
    lo = max(1000.0, center_hz - bandwidth_hz / 2)
    hi = min(SR / 2 - 100, center_hz + bandwidth_hz / 2)
    hp = signal.butter(4, lo, "highpass", fs=SR, output="sos")
    high = signal.sosfiltfilt(hp, x)
    low = x - high
    bp = signal.butter(2, [lo, hi], "bandpass", fs=SR, output="sos")
    det = signal.sosfilt(bp, x)
    win = int(SR * 0.005)
    env = np.sqrt(np.convolve(det ** 2, np.ones(win) / win, mode="same") + 1e-12)
    lev = 20 * np.log10(env)
    red = np.clip((lev - threshold_db) * (1 - 1 / ratio), 0, max_red_db)
    # تنعيم: هجوم سريع، رجوع أبطأ
    a_att, a_rel = np.exp(-1 / (SR * 0.001)), np.exp(-1 / (SR * 0.060))
    g = np.empty_like(red)
    prev = 0.0
    for i, r in enumerate(red):
        a = a_att if r > prev else a_rel
        prev = a * prev + (1 - a) * r
        g[i] = prev
    return (low + high * 10 ** (-g / 20)).astype(np.float32)


def apply_preset(x, preset, cb=None):
    import pedalboard as pb

    for st in preset.get("chain", []):
        t = st["type"]
        if t == "deesser":
            log(cb, "De-esser...")
            x = _deesser(x, st["threshold_db"], st["center_hz"], st["bandwidth_hz"])
        elif t == "gain":
            x = x * 10 ** (st["db"] / 20)
        elif t == "limiter":
            x = peak_limit(np.asarray(x, dtype=np.float32), st.get("ceiling_db", -0.1))
        elif t == "eq":
            import eq as eqmod
            log(cb, "EQ...")
            x = eqmod.apply(np.asarray(x, dtype=np.float32), st.get("bands", []), st.get("master_db", 0.0), SR)
        elif t == "dehum":
            fx = [pb.PeakFilter(cutoff_frequency_hz=st["hz"] * k, gain_db=-30, q=30)
                  for k in range(1, st.get("harmonics", 5) + 1) if st["hz"] * k < SR / 2 - 200]
            log(cb, "إزالة الطنين...")
            x = pb.Pedalboard(fx)(x, SR)
        elif t == "vst3":
            log(cb, f"VST3: {os.path.basename(st['path'])}...")
            plug = pb.load_plugin(st["path"])
            for k, v in st.get("params", {}).items():
                setattr(plug, k, v)
            x = plug(x.reshape(1, -1), SR).mean(axis=0)
        elif t == "compressor":
            board = []
            if st.get("ratio", 1) > 1.0:
                board.append(pb.Compressor(threshold_db=st["threshold_db"], ratio=st["ratio"],
                                           attack_ms=st["attack_ms"], release_ms=st["release_ms"]))
            board.append(pb.Gain(gain_db=st.get("gain_db", 0)))
            x = pb.Pedalboard(board)(x, SR)
    return np.asarray(x, dtype=np.float32)


# ---------------------------------------------------------------- 4) مستوى الصوت
def loudness(x, target_lufs):
    import pyloudnorm as pyln
    meter = pyln.Meter(SR)
    cur = meter.integrated_loudness(x.astype(np.float64))
    if not np.isfinite(cur):
        return x, cur
    return (x * 10 ** ((target_lufs - cur) / 20)).astype(np.float32), cur


def peak_limit(x, ceiling_db=-1.0, lookahead_ms=5.0, release_ms=80.0):
    """ليميتر بسيط بنظرة مسبقة: يمنع الذروة تتعدى السقف بدون تشويه واضح."""
    from scipy.ndimage import minimum_filter1d
    c = 10 ** (ceiling_db / 20)
    need = np.minimum(1.0, c / (np.abs(x) + 1e-9))
    la = max(1, int(SR * lookahead_ms / 1000))
    g = minimum_filter1d(need, size=2 * la + 1)
    sm = np.convolve(g, np.ones(la) / la, mode="same")
    g = np.minimum(g, sm)
    y = x * g
    return np.clip(y, -c, c).astype(np.float32)


def finalize(x, target_lufs=-14.0, ceiling_db=-1.0):
    """يوصل للـ LUFS المطلوب والذروة ما تتعدى ceiling_db."""
    for _ in range(3):
        x, _ = loudness(x, target_lufs)
        x = peak_limit(x, ceiling_db)
    return x


# ---------------------------------------------------------------- كل المراحل
def process(in_path, out_path, preset, dereverb_strength=0.3, denoise_engine="mossformer",
            denoise_strength=0.9, target_lufs=None, cb=None):
    """target_lufs=None يعني نحافظ على مستوى صوت التسجيل الأصلي (بدون رفع)."""
    x = load_mono(in_path)
    _, orig_lufs = loudness(x, -20.0)
    x = highpass(x, 60)
    x = denoise(x, denoise_engine, denoise_strength, cb)
    x = dereverb(x, dereverb_strength, cb)
    if preset.get("chain"):
        log(cb, "تطبيق البريسيت...")
        x, _ = loudness(x, -20.0)        # مستوى ثابت قبل البريسيت حتى تشتغل عتبات الفلاتر صح
        x = apply_preset(x, preset, cb)
    if target_lufs is None:
        # نرجّع نفس مستوى الأصلي، والليميتر بس يمنع التقطيع
        if np.isfinite(orig_lufs):
            x, _ = loudness(x, orig_lufs)
        x = peak_limit(x, -1.0)
    else:
        log(cb, f"ضبط مستوى الصوت على {target_lufs:g} LUFS...")
        x = finalize(x, target_lufs)
    save(out_path, x)
    log(cb, "خلص ✓")
    return out_path


if __name__ == "__main__":
    import json
    import argparse

    ap = argparse.ArgumentParser(description="عالج ملف صوت بنفس سلسلة البرنامج")
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--preset", default="presets/audio-bo-hatem.json")
    ap.add_argument("--dereverb", type=float, default=0.3)
    ap.add_argument("--engine", default="mossformer", choices=list(ENGINES))
    ap.add_argument("--strength", type=float, default=0.9)
    ap.add_argument("--lufs", type=float, default=None, help="بدونه = نفس مستوى الأصلي")
    a = ap.parse_args()
    with open(a.preset, encoding="utf-8") as f:
        p = json.load(f)
    process(a.input, a.output, p, a.dereverb, a.engine, a.strength, a.lufs)
