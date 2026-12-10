"""قراءة بريسيتات الصوت من Adobe Premiere (.prfpset) وتحويلها لبريسيت البرنامج (JSON).

الفكرة:
- فلاتر Premiere الأصلية (DeEsser, Compressor, Bass, Treble, Highpass...) تخزن القيم الحقيقية
  داخل OpaqueData بصيغة ثنائية -> نقرأها كما هي (دقيق).
- فلاتر Audition (Parametric EQ, Graphic EQ, Amplify, Hard Limiter...) تخزن أرقام بين 0 و 1
  -> نحولها حسب مدى كل فلتر (تقريبي لبعض القيم).
كل فلتر يطلع معه تقرير: دقيق / تقريبي / متجاهل.
"""
import base64
import re
import struct
import xml.etree.ElementTree as ET

EXACT, APPROX, SKIP = "دقيق", "تقريبي", "متجاهل"

EQ_FREQ_MIN, EQ_FREQ_MAX = 10.0, 24000.0
EQ_GAIN_RANGE = 38.0
GEQ_GAIN_RANGE = 20.0
AMP_ZERO, AMP_SCALE = 2 / 3, 144.0

GEQ_FREQS = {
    10: [31, 63, 125, 250, 500, 1000, 2000, 4000, 8000, 16000],
    20: [31.5, 44, 63, 88, 125, 180, 250, 355, 500, 710, 1000, 1400, 2000, 2800, 4000, 5600, 8000, 11000, 16000, 22000],
    30: [25, 31.5, 40, 50, 63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000,
         2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000, 20000],
}

CREATIVE = ("Reverb", "Studio Reverb", "Surround Reverb", "Convolution Reverb", "Delay", "Analog Delay",
            "Multitap Delay", "Chorus", "Chorus/Flanger", "Flanger", "Phaser", "Distortion", "Guitar Suite",
            "Pitch Shifter", "PitchShifter", "Invert", "Swap Channels", "Fill Left with Right",
            "Fill Right with Left", "Balance", "Channel Mixer", "Stereo Expander", "Loudness Radar",
            "Panner", "Binauralizer - Ambisonics", "Panner - Ambisonics")


# ------------------------------------------------------------------ أدوات
def _opaque_floats(raw):
    try:
        b = base64.b64decode(raw)
    except Exception:
        return None
    if len(b) < 12 or b[1:8] != b" nafetS":
        return None
    n = (len(b) - 12) // 4
    return list(struct.unpack("<" + "f" * n, b[12:12 + 4 * n]))


def _opaque_xml(raw):
    try:
        t = base64.b64decode(raw).decode("utf-8", "ignore")
    except Exception:
        return {}
    if "<prop.map" not in t:
        return {}
    out = {}
    m = re.search(r"<key>FactoryPreset</key>\s*<ustring>(.*?)</ustring>", t, re.S)
    if m:
        out["factory"] = m.group(1)
    m = re.search(r"<key>ParamList</key>\s*<array>(.*?)</array>", t, re.S)
    if m:
        out["list"] = [float(v) for v in re.findall(r"<float>([^<]+)</float>", m.group(1))]
    return out


def _db_from_text(s):
    m = re.search(r"([+-]?\d+(?:\.\d+)?)\s*dB", s or "")
    return float(m.group(1)) if m else None


def _freq(v):
    return round(EQ_FREQ_MIN + float(v) * (EQ_FREQ_MAX - EQ_FREQ_MIN), 1)


def _g(v, rng):
    return round((2 * float(v) - 1) * rng, 2)


def _find(d, *keys, default=None):
    """يدور على باراميتر بالاسم (بدون حساسية لحالة الأحرف وبشكل جزئي)."""
    low = {k.lower(): v for k, v in d.items()}
    for k in keys:
        if k.lower() in low:
            return low[k.lower()]
    for k in keys:
        for name, v in low.items():
            if k.lower() in name:
                return v
    return default


