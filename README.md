<div align="center">

<img src="assets/icon.png" width="120" alt="Abo Hatem Voice">

# Abo Hatem Voice

**سجّل صوتك ونظّفه بالذكاء الاصطناعي: إزالة الضجيج وصدى الغرفة، واستيراد فلاتر Adobe Premiere، ولوحة EQ احترافية.**

صناعة سورية • مجاني ومفتوح المصدر • ويندوز 10/11 • يدعم كروت NVIDIA

[English](README.en.md) • [⬇️ تحميل البرنامج](../../releases/latest)

</div>

<p align="center">
  <img src="docs/screenshots/main.png" width="45%" alt="الواجهة الرئيسية">
  <img src="docs/screenshots/eq.png" width="53%" alt="لوحة EQ">
</p>

## ليش هالبرنامج؟
صنّاع المحتوى العربي يسجلوا بغرف عادية: مكيف، مروحة كمبيوتر، وصدى جدران. الحلول الاحترافية إما مدفوعة أو تحتاج رفع ملفاتك لموقع خارجي. **Abo Hatem Voice** يشتغل على جهازك بالكامل، بدون إنترنت بعد التثبيت، وبدون اشتراك.

## المميزات
- 🎙️ **تسجيل مباشر من المايك**، مع مؤشر مستوى الصوت وتنبيه إذا كان الصوت عالي ويتقطع.
- 🤖 **إزالة الضجيج بالذكاء الاصطناعي**، وتختار المحرك:
  - **MossFormer2 48k** من ClearerVoice-Studio: الأقوى، وصوتك يطلع طبيعي.
  - **DeepFilterNet3**: سريع جداً.
  - وفي شريط لقوة الإزالة، حتى ما يطلع الصوت مخنوق.
- 🏠 **إزالة صدى الغرفة** بخوارزمية WPE.
- 🎚️ **استيراد بريسيتات Adobe Premiere (.prfpset)**. البرنامج يقرأ أكثر من 20 فلتر، منها DeEsser و Compressor و Parametric EQ و Graphic EQ و Bass و Treble و DeHummer. بعد الاستيراد يطلع تقرير يوضح حالة كل فلتر: دقيق أو تقريبي أو متجاهل.
- 🎛️ **لوحة Parametric EQ**:
  - تسحب النقاط بالماوس، والمنحنى يتغير مباشرة.
  - تسمع التعديل وأنت تسويه، مع طيف الصوت خلف المنحنى.
  - مقارنة A/B بين الصوت مع الـ EQ وبدونه.
- 🔊 **مستوى الصوت** يبقى مثل الأصلي، أو تختار مستوى ثابت مثل ‎-14 LUFS لليوتيوب. وبكل الحالات في ليميتر يمنع التقطيع.
- 📁 **يقرأ كل الصيغ**: wav, mp3, aac, m4a, flac, ogg, opus، وحتى الفيديو (mp4, mov, mkv). **ويحفظ** بصيغة wav أو flac أو mp3 أو m4a.
- ✨ **التحسين اختياري**: تقدر تسجل بدون معالجة، وتحسّن التسجيل بعدين بضغطة زر.
- 🔌 **يدعم فلاتر VST3**.

## التثبيت
1. حمّل `AboHatemVoice-Setup-x.x.x.exe` من صفحة [Releases](../../releases/latest).
2. شغّله واضغط Next.
3. المثبّت يحمّل محرك الذكاء الاصطناعي، وحجمه تقريباً 3 GB. التحميل يصير مرة وحدة بس.
4. افتح **Abo Hatem Voice** من قائمة ابدأ أو من سطح المكتب.

| | الحد الأدنى | المُنصح فيه |
|---|---|---|
| النظام | Windows 10/11 64-bit | Windows 11 |
| المساحة | 6 GB | 10 GB |
| كرت الشاشة | يشتغل على المعالج | NVIDIA RTX (أسرع بكثير) |

> ويندوز ممكن يطلع تحذير SmartScreen لأن البرنامج جديد وغير موقّع. اضغط **More info** وبعدها **Run anyway**. كود البرنامج كله مفتوح هنا وتقدر تراجعه.

## طريقة الاستخدام
1. اختر المايك واضغط **● تسجيل**.
2. اضغط **■ إيقاف وتنظيف**. يطلع لك ملفين:
   - `..._raw.wav`: التسجيل الأصلي بدون أي تعديل.
   - `..._clean.wav`: الصوت النظيف.
3. قارن بينهم من زري **▶ الأصلي** و **▶ بعد التنظيف**.

التسجيلات تنحفظ في `Documents\Abo Hatem Voice`، وتقدر تغيّر المكان من زر **مجلد الحفظ...**.

### استيراد بريسيت من Premiere
1. في Premiere: من **Effect Controls**، كليك يمين على فلاتر الصوت واختر **Save Preset...**.
2. في البرنامج: اضغط **استيراد بريسيت Premiere** واختر ملف `.prfpset`.

في مثال جاهز داخل مجلد [`examples`](examples).

## التشغيل من الكود
```bat
git clone https://github.com/Abo7atem/AboHatemVoice
cd AboHatemVoice
install.bat
start.bat
```
وتقدر تعالج من سطر الأوامر:
```bat
.venv\Scripts\python.exe engine.py input.mp3 output.wav --engine mossformer --strength 0.9 --dereverb 0.3
```

### بناء ملف التثبيت
كل ما ترفع tag بالشكل `v1.0.0`، الـ workflow الموجود في [`.github/workflows/release.yml`](.github/workflows/release.yml) يبني المثبّت تلقائياً وينشره في صفحة Releases.

## شكر وتقدير
- [ClearerVoice-Studio](https://github.com/modelscope/ClearerVoice-Studio) (MossFormer2): Apache-2.0
- [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet): MIT / Apache-2.0
- [nara_wpe](https://github.com/fgnt/nara_wpe): MIT
- [pedalboard](https://github.com/spotify/pedalboard): GPL-3.0
- [pyloudnorm](https://github.com/csteinmetz1/pyloudnorm) و [uv](https://github.com/astral-sh/uv) و [Inno Setup](https://jrsoftware.org/isinfo.php)

## الرخصة
[GPL-3.0](LICENSE). تقدر تستخدم البرنامج وتعدّل عليه وتنشره، بشرط إن نسختك تبقى مفتوحة المصدر بنفس الرخصة.

---
<div align="center">

البرنامج مجاني بالكامل ومفتوح المصدر 🤍<br>
ما نطلب منكم شي غير **الدعاء لنا بالتوفيق**.


<img src="assets/syrian-made.png" height="70" alt="صناعة سورية"><br><br>
صُنع بواسطة **Abo Hatem TechZone**<br>
[YouTube](https://www.youtube.com/@bo_7atemm) • [X](https://x.com/abo_7atemm) • [TikTok](https://www.tiktok.com/@abo_7atemm) • [Telegram](https://t.me/a_7atem)

</div>
