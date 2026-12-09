# User guide · Guida Monitor

<sub><a href="GUIDA.md">Italiano</a> · <b>English</b> · <a href="README.en.md">← back to README</a></sub>

> The program is available in English and Italian: choose the language in the first step of the setup wizard or in **Settings → Language**.

- [1. How it connects](#1-how-it-connects)
- [2. The main screen](#2-the-main-screen)
- [3. Reading the numbers: RMS, drifts, grade](#3-reading-the-numbers-rms-drifts-grade)
- [4. Voice alerts](#4-voice-alerts)
- [5. Dew warning](#5-dew-warning)
- [6. Target and meridian flip](#6-target-and-meridian-flip)
- [7. Top bar buttons](#7-top-bar-buttons)
- [8. The end-of-night report](#8-the-end-of-night-report)
- [9. Settings](#9-settings)
- [10. Files created by the program](#10-files-created-by-the-program)
- [11. Simulator and reports from ASIAIR logs](#11-simulator-and-reports-from-asiair-logs)
- [Troubleshooting](#troubleshooting)
- [FAQ](#faq)

---

## 1. How it connects

Guida Monitor listens to the messages the ASIAIR sends to the phone app over the local network:

- **port 4400**: guiding (frames, corrections, dither, calibration, star lost);
- **port 4700**: camera and Autorun (exposures, autofocus, meridian flip, temperatures).

The program **only reads**: it sends no commands to the ASIAIR, does not move the mount and changes nothing in the app. You can keep using the ASIAIR app on your phone at the same time.

PC and ASIAIR must be on the same network:

- **the ASIAIR's own Wi-Fi** (access point mode): the IP is usually `10.0.0.1`;
- **your home network** (station mode): find the IP in the ASIAIR app, in the Wi-Fi settings, or in your router.

The two dots at the top left, *Guiding* and *Camera*, turn green when both connections are up. If the network drops, the program reconnects by itself.

## 2. The main screen

| Panel | What it shows |
|---|---|
| **RMS gauge** | Total RMS over the last 50 guide frames. The arc changes colour as you approach the threshold. Below it: guiding state (guiding, dither, settling, autofocus, flip, calibrating, stopped). |
| **RA / DEC / Alert threshold** | Separate RA and DEC RMS, and your alert threshold. |
| **Live guiding** | RA (blue) and DEC (pink) graph in arcseconds, with the corrections sent to the mount (bars) and dithers (purple lines). 2, 5, 15 or 30 minute window; the scale adapts by itself. |
| **Mount** | 3D model following the pointing: pier side, hour angle, declination, altitude and azimuth. Live corrections appear above the tube (e.g. `← W 48ms ↑ N 22ms`). Drag it to rotate. |
| **Target** | Target search and meridian, flip and altitude info (see [§6](#6-target-and-meridian-flip)). |
| **Image** | Reference image of the target (DSS2 colour, from the internet) with your camera's field of view drawn on it. |
| **History** | Every event of the night: dithers, autofocus, flips, alerts, star lost, calibrations. |
| **ASIAIR and camera** | Wi-Fi signal, cooler power, ASIAIR and sensor temperature, exposure progress. |

## 3. Reading the numbers: RMS, drifts, grade

**RMS** is the standard deviation of the guide star's offsets, in arcseconds: the lower, the more precise the guiding. It is computed over the **last 50 frames**, like the ASIAIR app, **excluding** frames during dither, settling, autofocus, flip and calibration, which don't reflect normal guiding.

As a rule of thumb, guiding is fine while the total RMS stays **below about half your imaging scale**, i.e. the arcseconds per pixel of your main camera. You can see the scale in the settings, under *Camera and focal length*.

**DEC drifts**. Slow declination drifts: the star creeps to one side for tens of seconds and then comes back. They barely show in the RMS, but they elongate stars in long subs. The program computes the **30-second DEC average** and flags a drift when it goes beyond **±0.5"**. They are usually caused by mechanical backlash in declination and often improve with a slight DEC imbalance.

**Guiding grade** in the report, based on the night's total RMS:

| Grade | Total RMS |
|---|---|
| Excellent | below 0.70" |
| Good | below 1.00" |
| Fair | below your threshold |
| Needs work | above your threshold |

## 4. Voice alerts

Alerts are spoken in the program's language (Italian or English).

| Alert | When |
|---|---|
| *"Warning, guiding at 1 point 4"* | RMS stays above the threshold for the confirmation time (default 20 s). Repeated every 60 s until it recovers, then *"Guiding back to normal"*. |
| *"Warning, guide star lost for N seconds"* (siren) | The star doesn't come back within the set time. Before an autofocus the wait gets longer automatically, because the star briefly disappears there. |
| *"Warning, guiding stopped for N minutes"* | No guide frames for longer than set (not during calibration, autofocus or flip). |
| *"Meridian flip in N minutes"* / *"It's time for the meridian flip"* | Worked out from the target you searched and the flip settings. |
| *"Flip complete, monitoring resumed"* | When guiding restarts on the other side. |
| *"Autofocus running, alerts paused"* | At the start and end of every autofocus. |
| *"Warning, calibration failed"* | If the ASIAIR calibration fails. After a successful one, the program also estimates the **declination backlash**. |
| *"The guide star is getting fainter, check for dew on the objective"* | See [§5](#5-dew-warning). |

**Alerts pause automatically** during dither and settling, autofocus, meridian flip, calibration, and the minute after every restart, so you don't get woken up for nothing.

The *Pause* button pauses all alerts until you press it again.

## 5. Dew warning

When dew forms on the objective, the guide star dims slowly and steadily. The program:

1. records the guide star brightness during the **first 10 minutes** of each guiding stretch (that's 100%);
2. every **15 minutes** compares the recent brightness with the starting value;
3. if it is below **70%** for **two checks in a row**, it warns you.

Threshold and interval can be changed in **Settings → *Dew warning***, where you can also switch it off. Thin clouds or haze also dim the star: the alert tells you to *check*; a look at the objective or the last frame confirms it.

## 6. Target and meridian flip

Type the target you're imaging into the *Target* box: a name (M33, NGC 7000, IC 1396…) or coordinates like `01 33 50.9 +30 39 36`. Name search needs the internet; coordinates work offline. The program works out:

- the **meridian transit** time and how long until the **flip** (transit + the minutes you set);
- current **altitude** and the hours the target stays above your **minimum altitude**;
- the **reference image** with your camera's field.

The *Meridian Flip* button in the top bar is for manual flips: it pauses alerts until guiding restarts. With Autorun the program detects the flip by itself.

## 7. Top bar buttons

| Button | What it does |
|---|---|
| *Meridian Flip* | Manual flip mode: alerts paused until guiding restarts. |
| *Pause* | Pause or resume all alerts. |
| *New version* | Only appears when a newer version is on GitHub: opens the download page. |
| *End session* | Stops monitoring, creates the night's report, opens it in the browser and closes the program. |
| 📊 Report | Creates the report up to now, without stopping anything. |
| 🌙 Night mode | Whole interface in red, to keep your dark adaptation. |
| ⚙ Settings | See [§9](#9-settings). |

*Closing the window with the X doesn't stop the program*: it stays in the notification area, next to the clock, and voice alerts continue. Click the icon to reopen the window; right-click it for *End session and create the report*. If you can't see the icon, press the `^` arrow near the clock.

## 8. The end-of-night report

The report is an HTML page saved in `sessioni\`; it opens in any browser and can be shared. It contains:

- **summary**: grade, total/RA/DEC RMS, percentage of time above threshold, number of drifts, dithers and frames;
- **the night**: RMS graph of the whole session with periods above threshold in red, the 30 s DEC average with the drifts, dithers, autofocus runs and pauses;
- **guide star brightness**, with the dew threshold line and the point where the alert fired;
- **the mount during the night**: animated replay at ×600, ×1800, ×5400 speed. Click the graph to jump to that time;
- **guiding stretches**: each stretch between interruptions, with duration, side and RMS;
- **events** and **DEC drifts** with times: these are the subs to check;
- **comparison with other nights**, to see whether a change to balance or mount really helped.

## 9. Settings

| Setting | Default | Notes |
|---|---|---|
| *Language* | Italian | Italian or English: interface, voice alerts and report. |
| *Alert me above* | 1.00" | The single alert threshold, on total RMS. |
| *Voice / Volume* | on / 100% | *Test the voice* also tells you which speech engine is in use. |
| *Dew warning* | on, 70%, 15 min | See [§5](#5-dew-warning). |
| *Camera and focal length* | ASI585MC, 700 mm | 12 ZWO cameras built in, or *Other camera*. Use the **effective focal length**, with reducer or flattener. |
| *Mount / Tube* | Sky-Watcher / refractor | Only for the 3D drawing. |
| ***Advanced*** → *Confirm* | 20 s | Time above threshold before alerting. |
| *Repeat* | 60 s | How often to repeat the alert. |
| *Flip after meridian* | 5 min | As set in the ASIAIR Autorun. |
| *Flip alert* | 5 min before | |
| *Minimum altitude* | 30° | For the target's usable hours. |
| *Guiding stopped: alert* | 5 min | |
| *Star lost: alert after* | 30 s | |
| Latitude / Longitude / IP | | Same as in the setup wizard. |

## 10. Files created by the program

Everything stays on your PC, in the program folder:

| File | Contents |
|---|---|
| `impostazioni.json` | Your settings (IP, location, thresholds…). |
| `sessioni\sessione_YYYYMMDD_HHMMSS.csv` | Every guide frame of the night, `;`-separated. |
| `sessioni\report_YYYYMMDD_HHMMSS.html` | The night's report. |
| `sessioni\riassunti.json` | One summary per night, used to compare nights. |
| `eventi_4700.txt` | Camera events not yet recognised, useful to improve the program. |

No data is sent anywhere. The only internet requests are the reference image (CDS Strasbourg hips2fits service), target name search (CDS Sesame service) and the update check on GitHub.

## 11. Simulator and reports from ASIAIR logs

**Simulator.** Double-click `Prova con il simulatore.bat` (or `GuidaMonitor.exe --sim`, or from source double-click `simulatore.py`) starts a fake ASIAIR on the PC, with guiding, dithers, autofocus and some DEC drifts. Useful for trying the program in daylight.

**Report from ASIAIR logs.** If the program wasn't running one night, you can create the report from the ASIAIR guide log (`PHD2_GuideLog_*.txt`, downloadable from the app):

```bat
python log_report.py PHD2_GuideLog_2026-12-01_183600.txt "Bubble (NGC 7635)"
```

> [!TIP]
> The ASIAIR only writes the complete log if you stop Autorun normally. If you cut the power, the last part of the night may be missing.

## Troubleshooting

<details>
<summary><b>Windows says "Windows protected your PC" and won't open it</b></summary>

That's SmartScreen: the program is not digitally signed. Click **More info**, then **Run anyway**. It only happens the first time.
</details>

<details>
<summary><b>The Guida and Camera dots stay red</b></summary>

- Check the IP in Settings, or with *Run the setup wizard again → Test the connection*.
- PC and ASIAIR must be on the same network. If the PC is on a different one (e.g. home Wi-Fi while the ASIAIR is in access point mode), they can't see each other.
- The first time, Windows may ask for **firewall** permission: allow access on private networks.
- The ASIAIR must be on and fully started.
</details>

<details>
<summary><b>I only hear beeps, no voice</b></summary>

Press **Settings → *Test the voice*** and read the line in the history:

- *"Windows voice active"*: check the PC volume and the *Volume* slider in the settings;
- *"missing library"*: only happens when building from source without `pywin32`. Run `python -m pip install -r requirements.txt` and rebuild with `build.bat`.

Alerts use the Windows voice for the program's language. If it's missing (e.g. the program in English on an Italian Windows), the history says so: add the voice in **Windows Settings → Time & language → Speech → Add voices**.
</details>

<details>
<summary><b>The reference image doesn't show, or name search finds nothing</b></summary>

Both need the internet. With coordinates (e.g. `01 33 50.9 +30 39 36`) the search works offline too.
</details>

<details>
<summary><b>The meridian flip is announced at the wrong time</b></summary>

Check latitude and longitude (north and east are positive) and that *Flip after meridian* matches your ASIAIR Autorun setting. Also make sure the searched target is the one you're imaging.
</details>

<details>
<summary><b>I get the dew warning but the objective is clean</b></summary>

Haze, thin clouds or a target sinking towards the horizon also dim the guide star. Lower the threshold (e.g. 60%) or lengthen the interval in **Settings → *Dew warning***.
</details>

## FAQ

**Does it work with ASIAIR Plus, Mini or Pro?**
It should: they use the same communication. So far, though, it has only been tested with the ASIAIR built into an Air camera. If you try it, let me know.

**Does it slow down the ASIAIR or the imaging?**
No. It only reads messages the ASIAIR already sends to the app, and downloads no images from the ASIAIR, so the Wi-Fi stays free.

**Can I use the ASIAIR app on my phone at the same time?**
Yes.

**Does it work with PHD2 on a PC, NINA or other software?**
No, only with the ASIAIR.

**Mac or Linux?**
Windows only for now. The code is Python and the core would run elsewhere, but voice, window and exe are built for Windows.

**Does my data stay on my PC?**
Yes, all of it. See [§10](#10-files-created-by-the-program).

**How do I update?**
When a new version is out, a green *New version* button appears at the top. Download the zip and replace the exe: `impostazioni.json` and `sessioni\` are kept.