# ------------------------------------------------------------------ قراءة الملف
def _components(path):
    root = ET.parse(path).getroot()
    objs = {el.get("ObjectID"): el for el in root if el.get("ObjectID")}

    name = "premiere-preset"
    for el in root.iter("TreeItem"):
        n = el.find("./TreeItemBase/Name")
        if n is not None and n.text:
            name = n.text

    comps = []
    for fpi in root.findall("FilterPresetItem"):
        for fp in fpi.iter("FilterPreset"):
            ref = fp.get("ObjectRef")
            if ref and ref in objs:
                c = objs[ref].find("Component")
                if c is not None and c.get("ObjectRef") in objs:
                    comps.append(objs[c.get("ObjectRef")])
    if not comps:   # بعض الملفات فيها فلتر واحد بدون FilterPresetItem
        comps = [el for el in root if el.tag == "AudioFilterComponent"]

    # كل فلتر محفوظ 3 مرات (مونو/ستيريو/5.1) -> نختار نسخة وحدة لكل فلتر
    groups = []
    for afc in comps:
        ac = afc.find("AudioComponent")
        ct = ac.findtext("ChannelType") if ac is not None else "0"
        groups.append((ct, afc))
    has_mono = any(ct == "0" for ct, _ in groups)
    chosen = [afc for ct, afc in groups if ct == "0"] if has_mono else [afc for _, afc in groups]

    out = []
    for afc in chosen:
        comp = afc.find("AudioComponent/Component")
        disp = comp.findtext("DisplayName") or "?"
        bypass = (comp.findtext("Bypass") or "false") == "true"
        names, norm = [], {}
        for p in comp.find("Params"):
            pe = objs.get(p.get("ObjectRef"))
            if pe is None:
                continue
            pname = pe.findtext("Name") or ""
            parts = (pe.findtext("StartKeyframe") or "").split(",")
            try:
                val = float(parts[1]) if parts[1] not in ("true", "false") else float(parts[1] == "true")
            except (IndexError, ValueError):
                continue
            names.append(pname)
            if pname:
                norm[pname] = val
        opaque = afc.findtext("OpaqueData") or ""
        real = {}
        fl = _opaque_floats(opaque)
        if fl:
            pn = [n for n in names if n != "Bypass"]
            for i, v in enumerate(fl[:len(pn)]):
                if pn[i]:
                    real[pn[i]] = v
        out.append({"name": disp, "bypass": bypass, "norm": norm, "real": real, "xml": _opaque_xml(opaque)})
    return name, out


