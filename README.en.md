<div align="center">

<img src="assets/icon.png" width="120" alt="Abo Hatem Voice">

# Abo Hatem Voice

**Record your voice and clean it with AI: noise and room-echo removal, Adobe Premiere preset import, and a live parametric EQ.**

Syrian Made • Free & open source • Windows 10/11 • NVIDIA GPU accelerated

[العربية](README.md) • [⬇️ Download](../../releases/latest)

</div>

<p align="center">
  <img src="docs/screenshots/main.png" width="45%" alt="Main window">
  <img src="docs/screenshots/eq.png" width="53%" alt="EQ panel">
</p>

## Features
- 🎙️ **Record from any microphone**, with a level meter and a clipping warning.
- 🤖 **AI noise removal** with a choice of engine:
  - **MossFormer2 48k** (ClearerVoice-Studio): the strongest option, and the voice stays natural.
  - **DeepFilterNet3**: very fast.
  - A strength slider keeps the voice from sounding muffled.
- 🏠 **Room-echo removal** using WPE.
- 🎚️ **Adobe Premiere preset import (`.prfpset`)**:
  - Reads 20+ effects, including DeEsser, Compressor, Parametric EQ, Graphic EQ, Bass, Treble and DeHummer.
  - Shows a report after each import that marks every effect as exact, approximate or skipped.
- 🎛️ **Parametric EQ panel**:
  - Drag the points with the mouse and the curve updates as you go.
  - Hear the change live while you edit, with a spectrum analyser behind the curve.
  - A/B compare the sound with and without the EQ.
- 🔊 **Loudness**: keeps the original level by default, or normalises to a target such as -14 LUFS. A peak limiter is always on.
- 📁 **Opens almost any file**: wav, mp3, aac, m4a, flac, ogg, opus, and video files (mp4, mov, mkv). **Exports** to wav, flac, mp3 or m4a.
- ✨ **Enhancement is optional**: record clean takes now and enhance them later with one click.
- 🔌 **VST3 plugin support**.

## Install
1. Download `AboHatemVoice-Setup-x.x.x.exe` from [Releases](../../releases/latest).
2. Run it. Setup downloads the AI engine one time (about 3 GB).
3. Open **Abo Hatem Voice** from the Start menu or your desktop.

Requirements: Windows 10/11 64-bit and about 6 GB of free disk space. It runs on the CPU, and an NVIDIA RTX card makes it much faster.

> Windows SmartScreen may warn you because the app is new and unsigned. Click **More info**, then **Run anyway**. All of the source code is here for you to check.

## Run from source
```bat
git clone https://github.com/Abo7atem/AboHatemVoice
cd AboHatemVoice
install.bat
start.bat
```

Pushing a `v*` tag builds the installer and publishes it to Releases (see [`.github/workflows/release.yml`](.github/workflows/release.yml)).

## Credits
- [ClearerVoice-Studio](https://github.com/modelscope/ClearerVoice-Studio)
- [DeepFilterNet](https://github.com/Rikorose/DeepFilterNet)
- [nara_wpe](https://github.com/fgnt/nara_wpe)
- [pedalboard](https://github.com/spotify/pedalboard)
- [pyloudnorm](https://github.com/csteinmetz1/pyloudnorm)
- [uv](https://github.com/astral-sh/uv)
- [Inno Setup](https://jrsoftware.org/isinfo.php)

## License
[GPL-3.0](LICENSE)

<img src="assets/syrian-made.png" height="60" alt="Syrian Made">

Made in Syria by **Abo Hatem TechZone**: [YouTube](https://www.youtube.com/@bo_7atemm) • [X](https://x.com/abo_7atemm)
