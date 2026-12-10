"""Parametric EQ: نفس الحسابات للمعالجة وللرسم (اللي تشوفه على المنحنى هو اللي تسمعه).

النطاقات: highpass, lowshelf, peak, highshelf, lowpass
كل نطاق: {"kind", "hz", "db", "q", "on", "slope"(للـ highpass/lowpass بالـ dB/Octave)}
"""
import numpy as np
from scipy import signal

SR = 48000
NYQ_SAFE = SR * 0.45


def _biquad(kind, hz, db, q, sr=SR):
    """معادلات RBJ Audio EQ Cookbook."""
    hz = float(min(max(hz, 10.0), sr * 0.45))
    q = float(max(q, 0.05))
    A = 10 ** (db / 40)
    w0 = 2 * np.pi * hz / sr
    cw, sw = np.cos(w0), np.sin(w0)
    alpha = sw / (2 * q)
    if kind == "peak":
        b = [1 + alpha * A, -2 * cw, 1 - alpha * A]
        a = [1 + alpha / A, -2 * cw, 1 - alpha / A]
    elif kind == "lowshelf":
        sa = 2 * np.sqrt(A) * alpha
        b = [A * ((A + 1) - (A - 1) * cw + sa), 2 * A * ((A - 1) - (A + 1) * cw), A * ((A + 1) - (A - 1) * cw - sa)]
        a = [(A + 1) + (A - 1) * cw + sa, -2 * ((A - 1) + (A + 1) * cw), (A + 1) + (A - 1) * cw - sa]
    elif kind == "highshelf":
        sa = 2 * np.sqrt(A) * alpha
        b = [A * ((A + 1) + (A - 1) * cw + sa), -2 * A * ((A - 1) + (A + 1) * cw), A * ((A + 1) + (A - 1) * cw - sa)]
        a = [(A + 1) - (A - 1) * cw + sa, 2 * ((A - 1) - (A + 1) * cw), (A + 1) - (A - 1) * cw - sa]
    else:
        raise ValueError(kind)
    b, a = np.array(b) / a[0], np.array(a) / a[0]
    return np.concatenate([b, a])[None, :]


def band_sos(band, sr=SR):
    if not band.get("on", True):
        return None
    k = band["kind"]
    if k in ("highpass", "lowpass"):
        order = max(1, int(round(band.get("slope", 12) / 6)))
        hz = min(max(band["hz"], 10.0), sr * 0.45)
        return signal.butter(order, hz, "highpass" if k == "highpass" else "lowpass", fs=sr, output="sos")
    if abs(band.get("db", 0)) < 1e-3:
        return None
    return _biquad(k, band["hz"], band["db"], band.get("q", 0.7), sr)


def make_sos(bands, sr=SR):
    parts = [s for s in (band_sos(b, sr) for b in bands) if s is not None]
    if not parts:
        return None
    return np.vstack(parts)


def apply(x, bands, master_db=0.0, sr=SR):
    sos = make_sos(bands, sr)
    y = signal.sosfilt(sos, x).astype(np.float32) if sos is not None else x
    if master_db:
        y = y * 10 ** (master_db / 20)
    return y.astype(np.float32)


def response(bands, freqs, sr=SR):
    """الاستجابة الكلية بالـ dB عند الترددات المعطاة."""
    total = np.zeros_like(freqs, dtype=float)
    for b in bands:
        sos = band_sos(b, sr)
        if sos is None:
            continue
        _, h = signal.sosfreqz(sos, worN=freqs, fs=sr)
        total += 20 * np.log10(np.abs(h) + 1e-12)
    return total


def band_response(band, freqs, sr=SR):
    sos = band_sos(band, sr)
    if sos is None:
        return np.zeros_like(freqs, dtype=float)
    _, h = signal.sosfreqz(sos, worN=freqs, fs=sr)
    return 20 * np.log10(np.abs(h) + 1e-12)


# ------------------------------------------------------------ تخطيط ثابت مثل Premiere
SLOTS = [
    ("HP", "highpass"), ("L", "lowshelf"), ("1", "peak"), ("2", "peak"), ("3", "peak"),
    ("4", "peak"), ("5", "peak"), ("H", "highshelf"), ("LP", "lowpass"),
]
DEFAULTS = {
    "HP": {"kind": "highpass", "hz": 80, "slope": 12, "on": False},
    "L": {"kind": "lowshelf", "hz": 100, "db": 0, "q": 0.7, "on": True},
    "1": {"kind": "peak", "hz": 200, "db": 0, "q": 1.0, "on": True},
    "2": {"kind": "peak", "hz": 500, "db": 0, "q": 1.0, "on": True},
    "3": {"kind": "peak", "hz": 1000, "db": 0, "q": 1.0, "on": True},
    "4": {"kind": "peak", "hz": 3000, "db": 0, "q": 1.0, "on": True},
    "5": {"kind": "peak", "hz": 8000, "db": 0, "q": 1.0, "on": True},
    "H": {"kind": "highshelf", "hz": 10000, "db": 0, "q": 0.7, "on": True},
    "LP": {"kind": "lowpass", "hz": 18000, "slope": 12, "on": False},
}


def to_slots(bands):
    """يوزع نطاقات البريسيت على الخانات التسع الثابتة."""
    out = {k: dict(v) for k, v in DEFAULTS.items()}
    peaks = [b for b in bands if b["kind"] == "peak"]
    for b in bands:
        k = b["kind"]
        slot = {"highpass": "HP", "lowshelf": "L", "highshelf": "H", "lowpass": "LP"}.get(k)
        if slot:
            out[slot].update(b)
            out[slot]["on"] = b.get("on", True)
    for i, b in enumerate(peaks[:5]):
        out[str(i + 1)].update(b)
        out[str(i + 1)]["on"] = b.get("on", True)
    for v in out.values():
        v["hz"] = float(min(v["hz"], NYQ_SAFE))
    return out


def from_slots(slots):
    return [dict(slots[name], kind=kind) for name, kind in SLOTS]