# ------------------------------------------------------------------ تحويل كل فلتر
def _convert(c):
    """يرجع (خطوات, حالة, ملاحظة)."""
    n, N, R, X = c["name"], c["norm"], c["real"], c["xml"]
    key = n.lower()

    if c["bypass"]:
        return [], SKIP, "الفلتر كان مطفي في Premiere"

    if key == "deesser":
        if R:
            return [{"type": "deesser", "threshold_db": round(_find(R, "Threshold"), 1),
                     "center_hz": _find(R, "Center Frequency", default=5000),
                     "bandwidth_hz": _find(R, "Bandwidth", default=3000)}], EXACT, ""
        return [{"type": "deesser", "threshold_db": round(-80 * (1 - _find(N, "Threshold", default=0.5)), 1),
                 "center_hz": 5000, "bandwidth_hz": 3000}], APPROX, ""

    if key in ("single-band compressor", "tube-modeled compressor", "dynamics", "dynamics processing"):
        if R and _find(R, "Ratio") is not None:
            return [{"type": "compressor", "threshold_db": round(_find(R, "Threshold", default=0), 2),
                     "ratio": round(max(1.0, _find(R, "Ratio", default=1)), 2),
                     "attack_ms": _find(R, "Attack", default=10), "release_ms": _find(R, "Release", default=100),
                     "gain_db": round(_find(R, "Gain", "Output Gain", "Makeup", default=0), 2)}], EXACT, ""
        if "Threshold" in N:
            return [{"type": "compressor", "threshold_db": round(-60 * (1 - N["Threshold"]), 1),
                     "ratio": round(1 + 19 * _find(N, "Ratio", default=0.1), 1), "attack_ms": 10,
                     "release_ms": 100, "gain_db": _g(_find(N, "Gain", "Output", default=0.5), 30)}], APPROX, ""
        return [{"type": "compressor", "threshold_db": -20, "ratio": 2.5, "attack_ms": 10, "release_ms": 120,
                 "gain_db": 0}], APPROX, "قيم افتراضية للضغط"

    if key == "multiband compressor":
        return [{"type": "compressor", "threshold_db": -20, "ratio": 2.0, "attack_ms": 15, "release_ms": 150,
                 "gain_db": 0}], APPROX, "تم تمثيله بكومبريسر واحد ناعم"

    if key == "amplify":
        db = _db_from_text(X.get("factory"))
        if db is None:
            db = round((_find(N, "Gain", "Left", default=AMP_ZERO) - AMP_ZERO) * AMP_SCALE, 1)
            return [{"type": "gain", "db": db}], APPROX, ""
        return [{"type": "gain", "db": db}], EXACT, X.get("factory", "")

    if key in ("volume", "channel volume", "gain"):
        v = _find(R, "Level", "Volume", "Gain", "Left")
        if v is not None:
            return [{"type": "gain", "db": round(v, 2)}], EXACT, ""
        return [], SKIP, "ما قدرت أقرأ قيمة الصوت"

    if key == "hard limiter":
        return [{"type": "limiter", "ceiling_db": -0.1}], APPROX, "السقف ‎-0.1 dB"

    if key in ("bass", "treble"):
        boost = _find(R, "Boost", "Gain")
        if boost is None:
            boost, st = _g(_find(N, "Boost", default=0.5), 24), APPROX
        else:
            st = EXACT
        kind, hz = ("lowshelf", 200.0) if key == "bass" else ("highshelf", 4000.0)
        return [{"type": "eq", "bands": [{"kind": kind, "hz": hz, "db": round(boost, 2), "q": 0.7}]}], st, ""

    if key in ("highpass", "lowpass"):
        hz = _find(R, "Cutoff")
        st = EXACT if hz is not None else APPROX
        if hz is None:
            hz = 80.0 if key == "highpass" else 12000.0
        return [{"type": "eq", "bands": [{"kind": key, "hz": round(hz, 1)}]}], st, ""

    if key == "bandpass":
        hz, q = _find(R, "Center"), _find(R, "Q", default=1.0)
        if hz is None:
            return [], SKIP, "ما قدرت أقرأ التردد"
        bw = hz / max(q, 0.1)
        return [{"type": "eq", "bands": [{"kind": "highpass", "hz": max(20, hz - bw / 2)},
                                         {"kind": "lowpass", "hz": hz + bw / 2}]}], EXACT, ""

    if key in ("notch filter", "simple notch filter", "notch"):
        hz = _find(R, "Center", "Frequency")
        if hz is None:
            return [], SKIP, "ما قدرت أقرأ التردد"
        return [{"type": "eq", "bands": [{"kind": "peak", "hz": hz, "db": -30, "q": max(2.0, _find(R, "Q", default=10))}]}], EXACT, ""

    if key == "simple parametric eq":
        hz, q, db = _find(R, "Center"), _find(R, "Q", default=1), _find(R, "Boost", "Gain")
        if hz is None or db is None:
            return [], SKIP, "ما قدرت أقرأ القيم"
        return [{"type": "eq", "bands": [{"kind": "peak", "hz": hz, "db": db, "q": q}]}], EXACT, ""

    if key == "parametric equalizer":
        P = dict(N)
        lst = X.get("list")
        if lst and len(lst) >= 46:          # نفس الترتيب في ParamList
            order = [n for n in N if n != "Bypass"]
            for i, nm in enumerate(order[:len(lst)]):
                P[nm] = lst[i]
        bands = []
        if P.get("High-Pass Filter Enable", 0) >= 0.5:
            bands.append({"kind": "highpass", "hz": _freq(P["High-Pass Cutoff Frequency"])})
        if P.get("Low Shelf Enable", 1) >= 0.5:
            bands.append({"kind": "lowshelf", "hz": _freq(P["Low Shelf Frequency"]),
                          "db": _g(P["Low Shelf Gain"], EQ_GAIN_RANGE), "q": 0.7})
        for i in range(1, 6):
            if P.get(f"EQ Band {i} Enable", 1) < 0.5:
                continue
            hz = _freq(P[f"EQ Band {i} Center Frequency"])
            bw = P.get(f"EQ Band {i} Bandwidth", 0) * (EQ_FREQ_MAX - EQ_FREQ_MIN)
            q = round(min(4.0, max(0.3, hz / bw)), 2) if bw > 0 else 0.8
            bands.append({"kind": "peak", "hz": hz, "db": _g(P[f"EQ Band {i} Gain"], EQ_GAIN_RANGE), "q": q})
        if P.get("High Shelf Enable", 1) >= 0.5:
            bands.append({"kind": "highshelf", "hz": _freq(P["High Shelf Frequency"]),
                          "db": _g(P["High Shelf Gain"], EQ_GAIN_RANGE), "q": 0.7})
        if P.get("Low-Pass Filter Enable", 0) >= 0.5:
            bands.append({"kind": "lowpass", "hz": _freq(P["Low-Pass Cutoff Frequency"])})
        bands = [b for b in bands if b["kind"] in ("highpass", "lowpass") or abs(b["db"]) > 0.01]
        return [{"type": "eq", "bands": bands}], APPROX, "الترددات والكسب محسوبة من قيم Premiere"

    m = re.match(r"graphic equalizer \((\d+) bands?\)", key)
    if m:
        cnt = int(m.group(1))
        freqs = GEQ_FREQS.get(cnt)
        lst = X.get("list") or [v for k, v in N.items() if k not in ("Bypass",)]
        if not freqs or len(lst) < cnt:
            return [], SKIP, "ما قدرت أقرأ النطاقات"
        bands = []
        for f, v in zip(freqs, lst[:cnt]):
            db = _g(v, GEQ_GAIN_RANGE)
            if abs(db) > 0.05:
                bands.append({"kind": "peak", "hz": f, "db": db, "q": 1.4 if cnt == 10 else (2.1 if cnt == 20 else 4.3)})
        return [{"type": "eq", "bands": bands}], APPROX, f"{len(bands)} نطاق فعّال"

    if key in ("denoise", "adaptive noise reduction", "dynamic noise reduction"):
        return [{"type": "denoise_hint"}], APPROX, "بدلناه بالذكاء الاصطناعي (MossFormer2/DeepFilterNet) في إعدادات البرنامج"

    if key == "dehummer":
        txt = (X.get("factory") or "") + " " + " ".join(f"{k}={v}" for k, v in R.items())
        base = 50.0 if "50" in txt else 60.0
        return [{"type": "dehum", "hz": base, "harmonics": 5}], APPROX, f"إزالة طنين {int(base)} Hz"

    if key == "vocal enhancer":
        mode = (X.get("factory") or "").lower()
        if "female" in mode:
            bands = [{"kind": "highpass", "hz": 100}, {"kind": "peak", "hz": 350, "db": -2, "q": 1},
                     {"kind": "peak", "hz": 3500, "db": 2.5, "q": 1}]
        else:
            bands = [{"kind": "highpass", "hz": 70}, {"kind": "peak", "hz": 250, "db": -2.5, "q": 1},
                     {"kind": "peak", "hz": 3000, "db": 2.5, "q": 1}]
        return [{"type": "eq", "bands": bands},
                {"type": "compressor", "threshold_db": -18, "ratio": 2.0, "attack_ms": 10, "release_ms": 120,
                 "gain_db": 0}], APPROX, "منحنى تقريبي لـ Vocal Enhancer"

    if key in ("mastering",):
        return [], SKIP, "Mastering ما ندعمه حالياً"

    if n in CREATIVE or key in (x.lower() for x in CREATIVE):
        return [], SKIP, "مؤثر إبداعي (صدى/تأخير/...) ما يفيد بتنظيف الصوت"

    # فلتر غير معروف: نحاول نلقى كسب صوت على الأقل
    g = _find(R, "Gain", "Volume", "Level")
    if g is not None and -40 < g < 40:
        return [{"type": "gain", "db": round(g, 2)}], APPROX, "فلتر غير معروف - أخذنا الكسب فقط"
    return [], SKIP, "فلتر غير مدعوم"


def load_prfpset(path):
    """يرجع (preset, report) - report قائمة (اسم الفلتر, الحالة, ملاحظة)."""
    name, comps = _components(path)
    chain, report = [], []
    for c in comps:
        steps, st, note = _convert(c)
        chain.extend(steps)
        report.append((c["name"], st, note))
    return {"name": name, "source": "Adobe Premiere", "chain": chain}, report


if __name__ == "__main__":
    import json
    import sys
    preset, rep = load_prfpset(sys.argv[1])
    print(json.dumps(preset, ensure_ascii=False, indent=2))
    for r in rep:
        print(" | ".join(r))
