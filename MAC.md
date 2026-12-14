# Guida Monitor for macOS

Open [Red Snake Observatory Monitor](http://127.0.0.1:8765/) or double-click **Guida Monitor** in your user Applications folder. This fork uses Dario Pastore’s guiding calculations, ASIAIR event handling, mount model and reports. The Mac service and dashboard run independently from the original Windows application.

## Your first night

1. Connect your Mac to the ASIAIR network. In the ASIAIR app, find the local IPv4 address under Wi-Fi settings. Enter it and select **Start monitoring**. If macOS prompts for Local Network access for Python, allow it. Once saved, the address is filled in automatically.
2. Check **Guider connected** and **Camera connected**. **Waiting for guiding** is expected until ASIAIR starts sending guide frames. A connection to the imager service does not guarantee that a physical camera or mount is connected.
3. Choose **Test voice**. Sound comes from your Mac’s selected output. Check its volume and mute state. Use the sliders button in the top right to adjust spoken volume, the RMS threshold, timing, dew checks and idle sleep prevention. The app leaves your system volume unchanged.
4. For an advance meridian flip warning, enter your site latitude and longitude in **Settings**. North and east are positive. Match the flip delay to your ASIAIR plan. After slewing and centering, choose **Use current pointing**. Clear and set the forecast again if you change targets. This estimate depends on site, pointing and delay. Pier-side monitoring works independently when your mount reports its side.
5. Close the tab or quit the browser. Stay logged in and leave the Mac powered with the lid open. The display may sleep. **Keep Mac awake** uses an idle-sleep assertion for the active session. It cannot override forced sleep, lid closure, shutdown or lost power.
6. Return to the dashboard and choose **End session** to stop monitoring, release idle sleep prevention and save the report. **Save report** updates the same report while monitoring continues. View up to 100 recent sessions in **Reports**.

## Try the simulator

Choose **Try simulator** and then **Start Autorun**. The 88-second example takes two four-second exposures each through L, OIII, Ha and SII. L starts quietly. At each change, the Mac announces the new filter, then the start and end of autofocus. Watch the countdown in **Current run**. The completed frame count holds steady while exposures are paused.

Between each pair of exposures the guider dithers for two seconds and settles for two seconds. At filter changes, this happens after autofocus. The seven dithers appear as dashed amber lines on the guiding chart and as entries in the event log. They are silent. The RMS calculation excludes samples taken during dithering and settling.

After the fourth frame, the Mac announces a meridian flip. Watch the **Mount** card as the telescope switches pier sides. Guiding settles before the change to Ha. The estimated finish includes these pauses. After frame eight you’ll hear “Autorun complete.” The simulator uses a shortened flip and settling period and never sends commands to the equipment.

**Stop Autorun** ends the sample early without a completion alert. Use **Run again** to repeat it. The timer continues with the browser closed. **Pause alerts** silences speech while progress continues.

Between runs, choose a filter and click **Change filter** to hear its announcement. **Complete Autorun** plays the completion alert immediately and shows a finished example. **Autofocus** and **Change pier side** are also available.

The simulator uses the same voice, volume and pause settings as live monitoring. It keeps its own reports and never automatically resumes. End it before starting a live session.

## Current run

The **Current run** panel appears when the ASIAIR sends capture events. It shows the target, frame type, gain, filter, completed frames, current group and exposure countdown. The monitor reads filter labels from camera events or a recognized filter tag in the saved image filename. O, S and H appear as OIII, SII and Ha. L, R, G and B keep their labels. With only a wheel position available, the name can take until the first image saves to appear. A run can be active while the guider is looping. Guiding alerts and the guiding graph still depend on guide frames.

**Est. finish** is a local time for the entire run. The estimate uses the current exposure length for all remaining frames and the median of up to seven recent gaps between consecutive exposures. It updates as the pace changes. Future pauses, filter changes, autofocus, meridian flips and different exposure lengths can change the finish time. Paused, finished or stalled runs have no estimate.

The countdown uses the exposure start and duration. Only camera events advance the completed count. **Sequence** means the device has not yet identified the capture mode. A new connection during an exposure may have to wait for the next frame. During a quick Mac service restart the panel can resume an unexpired exposure from the same device, marked **Estimated** until fresh camera data arrives. A camera disconnect clears progress. The panel is read-only.

## Focuser position and active filter

The card above **Guiding** stays visible between exposures. Focuser position is in motor steps. It shows the most recent measured position during a move or autofocus, then the final focus result when available. The filter shows **Changing** while the wheel turns. Slot numbers start at 1.

In **Settings → Filter wheel**, enter one letter per slot in order. For example, `LRGBSHO` assigns SII, Ha and OIII to slots 5, 6 and 7. Leave the field blank to use the wheel's reported names or labels learned from captures.

Some ASIAIR versions send readings only when equipment changes. To fill in the initial values, open ASIAIR on this Mac, connect it to the same device as the monitor and show the **Focuser** panel on its imaging screen. Keep the wheel label visible in the toolbar. The reader cannot verify the device address from these labels.

When the live camera feed connects or reconnects, the Mac service runs **Red Snake Reader** once in the background. It reads the two labels from one ASIAIR window and exits. The browser can be closed. The reader never clicks controls, takes screenshots or launches ASIAIR. The simulator skips it.

If macOS needs permission, select **Read ASIAIR**, then enable **Red Snake Reader** in **System Settings → Privacy & Security → Accessibility**. Select **Read ASIAIR** again to fill in missing values without restarting the session. A new build of the reader may require fresh permission. You can revoke it in the same settings and still receive equipment updates.

**ASIAIR app** marks an automatic reading. **Reported** marks a direct update from the equipment. Use the pencil to enter a missing value or correct an app reading manually. **Recorded** marks a manual entry. Device readings take precedence. Initial readings are silent, and a camera disconnect clears both values.

## Pointing and Moon angle

The **Mount** card follows the telescope. Drag to rotate the view, or use the expand button for a closer look. **Reset view** only changes the viewing angle. Pick the equipment in **Settings → Mount preview**. Options include the William Optics CAT 91 WIFD in three finishes, Pier Mount 90 and ZWO AM5 with an optional single black 5 kg counterweight centered on the bar. The model is illustrative and cannot predict clearance.

The dashboard uses current right ascension, declination and local sidereal time with your saved latitude or the latitude reported by the mount. If unavailable, it falls back to horizontal coordinates. At +90° declination it shows the north celestial pole with the counterweight down. Rotation about the polar axis is indeterminate at the pole. The site reported by the device does not change your saved preferences.

**Moon lit** is the illuminated percentage. **Moon angle** is the estimated angular distance from the telescope’s current pointing to the center of the Moon, from 0° to 180°. It is calculated locally, including parallax at sea level and ignoring atmospheric refraction. It works without a flip forecast. A dash means the monitor lacks fresh pointing or site data. If the device only provides altitude and azimuth, enter your site in Settings.

## What is announced

- **Filter changes.** The first filter seen after connecting is silent. When the filter changes, the Mac speaks its name, such as “Filter changed to hydrogen alpha.” OIII and SII are spoken as “oxygen three” and “sulfur two.” L, R, G and B are spoken as luminance, red, green and blue. If only the wheel movement is known, the monitor waits about three seconds for a name, then says “Filter changed” once.
- **Autorun completion.** The Mac says “Autorun complete” once when ASIAIR confirms the end of the entire Autorun. Individual exposures, intermediate filter groups, the estimated finish time, pauses and cancellations stay silent. Both announcements work with the browser closed and follow the voice and pause settings.
- Autofocus begins, finishes, fails or loses its completion signal.
- A predicted meridian flip approaches or comes due when a forecast is set. A reported pier-side change is announced as a possible flip or slew. The monitor looks for 30 seconds of continuous guiding samples before announcing recovery. **Mute for flip** pauses guiding alarms for a manually managed flip. It sends no commands to the mount.
- Guiding error above the configured RMS threshold, star loss, interrupted guiding, potential dew, and connection loss or recovery. With no exposure in progress the lost-star timeout is at least 150 seconds. The stopped-guiding alarm arms after the first guide frame.
- The app warns if a stream never delivers data for 75 seconds or an established stream goes offline for a minute. It retries until you end the session. **Pause alerts** silences announcements while data collection continues. Ending a plan in ASIAIR does not end the monitor session.

## Installation and service controls

Requires macOS and Python 3.9 or newer. No pip install is necessary. The installer uses Apple's Command Line Tools to build and locally sign the optional ASIAIR reader. If the tools are missing, the monitor still installs with manual entry and direct equipment updates. Run `xcode-select --install` and reinstall to add the reader.

From this checkout, double-click **Install Guida Monitor.command**, or use the commands below in Terminal. Installing again updates the service and can split an active session into two reports. End the session before upgrading when practical.

~~~sh
python3 -B mac_install.py install
python3 -B mac_install.py status
python3 -B mac_install.py stop
python3 -B mac_install.py start
python3 -B mac_install.py uninstall
~~~

The agent runs under your login account. A previously active live session starts a fresh session after a service restart or subsequent login. End the session explicitly if you want to stay idle. **Stop** unloads the agent until you start it again or log in. Uninstall removes the agent, service and shortcut and keeps your reports, configuration and logs.

- The LaunchAgent is stored at ~/Library/LaunchAgents/local.guida.monitor.plist.
- Settings, guide CSV files and HTML reports are under ~/Library/Application Support/Guida Monitor/data. The logs folder alongside data contains stdout.log and stderr.log.
- The dashboard listens only on 127.0.0.1. Use it from this Mac. It has no shared network login. Do not expose or forward port 8765 publicly. The monitor reads guiding state, mount location, equatorial and horizontal coordinates and pier side on port 4400. On port 4700 it receives imager events, checks the connection every eight seconds and requests focuser and wheel readings. It repeats only the position queries that receive a response. It never moves the mount or changes ASIAIR settings.
- If the feeds stay disconnected, check the device IP, Wi-Fi and **System Settings → Privacy & Security → Local Network → Python**. The exact name depends on your Python installation. Firmware and hardware affect which telemetry is available.

## Development

Run the tests with the following command. The tests use simulated feeds and no audible playback.

~~~sh
python3 -B -m unittest discover -s tests -v
~~~

For an isolated browser test, run the command below and open [the test dashboard](http://127.0.0.1:18765/). Select **Try simulator**. Test speech is rendered into temporary audio files. Stop with Control-C.

~~~sh
scratch="$(mktemp -d)"
python3 -B webmonitor.py --port 18765 --data-dir "$scratch/data" --capture-dir "$scratch/audio"
~~~

The Mac dashboard is in English. The Windows UI, its Italian and English documentation, and the MIT license remain in this fork. This is an independent adaptation with no affiliation to ZWO.
