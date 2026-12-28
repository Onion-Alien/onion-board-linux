# Linux port: how complete it is

One number for "how far is the Linux port from launch", worked out the same way
every time so it moves at a steady pace instead of by feel.

Each row below is one piece of work, weighted by how big it is (1 = small check,
6 = a whole subsystem). Status is `done` (full weight), `half` (started, works in
part, or works but not yet checked where it matters) or `open` (nothing). The
estimate is the weighted share that's done:

```
python tools/linux_progress.py              # prints the estimate and what's left
python tools/linux_progress.py --log "what changed"   # also adds a History line
```

**After every finished task**: change the status of the row(s) it moved (add a row
if the task found new work, with an honest weight), run the script with `--log`,
and put the new number in the commit message or report as "Estimate: N% (was M%)".
Don't raise a weight on something already done or drop one that's left to make
the number move: new work found means the number can go down, and that's fine.

## Items

| Id | Item | Weight | Status |
|---|---|---|---|
| hotkeys-x11 | Global hotkeys on X11 / XWayland (grabs, key-up, hold-to-play) | 4 | done |
| hotkeys-kde | Wayland hotkeys via the portal on KDE Plasma | 3 | half |
| hotkeys-gnome | Wayland hotkeys via the portal on GNOME 48+ (Fedora 44 Workstation, GNOME 50, from source: the app id GNOME takes, its dialog, F9 held / let go with the app, a terminal and an X11 window in front) | 2 | half |
| hotkeys-xwayland | Hotkeys on a normal Wayland login (DISPLAY set too): the portal, not X11 grabs that see no keys there (GNOME 50: F9 never reached them); Wayland with no portal falls back to X11 grabs and says they only work with an X11 window in front | 2 | half |
| hotkeys-other | Wayland with no GlobalShortcuts portal (Sway / wlroots, GNOME before 48): a clear message on what to do (Fedora 44 Sway from source: the status line and Settings → Hotkeys say keys only work with an X11 window in front and point at the remote control; F9 played and let go with an X11 window in front, nothing with a Wayland one; Hyprland's portal not checked, no live ISO) | 2 | done |
| audio-core | Audio devices and streams on PipeWire and PulseAudio (pulse / pipewire device, unplug watchdog) | 6 | half |
| audio-fedora | Stock Fedora sound (no "pulse" device, 40 ms floor) | 2 | half |
| dropouts | No drop-outs at "low" with the whole app running | 4 | half |
| cable | Virtual cable made by the app (pactl, made at every login) | 3 | half |
| cable-guide | Setup guide's "Make the virtual cable" clicked through on Fedora (CI AppImage 62a2b4e, fresh profile: *Use the virtual cable instead* made it in one click, the sink + source + drop-in there, a pad clicked reached the cable's far end at peak 0.71, the cable kept after a restart) | 1 | half |
| setup-guide | Setup guide and every page checked on a real desktop | 2 | half |
| apps-tab | Apps tab and instant replay (PipeWire) | 2 | half |
| midi | MIDI pads (ALSA raw MIDI) | 1 | done |
| autostart | Start at login (XDG autostart) | 1 | done |
| single-copy | One copy at a time (flock lock) | 1 | done |
| data-trash | Data folder and removed sounds to the Trash | 1 | done |
| net-tor | Proxy relay and Tor | 2 | done |
| tts | Text-to-speech (eSpeak NG) and the Voice tab's languages | 2 | done |
| voice-fedora | Voice tab on Fedora (Female voice, Hear my voice, delay label) | 1 | half |
| custom-voices | Custom voices (Piper for Linux) | 1 | done |
| addons | Add-ons (live voice environment, notices) | 2 | half |
| ai-voices | AI voices add-on installed and run on a real Linux desktop | 1 | half |
| import | Import from other soundboards (Soundux, EXP, Wine prefixes) | 1 | done |
| overlay-x11 | Overlay screen choice and preview click-through on X11 | 1 | done |
| overlay-wayland | Overlay preview click-through on native Wayland (Fedora 44 Plasma, CI AppImage 62a2b4e: a click on the preview opened the dropdown under it) | 1 | half |
| voice-suggest | Voice engine suggestion from the window in front | 1 | done |
| listeners | Who's listening: the program recording the cable / Onion Board Mic (PipeWire's links; Fedora: stand-in Firefox then Discord switched Voice chat to the browser then Discord shaping, on both routes; a recorder on the raw mic doesn't count) | 2 | half |
| wording | No Windows wording on screen (table + test) | 2 | half |
| packaging | AppImage build (own PortAudio, prune, licences, self-test) | 6 | done |
| appimage-window | The AppImage's window draws on newer distros (the user's C++ runtime, so Mesa loads) | 1 | done |
| dropouts-window | No drop-outs at "low" with the window drawing (Fedora VM, software OpenGL: after the voice-gaps fix the CI AppImage had 6-8 in 3 min while clicking through every tab every 3 s, ~1 in 2 min from source; the 1-5 at every start came from the window's first show holding Python's lock: the outputs now open 0.8 s after the window, 0 in 4 starts from source (was 1-2 each); 3 min clicking every tab every 3 s from source after it: main 3 / mon 1, none at start, 3 of them in one 280 ms stall with no thread holding the lock (the VM); a real PC still to check) | 2 | half |
| voice-gaps | The voice reaches what others hear without gaps on PipeWire (the mic's cushion covers the sound server's quantum; was ~10-40 gaps a minute, window or not) | 1 | half |
| mic-quality | A built-in mic ALSA hands over raw (an ARM64 Linux PC with PipeWire: an offset, a rumble louder than the room, a 50 Hz hum) reaches the cable as clean as it hears: the mic is high-passed at 80 Hz as it comes in, the leveler's noise floor starts at the mic's own hiss (it turned the hum up 10-15 dB), and the mic ring's clock fit no longer takes the sound server's 1024-frame steps for a 1-2 % clock difference (the voice went out that much slow or fast); hum on the cable -34 -> -56 dB, level within ~1 dB of the raw mic; tests/test_linux_micin.py | 2 | done |
| ci-appimage-fedora | Newest CI AppImage tested on Fedora (cable test, hotkeys) | 1 | open |
| certs | HTTPS in a built copy on every distro (Fedora's certificates) | 1 | done |
| self-update | Self-update from an AppImage | 2 | half |
| real-release | A real release: AppImage attached, link works, update from it (v0.10 published 2026-10-23: the AppImage attached, `releases/latest/download/...` works; updating from it isn't possible yet: the self-update reads the Windows repo's releases until launch) | 2 | half |
| tests | Upstream suite + Linux tests green on Linux, 4 workers | 4 | half |
| ci | CI: Linux and Windows workflows green | 2 | half |
| ci-win-abort | Windows CI native abort in test_radio (cause found) | 1 | open |
| pocket | Onion Pocket installs and works on Linux | 1 | half |
| discord | A real Discord call: Linux app's cable → Windows listener | 3 | open |
| usb-headset | Real USB headset unplugged / replugged on PipeWire: a Logitech G733 (USB wireless) passed into the Fedora 44 KDE VM (VirtualBox USB), the app's headphones on it, unplugged mid-sound (VBoxManage usbdetach): "mon device was unplugged" ~2 s later, the app kept running; plugged back: "came back", reopened on it ~5 s later and played again (2026-10-08, AppImage 4fe8a13) | 2 | done |
| distros | Checked on more than one real distro: Fedora 44 (KDE, GNOME, Sway) and Ubuntu 26.04 desktop with the AppImage; Arch not checked (optional) | 2 | half |
| ubuntu-pactl | Stock Ubuntu 26.04 desktop: no pactl there, so the app listed no speakers or mics; the AppImage ships pactl. Checked 2026-10-08 with a CI-style AppImage (linux.yml's appimage job rerun by hand in an Ubuntu 22.04 WSL box: GitHub's Actions budget had run out; ALSA PortAudio, prune + self-test passed) on stock Ubuntu 26.04 (no pactl, curl or espeak-ng): devices listed, Straight into my mic heard on Default at 0.71, kill -9 puts the real mic back, the cable made in one click and a sound through it at 0.71, the pactl watcher gone after kill -9 | 2 | done |
| guide-closed-crash | Found on Ubuntu: the setup guide closed early, then "Put my sounds straight into my mic" on the Setup tab raised "C++ object already deleted" (a crash report): the guide's mic_attached hook outlived it (upstream code, Windows too); fixed, tests/test_setupwizard.py | 1 | done |
| hotkeys-gnome-dialog | Found on Ubuntu 26.04 (GNOME 50): GNOME's "allow these shortcuts?" dialog opened under the app's window (asked ~1 s after start, before the window and guide showed), unseen, so no hotkeys after the first start; now asked 1.5 s after the window is built (portal.may_bind): the dialog on top, Add binds 3 of 3, F9 held plays and stops with the app and a terminal in front | 1 | done |
| kde-app-id | KDE Plasma re-checked with the new app id (io.github.Onion_Alien.OnionBoard) and the delayed bind, from the AppImage (Fedora 44 KDE, 4fe8a13 build): Plasma's dialog on top of the setup guide, OK binds 2 of 2; a restart with F9 added asks for F9 only, 3 of 3, F9 held plays and stops on release | 1 | done |
| cable-button-words | Setup tab's cable card on the cable route said "Install the free virtual cable" (Windows words; Linux makes the cable): reworded to "Make the virtual cable" in linux/wording.py on every refresh (the old one-off rename at start-up also covered the mic route's own button words until the first refresh); tests/test_linux_ui.py + test_linux_wording | 1 | done |
| upstream-merge | Upstream releases merged and kept current | 1 | done |
| launch | Merged back into the public repo, Linux download live | 3 | open |
| upstream-191 | 1.9.1 merged: direct mic hidden, the cable the route, capture and update hooks, Fedora checked | 1 | done |
| upstream-192 | 1.9.2 merged (docs sweep, What's new 1.9.3); README's "On Linux" tells the mic route | 1 | done |
| usage-linux | Usage count on Linux: told apart (/app/linux/<version>, events end in /linux), on unless switched off (no installer box) | 1 | done |
| direct-mic-design | Straight into my mic on Linux: designed (virtual default mic, holder) | 1 | done |
| direct-mic | Straight into my mic on Linux: Onion Board Mic as the default input, fed the send mix | 5 | half |
| direct-mic-safe | The user's own mic back as the default on quit, route change, crash, kill -9 | 2 | half |
| direct-mic-fedora | Direct mic on Fedora: Default hears pads + mic, the meter never the pads, kill -9 safe | 2 | half |
| direct-mic-appimage | Direct mic in the CI AppImage on Fedora: frozen pactl + holder, kill -9 safe, 0 drop-outs on the mic route with the window | 1 | open |
| upstream-263 | 2.6.3 merged: the README's Linux download and *On Linux* answer kept, the hotkey dialog reads Linux keys again | 1 | done |
| upstream-folders | upstream main after 2.6.3 merged (feature folders, the main window's controllers, Settings' pages): the Linux hooks, tests and build scripts follow; found + fixed: the mic route's one click crashed, outputs opened past the sound server, the usage count failed every send, add-ons wanted a Python downloaded for Windows, the hotkey dialog crashed, 13 rewordings matched nothing | 3 | half |
| suite-after-folders | The whole suite green on Linux after the folder merge (4 workers) | 2 | done |
| appimage-after-folders | An AppImage built from the merge (build-linux.sh caught up: translations, voice backgrounds, curl_cffi, QuickJS for YouTube) and run on a real desktop: mic route, cable, hotkeys, an add-on install. Built in an Ubuntu 22.04 build box; on Ubuntu 26.04 (WSL, offscreen) its self-test passes and a fresh start runs clean; a real desktop still to check | 2 | half |
| build-distro | The Ubuntu 22.04 build distro made again: an Ubuntu 22.04 box (as root), the CI appimage job's packages, Python 3.13 from uv, appimagetool | 1 | done |
| upstream-271 | 2.7.1 merged (upstream main after the folders: Sonar, the mic probe, achievements' score); two Windows uninstall tests skipped, the download helper's socket test folder and the radio tour's test with no network; whole suite green in parts | 1 | done |
| upstream-282 | 2.8.2 merged (1093 upstream commits): every module imports, the hooks moved onto the split modules, whole suite run in parts. The rows set back to half or open by this merge worked before it, but their code changed and they haven't been run on a real desktop since | 1 | done |
| ffmpeg-distro | FFmpeg is the distribution's: no download, the bar and Settings say to install it and look again, Updates says who keeps it current, in every language (tests and offscreen only) | 1 | half |
| wording-languages | Non-English screens showed upstream's Windows words (the wording table was English-only): each catalog text the wording changes takes its translation from assets/lang/linux/<code>.json (linux/lang.py), 117 texts in all 32 languages, plus a translation that says Windows where the English doesn't ("Start when I sign in" in ru, uk, pt-BR); tests/test_linux_lang.py; main window, every tab and every Settings page rendered offscreen on Linux in German and Russian, no Windows words left in their texts | 4 | done |
| clean-mic | Clean mic on Linux: RNNoise built and shipped, cuts steady noise in its test (not yet tried with a real mic); Strong (DeepFilterNet) is hidden until its Linux build is wired in | 2 | half |
| appimage-282 | An AppImage built from the 2.8.2 merge and run on a real desktop: mic route, cable, hotkeys, an add-on install, FFmpeg's bar | 2 | half |
| upstream-2120 | 2.12.0 merged (1,209 upstream commits: playback moved into the C++ engine): hooks caught up, whole suite run on x86-64 (Debian, Python 3.13) and the Linux tests on ARM64 (Arch, PipeWire, Python 3.14); found + fixed: miniaudio refused every PulseAudio / PipeWire output whose own format is 24-bit in 32 (many sound cards: no sound at all on them), fades ended 2.6e-08 off zero on ARM64 (fused multiply-adds), the wording layer loaded Qt's widgets with the app, the overlay's patch loaded it with the main window, the cable check never switched its lane on. Open: five new tests xfailed as not looked into, test_radio.py crashed a worker on ARM64 (Qt, an object used after it was deleted), the app run on a real desktop | 2 | half |
| upstream-2130 | 2.13.0 merged and obsolete auto push-to-talk wording removed. The x86-64 AppImage builds on Ubuntu 22.04 and passes its packaged self-test. ARM64 packaging and a real desktop audio and hotkey check are still open for this version. | 2 | half |
| upstream-2151 | 2.15.1+ (main `073f00f7e`: 102 PRs including folder refactors, then 5 commits) merged locally: hooks, Linux tests, CI, build script, and 32 Linux catalogs updated; native libraries built and the full suite run in 8 parts, the x86-64 AppImage built, self-tested and opened on Xvfb. The ARM64 build and a real desktop check are still open. | 2 | half |

## After launch (not counted)

What other Linux soundboards showed us (checked 2026-10-05). These don't block the
launch, so they aren't in the estimate; move one up into *Items* when it's picked up.

- **Where the others stand.** Soundux, the old favourite, is unmaintained (last
  release 2021). The active ones (PipeWire Soundpad, Linux-SoundBoard, OpenWire,
  HonkHonk, Noisitron) each do part of the job: a PipeWire virtual mic and
  hotkeys, plus one of trim, effects or a MyInstants search. None has YouTube
  import, trim, effects, a voice changer and a phone remote together, and none has
  a phone remote at all. The pitch: *the Soundux replacement that does it all*.
- **Flathub, then AUR.** Every maintained Linux soundboard ships a Flatpak, most an
  AUR package too; AppImage-only is harder to find. Flathub needs PipeWire / Pulse
  socket access, the portal for hotkeys, and `pactl` reachable from the sandbox for
  the cable (or the cable made another way).
- **Hotkeys without the portal.** The others fall back to evdev (PipeWire Soundpad:
  reads `/dev/input`, needs the `input` group) or swhkd (Linux-SoundBoard: a heavy
  install). If we add one, keep it opt-in with the group step explained in words.
- **Import from today's boards.** People coming from PipeWire Soundpad or
  Linux-SoundBoard (SQLite library), next to the Soundux import we already have.
- **Onion Pocket on Linux** is the one thing no Linux soundboard has; worth
  finishing the `pocket` row and saying so in the launch post.
- **Loudness per sound.** Linux-SoundBoard evens out sounds by loudness (LUFS) when
  they're added; an upstream idea, not Linux-only.
- **Tray on GNOME** needs the AppIndicator extension; say so if the tray matters
  for closing to tray.

## History

| Date | Estimate | Change |
|---|---|---|
| 2026-10-05 | 80% | last gut rating, before this scorecard |
| 2026-10-05 | 68% | scorecard starts: counts launch, a real release, Discord, GNOME the old rating didn't |
| 2026-10-05 | 69% | CI AppImage passes on Fedora (cable, hold-to-play); found + fixed HTTPS on Fedora (half until the next CI build is checked) |
| 2026-10-05 | 68% | merged upstream 1.8.0 (AI voices, clip editor); add-ons need Python 3.12; new row: AI voices on a real desktop |
| 2026-10-05 | 66% | new row from looking at other Linux soundboards: hotkeys on Wayland desktops with no portal; after-launch ideas listed |
| 2026-10-05 | 67% | HTTPS fix confirmed with the CI AppImage on Fedora 44 (update check works with no setting) |
| 2026-10-05 | 69% | drop-outs at low: cause found (the unplug poll's pactl list stalled every stream every 2-3 s), fixed + measured on WSLg (30 -> 4 underruns); Fedora check left |
| 2026-10-05 | 70% | drop-out fix checked on Fedora 44 with the CI AppImage (0 underruns / stalls at low, no pactl left after a quit or kill -9); Linux CI green again (clip editor test flake fixed); Windows CI red on upstream flaky tests |
| 2026-10-06 | 64% | merged upstream 1.9.1 (direct mic hidden on Linux, the cable stays the route); found + fixed: Update now's .exe update copy, the Apps tab capture's new wait/running API, a start-up crash on slow PCs, an order-dependent gc test; both CIs green, CI AppImage clean on Fedora; new rows for direct mic |
| 2026-10-06 | 65% | Straight into my mic on Linux designed (docs/LINUX-PORT.md): a virtual default mic fed the send mix, a holder shell for crashes; checked on Fedora that PipeWire moves recordings back when it goes |
| 2026-10-06 | 75% | Straight into my mic on Linux built: Onion Board Mic as the default input, fed the send mix, the board recording the real mic; holder shell for crashes; checked on Fedora (voice + pads on Default, kill -9 / SIGTERM safe, no slower than the cable) and WSLg PulseAudio; found + fixed: the control API couldn't listen after a quick restart |
| 2026-10-06 | 76% | merged upstream 1.9.2 (README On Linux tells the mic route); Linux mic tests fixed for CI (no pactl there); usage count tells Linux apart (/app/linux/<version>, events end in /linux); Windows crash hunt workflow for the CI abort |
| 2026-10-06 | 76% | direct mic checked in the CI AppImage on Fedora (kill -9 safe, 0 drop-outs headless and with the window on the mic route; the from-source drop-outs were the source run's) |
| 2026-10-06 | 76% | found + fixed: the AppImage window never drew on Fedora (bundled libstdc++ kept Mesa from loading); half until the next CI AppImage is checked |
| 2026-10-06 | 77% | setup guide clicked through on Fedora (CI AppImage): found + fixed its last page telling Linux users their old mic needs nothing (apps pinned to it don't hear the sounds) and Voicemeeter in 14 texts |
| 2026-10-06 | 78% | Voice tab on Fedora (CI AppImage): Female voice shifts a 300 Hz tone to 408 Hz in what others hear, Hear my voice, the delay label (166 ms) |
| 2026-10-06 | 76% | CI AppImage with the C++ runtime fix draws its window on Fedora; new open row: drop-outs with the window drawing (the VM's ~2/min idle; earlier zero counts had no visible window) |
| 2026-10-06 | 78% | AI voices on Fedora from the CI AppImage: Get, install (python3.14) and a voice heard through Onion Board Mic; found + fixed on the way: the bundle's LD_LIBRARY_PATH broke the system python3's venv, and the build shipped the add-on without its model |
| 2026-10-06 | 79% | voice gaps on the mic route found + fixed: not the window; PipeWire's 21 ms quanta vs Windows' 15 ms mic cushion (Fedora: 41 gaps in 110 s -> 0); drop-outs with the window down to start-up + ~1 in 2 min clicking |
| 2026-10-06 | 80% | overlay preview click-through checked on native Wayland (Fedora 44 Plasma, CI AppImage) |
| 2026-10-06 | 81% | setup guide virtual cable path clicked through on Fedora (CI AppImage): cable made in one click, a pad reaches its far end |
| 2026-10-06 | 81% | start-up drop-outs: the outputs open 0.8 s after the window is up (window's first show held the GIL; 0 in 4 starts from source, was 1-2 each) |
| 2026-10-06 | 83% | Who's listening on Linux: PipeWire's links name the program recording the cable / Onion Board Mic; checked on Fedora with stand-ins on both routes |
| 2026-10-07 | 85% | GNOME 50 hotkeys: found + fixed the app id GNOME threw away and X11 grabs on a normal Wayland login (no keys at all); portal checked with the app, a terminal and an X11 window in front; Wayland with no portal says why |
| 2026-10-07 | 87% | Sway checked: no portal -> X11 grabs work with an X11 window in front, the note in the status line and on Settings > Hotkeys (the status line's was soon replaced) |
| 2026-10-07 | 85% | Ubuntu 26.04 desktop: found + fixed no speakers/mics at all (no pactl there; the AppImage ships it), checked with a local build; GNOME hotkeys fixed there too; new open row: the cable card's Windows words |
| 2026-10-08 | 86% | Setup tab's cable button says make, not install, on Linux (every refresh); the mic route's button words no longer covered at start-up |
| 2026-10-08 | 88% | Ubuntu 26.04 checked with a CI-style AppImage (mic route, cable, kill -9, GNOME hotkeys); found + fixed a closed setup guide crashing and GNOME's shortcut dialog opening unseen under the window; KDE re-check still open |
| 2026-10-08 | 90% | KDE Plasma re-checked (new app id, dialog on top, F9 hold); a real USB headset (G733) unplugged and plugged back mid-sound in the VM; repo public, both CIs green on free minutes |
| 2026-10-22 | 87% | caught up with upstream main (2.6.3, then the feature folders) on a local branch: Linux hooks moved onto the controllers; found + fixed the mic route's one click crashing, outputs past the sound server, the usage count, add-ons wanting a Windows Python, the hotkey dialog, Lite mode's mic cushion, 13 stale rewordings, the AppImage missing translations; whole suite green in parts (4 timing tests pass alone) |
| 2026-10-22 | 89% | build distro made again (Ubuntu 22.04); AppImage built from merge-main: found + fixed the build refusing uv's Python (libutil) and the self-test wanting QuickJS (the AppImage ships it now); runs on Ubuntu 26.04 offscreen |
| 2026-10-24 | 90% | merged upstream 2.7.1; first release v0.10 published (preview: the AppImage attached, download link works; not yet run on a real desktop, no self-update until launch) |
| 2026-11-07 | 62% | merged upstream 2.8.2 (1093 commits) with the audio, online, UI and build sections; AppImage builds (139 MB), smoke passes offline; suite 7878 tests, 6 failing (5 output-rail 2 px on this box's fonts, 1 test's Tab set-up), 563 skipped; no real desktop run yet, so rows whose code changed go back to half or open; new rows: non-English Windows wording, Clean mic |
| 2026-11-12 | 62% | merged upstream 2.9.5 (386 commits): usage count hook dropped (upstream sends os), C++ audio maths built and shipped as dsp/libobdsp.so, mic start log imports off Windows, hotkeys' broken signal, Tor 16.0.1; type check passes (Linux code checked as Linux). AppImage 140 MB, self-test and smoke pass offline; on Xvfb + PulseAudio the setup guide, the cable made by the app and the main window draw and work. Open: with a PulseAudio sine source as the mic the mic stream stalls every ~8 s and is reopened (likely the null-device quirk, needs a real mic); no real desktop or real mic run yet |
| 2026-12-13 | 61% | merged upstream 2.12.0 (C++ playback engine); found + fixed: no sound on 24-bit sound cards (miniaudio), ARM64 fade, two early imports, the cable check; whole suite on x86-64, Linux tests on ARM64 |
| 2026-12-13 | 65% | wording in every language: 117 Linux texts in all 32 catalogs (assets/lang/linux), checked on x86-64 Linux with German and Russian pictures |
| 2026-12-13 | 65% | Linux mic made clean: a built-in mic's rumble and hum high-passed as it comes in, the leveler's floor starting at the mic's own hiss, the mic ring's clock fit no longer fooled by the sound server's steps (an ARM64 Linux PC with PipeWire: cable hum -34 -> -56 dB, level within ~1 dB of the raw mic) |
| 2026-12-14 | 65% | merged upstream 2.13.0, removed the obsolete push-to-talk wording, and built and smoke-tested the x86-64 AppImage |
| 2026-12-24 | 65% | merged upstream main through 2.15.1+ (f99b2c909, 102 PRs incl. folder refactors) locally; native libs built, Linux tests (312 passed) and targeted upstream subset green; full suite, AppImage, and desktop check still open |
| 2026-12-26 | 65% | merged upstream main after 2.16.0 (87a0b4192, 338 commits) locally: self-update, overlay, mic report and add-on installs fixed for it; the whole suite green on Ubuntu 22.04, the x86-64 AppImage built, smoke-tested and used on a throwaway desktop (guide, cable, a test sound into it, overlay). New speakers and mics are noticed by themselves since |
| 2026-12-27 | 65% | merged upstream main (c6d9ad03e, 28 commits) locally; a program that restarts keeps its card and goes on being sent |
