> **macOS web edition** · [Install and use Guida Monitor on a Mac](MAC.md) · [Open local dashboard](http://127.0.0.1:8765/)
>
> This fork adds background monitoring and Mac voice alerts. The original Windows instructions follow below.

<p align="center">
  <img src="docs/img/banner-en.png" alt="Guida Monitor" width="100%">
</p>

<p align="center">
  <a href="../../releases/latest"><img src="https://img.shields.io/github/v/release/dariop96/guida-monitor?include_prereleases&label=version&color=22d3ee" alt="Version"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows&logoColor=white" alt="Windows 10 | 11">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/status-beta-ff5d8f" alt="Beta">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-8b7bff" alt="MIT license"></a>
</p>

<p align="center">
  <a href="README.md">Italiano</a> · <b>English</b>
</p>

---

**Guida Monitor** is a Windows program that connects to your **ASIAIR** over Wi-Fi and follows your guiding in real time during astrophotography sessions. It warns you out loud when something goes wrong, notices dew forming on the optics, knows when the meridian flip is due, and at the end of the night produces a report of everything that happened.

I wrote it to understand what my mount was really doing during the night. The numbers showed that guiding which looked excellent still had slow declination drifts, and everything else grew from there.

> [!NOTE]
> This is a **beta release**. It works and is used every clear night, but so far it has been tested on one setup only. If something doesn't work, please [open an issue](../../issues): it helps a lot.

## Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Download and install](#download-and-install)
- [First start](#first-start)
- [Requirements](#requirements)
- [Build from source](#build-from-source)
- [Full user guide](GUIDE.md)
- [FAQ](GUIDE.md#faq)
- [License](#license)

## Features

### Live guiding
- **Total, RA and DEC RMS** over the last 50 frames, computed the same way as the ASIAIR app, with a gauge that changes colour as you approach the threshold.
- **Guiding graph** over 2, 5, 15 or 30 minutes, showing RA/DEC corrections and dithers.
- **Live corrections** on the 3D mount: direction and length of each pulse (E/W, N/S).

### Voice alerts
- RMS above threshold, guide star lost, guiding stopped for too long, meridian flip coming, possible dew.
- **No false alarms**: alerts pause automatically during dither, settling, autofocus, meridian flip and calibration.
- One simple threshold, *"alert me above 1.00""*, with a confirmation delay so a single bad frame is ignored.

### Dew
- Tracks the **guide star brightness** and compares it with the first minutes of guiding. If it keeps dropping, it tells you to check the optics.
- Adjustable threshold and check interval, or switch it off.

### Mount and target
- **3D model** of the mount following the real pointing: pier side, hour angle, declination, altitude and azimuth.
- **Sky-Watcher**, **Celestron** and **ZWO AM3/AM5** mounts, with five tube types: refractor, small refractor, Newtonian, Schmidt-Cassegrain, Ritchey-Chrétien.
- **Target search** (M33, NGC 7000, coordinates…): meridian transit, time to flip, altitude, and a reference image with **your camera's field of view** drawn on it.

### Camera and ASIAIR
- Exposure progress, sensor temperature, cooler power, ASIAIR temperature and Wi-Fi signal.

### End-of-night report
- RMS graph for the whole session, time above threshold and an overall **guiding grade**.
- **Slow DEC drifts** with time and size, so you know which subs to check.
- **Guide star brightness** graph, to see when dew arrived.
- **Night replay** with the animated mount, and **comparison with previous nights**.

### Also
- **Red night mode** to keep your dark adaptation.
- **English and Italian**: interface, voice alerts and report.
- **Setup wizard** on first start, with skippable steps.
- Built-in **simulator** to try it in daylight, without a telescope.
- Notice when a **new version** is out (it never downloads or installs anything by itself).

## Screenshots

<p align="center">
  <img src="docs/img/main-en.png" alt="Main screen" width="100%">
  <br><sub>Main screen: RMS, guiding graph with a DEC drift, 3D mount with live corrections</sub>
</p>

<table>
  <tr>
    <td width="50%"><img src="docs/img/report-en.png" alt="End-of-night report"><br><sub>End-of-night report (real 5-hour session on M33)</sub></td>
    <td width="50%"><img src="docs/img/red-night-en.png" alt="Red night mode"><br><sub>Red night mode</sub></td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/img/wizard-telescope-en.png" alt="Setup wizard"><br><sub>Setup wizard: every step after the language can be skipped</sub></td>
    <td width="50%"><img src="docs/img/montature-tubi.png" alt="Mounts and tubes"><br><sub>Mounts and tubes available for the 3D model</sub></td>
  </tr>
</table>

## Download and install

1. Go to **[Releases](../../releases)** and download `GuidaMonitor-<version>.zip`.
2. Extract it to a folder, for example `Documents\GuidaMonitor`.
3. Run `GuidaMonitor.exe`.

No Python or anything else to install: everything is inside the exe.

> [!IMPORTANT]
> **Windows SmartScreen warning.** On first start Windows may show *"Windows protected your PC"*, because the program is not digitally signed (a certificate costs several hundred euros a year). Click **More info**, then **Run anyway**. All the code is here if you want to check it or build it yourself.

> [!TIP]
> The program creates `impostazioni.json` (settings) and a `sessioni\` folder (nightly data and reports) next to itself. Put it in a folder you can write to, not in `Program Files`.

## First start

On first start a six-step **setup wizard** opens:

1. language (English or Italian) and welcome
2. mount
3. telescope
4. camera and focal length
5. location (latitude and longitude)
6. ASIAIR IP address, with a button to test the connection

Every step after the first can be **skipped** and changed later. You can run the wizard again at any time from **Settings → Run the setup wizard again**.

Just want to look around? Double-click **`Prova con il simulatore.bat`** (it's in the zip next to the exe): it runs against a simulated ASIAIR with fake guiding data.

## Requirements

| | |
|---|---|
| **System** | Windows 10 or 11 (64-bit) with Microsoft Edge (preinstalled) |
| **ASIAIR** | ASIAIR, or a ZWO "Air" camera with built-in ASIAIR |
| **Network** | PC and ASIAIR on the same network: the ASIAIR's own Wi-Fi or your home network |
| **Language** | English or Italian: interface, voice alerts and report |
| **Voice** | Windows speech synthesis, in the program's language |
| **Internet** | Optional: for searching targets by name, the reference image and the update check |

**Tested with:** ASI585MC Air (built-in ASIAIR) · Sky-Watcher HEQ5 Pro · Askar 103APO · OAG guiding with ASI220MM Air. If you try it on a different setup, let me know in the [issues](https://github.com/dariop96/guida-monitor/issues) or [discussions](https://github.com/dariop96/guida-monitor/discussions).

## Build from source

```bat
git clone https://github.com/dariop96/guida-monitor.git
cd guida-monitor
python -m pip install -r requirements.txt
python app.py --sim        & rem try it with the simulator (or double-click simulatore.py)
build.bat                  & rem builds dist\GuidaMonitor.exe
```

`build.bat` first checks that every library is installed and tells you which one is missing.

## How it works

Guida Monitor **reads** the same messages the ASIAIR sends to the phone app (local network ports 4400 and 4700). It does not modify the firmware, does not touch the ASIAIR app and does not command the mount: it only listens and does the maths. The interface is a local web page, opened in an Edge window and served by the program itself on `127.0.0.1`.

## Contributing

Reports, ideas and requests are welcome in the [issues](../../issues). If you hit a problem, please attach the night's `sessioni\sessione_*.csv` file and the history line that looks wrong.

## License

Released under the **MIT** license: see [LICENSE](LICENSE).

Independent, unofficial project, **not affiliated with ZWO**. ASIAIR is a trademark of its respective owner. The software is provided as is, without warranty: use it at your own risk.

<p align="center"><sub>Built in Python by <b>Dario Pastore</b></sub></p>
