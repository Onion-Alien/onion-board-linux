# Linux port: how it's built and where it stands

How complete it is: `docs/LINUX-PROGRESS.md` (`python tools/linux_progress.py`),
updated after every finished task.

Private until launch. This repo is `main` of the public repo plus the port; upstream
releases are merged in (never rebased), and at launch it merges back as one codebase
with a Linux download next to the Windows one.

## Keeping upstream merges painless

The Windows modules keep their upstream code. Each one the port touches gets two
small hooks and nothing else:

- **top**: a Windows DLL becomes `win_dll(...)` (a `NoDLL` stand-in off Windows), so
  the module still imports and its portable parts (tables, parsing) still work
- **bottom**: `from soundboard.linux.<name> import *` replaces the Windows-only
  functions and classes with the Linux ones (each Linux module has an `__all__`)
- **a module upstream split into parts** (`engine`, `library`, `net`, `appaudio`,
  `directmic`): the bottom hook is `seat(__name__, <linux module>)` after the module's own
  `_Parts` line, not a star import: a star import only writes that module's globals, and
  the parts its code lives in would keep the Windows functions. `seat` sets each name
  through the module's `__setattr__`, which sets it in every part that has it

Linux code lives in `soundboard/linux/`. A Linux module that needs its Windows
module looks it up lazily (`_w()`, `_t()`, …): the Windows module star-imports it at
its end, so importing it at the top would get a half-loaded copy.

`soundboard/core/app.py` imports `soundboard.linux` first thing; off Windows that sets
`APPDATA` to the XDG data folder, so every `%APPDATA%\OnionBoard` path in the app is
`~/.local/share/OnionBoard` without touching those modules.

Upstream: `git remote add upstream https://github.com/Onion-Alien/onion-board.git`
(set its push URL to something invalid, e.g. `git remote set-url --push upstream
DISABLED`: nothing of the port goes public before launch), then
`git fetch upstream main && git merge upstream/main`. The first release merged this
way (21 commits, 35 files) went in with no conflicts; 1.6.5 (21 commits, with
importing from other soundboards) had three small ones: the README's code layout
moved to `docs/CODE.md` (the `soundboard/linux/` row went with it) and two test
fixes upstream made the same way. 1.6.6 (a texts audit) only clashed in the README's
first lines, but reworded two texts the wording table matched: since then
`tests/test_linux_wording.py` also fails when a table entry no longer matches any
upstream text. 1.6.7 (the new voice changer, 8 commits, 37 files) merged with no
conflicts and no new Windows text; its one Windows-only addition, the overlay
preview letting clicks through, got a Linux hook. Before 1.6.8 upstream rewrote
its history (same files, messages and dates, new hashes), so `main..upstream/main`
listed 133 commits, 1.6.6 and 1.6.7 again: the rewritten twin of the last commit
merged (same tree, checked with `git rev-parse <old>^{tree} <new>^{tree}`) was
recorded as merged with `git merge -s ours <twin>`, which changes no file, and
`upstream/main` then merged its 23 new commits. Do the same if it happens again,
only after checking the trees match. 1.6.8 had two conflicts (upstream changed the
last lines of `autostart.py` and `tests/conftest.py`, where the hooks sit), and its
radio fix (no `no_proxy` for FFmpeg) needed the same in `linux/net.py`, which sets
both spellings. 1.6.9 to 1.7.1 (35 commits, 56 files) clashed only where the hooks sit
(the ends of `engine.py` and `voicesdk.py`, the code table in `docs/CODE.md`); the
Apps tab's new folding of shared helpers (Edge WebView, Steam's web helper) got a
Linux process table, and the warning for a Bluetooth headset's call mic a Linux check
(see *Done*). 1.7.2 to 1.8.0 (41 commits, 136 files: AI voices, the clip editor) clashed only at `library.py`'s end, where the hook sits; the AI voices add-on got an `install.sh`, and its pinned numpy (2.5, also live voice's) needs Python 3.12, so the add-ons' minimum went from 3.11 to 3.12. Three of its tests are Windows-only (listed in `tests/platform_hooks.py`). 1.8.1 to 1.9.1 (63 commits, 114 files: *Straight into my mic*, the simpler sound modes, the anonymous usage count) merged with no conflicts. The mic effect (`directmic.py`) is Windows' own (a capture APO in the registry, put on the mic with an admin prompt), so for now Linux runs as before it: `import winreg` became optional at its top and `linux/directmic.py` answers "not on any mic" at its end; `linux/library.py` takes `mic` out of the routes (a first start, 1.9.1's one-time move off the cable and a saved `mic` all land on the cable; a saved value is still written back as it was), and `linux/ui.py` hides the mic's choice and buttons and What's new's mic notes. Two more needed hooks: the Apps tab's capture gained `start(wait=False)` / `stop(wait=False)` / `join()` / `ready` (a capture slow to open mustn't freeze the window) and `appaudio.running()` (a quiet program isn't a closed one), which the Linux capture now has too; and *Update now* prefers a release's `OnionBoardSetup-update.exe` (counted apart from new downloads), which Linux would have fetched: Linux's is `OnionBoard-x86_64-update.AppImage`, attached by the release job next to the AppImage, else the AppImage itself. After a merge, grep the new
upstream code for Windows-only calls (`windll`, `WinDLL`, `winreg`, `powershell`,
`.exe`, `CREATE_NO_WINDOW`, `netsh`, `sys.platform`, `ProgramData`) and give anything new a Linux hook, and check every function a Linux module replaces still takes upstream's arguments (the capture's `wait` was found only by the suite). New "Windows" text
fails `tests/test_linux_wording.py`, which lists each string: reword it in
`linux/wording.py`, or add it to the test's NOT_ON_LINUX with why it never shows.

2.7.1 to 2.8.2 (1093 commits, 411 files under `soundboard/`: the engine, library, net, Apps
tab and mic effect split into parts, the mic helper, Clean mic, FFmpeg's own download, a new
setup guide) changed how the hooks attach: a split module now ends in `seat(__name__, ...)`,
above. New hooks: `linux/ffmpegget.py`, `linux/michelper.py`, `linux/cableremove.py`,
`linux/aipreview.py`, `linux/appstart.py`. `tests/test_linux_signatures.py` holds the
replaced functions to upstream's arguments, which had drifted in several places. Each merge
also compares `build-linux.sh` with `build.ps1`; this time nothing new had to ship: the
assets are the same four folders, and what's new in `build.ps1` is Windows' or left out on
purpose (*Packaging*). Non-English screens still showed upstream's Windows words (the wording
table was English-only) until `linux/lang.py` and `assets/lang/linux/` (below, *Wording*).

2.8.2 to 2.9.5 (386 commits, 194 files under `soundboard/`: the C++ audio maths, the mic effect's start log, Board's own usage-count server, the hotkey thread's restarts) clashed only in the language files (they merge key by key: `git config merge.langjson.driver "python tools/merge_json.py %O %A %B"`, which `tools/precommit.ps1` sets; a clone without it sees every catalog conflict), `usage.py`'s end and `hotkeypick.py` (upstream moved the dialog into a function; the Linux line, `winkeys.event_vk(e)`, went back in). The usage count's Linux hook went: every send now says which system it came from (`os`). `build-linux.sh` builds `native/dsp` into `libobdsp.so` (`build_dsp.py` already knew Linux; only libc and libm needed) and ships it as `dsp/`; on Linux its limiter's meter is a float step or two from the Python one (glibc's maths), so `tests/test_linux_nativedsp.py` checks it to a few steps. The mic effect's start log (`mic/micdiag.py`) imports `winreg` only where there is one. The named helper launchers (`helper_exes.py`) are for Task Manager: the Linux build has none and the helpers run as the app itself.

2.9.5 to 2.12.0 (1,209 commits) moved playback into C++: `native/engine` (miniaudio: PulseAudio / ALSA on Linux) plays every sound, the radio and what others hear on its own lanes, and there's no Python fallback, so `build-linux.sh` now builds `libobengine.so` (upstream's `build_engine.py` already knew Linux) and ships it as `engine/`. It clashed where the hooks sit (the ends of `updates.py`, `mainwindow.py` and `tests/conftest.py`), in the mic helper's digests, the README's download line and the workflows' private-repo guards; the catalogs merged key by key (the merge driver needs `python` on Git's PATH: without it every catalog clashed). The Linux hooks that moved with it: the mic's ring is the engine's now, so its Linux cushion (30 ms, growing to 60, for PipeWire's 21 ms quantum) is a `#if defined(__linux__)` branch in `obengine.cpp`'s `ring_setup`, no longer set from Python; `enginedevices.py` left engine's parts and imports `sounddevice` itself, so `linux/engine.py` points its `sd` at the sound server's stand-in (without it the mic didn't open on a PipeWire-only system); outputs aren't renewed or watched by their callbacks any more (a lane is down when its device stops), so START_S only guards the mic; the overlay's window moved to `overlaywindow.py`. The new clip-voices add-on takes `onnxruntime` (CPU) off Windows (DirectML is Windows-only) and, with the voice trainer, got an `install.sh`. On ARM64 Linux (Arch, PipeWire) the C++ parts build with the distribution's g++ and the suite runs; `build_engine.py` turns fused multiply-adds off for the engine as it already did for the maths (ARM64's g++ fuses by default, and a fade then ended 2.6e-08 off zero). One Linux-only fix in `miniaudio.h` (marked "Onion Board:", both places): its PulseAudio backend asked the server to fix a stream to the sink's own format and then refused it when that was 24-bit in 32 (s24-32le, what many sound cards' sinks use), so no output on those opened in any way; it now asks for float32 and the server converts. Linux patches for modules the app imports late (the overlay window, Qt's widgets for the wording layer) wait for that import (`linux.when_imported`) instead of loading them early. `tools/linux_audio_check.py` ticks the engine as the app's UI timer does: a lane only plays once a tick switches it on.

2.13.0 to the main of 2026-12-15 (38 changes, 105 files) clashed only in `tests/test_michelper.py`'s digest of the admin code (the port's optional `winreg` imports change it). Tor moved to 16.0.4 (`linux/torget.py`'s two checksums), and *Save over the original* sends the old file to the Trash through the same `recycle` hook, with its three texts reworded in every language.

2.15.0+ (`17dd5d3c6`) to the main of 2026-12-23 (`f99b2c909`, 2.15.1 plus 102 PRs: the folder refactors `#2501` and `#2514` moving `soundboard/audio`, `mic`, and `voicefx` into `engine/`, `scripts/` into `tools/`, `modules/` into `addons/`, `requirements*.txt` into `tools/requirements/`, `changelog.d/` into `docs/changelog.d/`, and tests into subfolders). All 32 upstream catalogs merged by key; the Linux imports, `tests/platform_hooks.py`, `tests/test_linux_*.py`, `build-linux.sh`, `requirements-linux.txt`, `.github/workflows/linux.yml`, `tools/build_portaudio.sh`, and `tools/checks/pyright_baseline.json` follow the new layout. Caught up Linux hooks: `Hotkeys.failed_changed` emits a `{combo: reason}` dict (`linux/keys.py`, `linux/ui.py`), `Hotkeys` wires `self.pads` with a non-Windows `_NoPads` backend in `soundboard/control/hotkeys/pads.py`, `linux/modules.py`'s `_install` forwards `updating`, `build-linux.sh` copies from `addons/` (skipping optional downloads `ai-voices`, `pocket-tts`, `clip-voices`, and `streamdeck`) and matches `tools/build.ps1`'s `rthook_scipy.py` runtime hook, `linux.yml` collects tests recursively with `find tests`, `tests/engine/test_michelper.py` updates `ADMIN_DIGEST[60]`, and `assets/lang/linux/*.json` updates the 4 changed wording entries across all 32 languages. `tests/test_linux_wording.py` now scans `engine/` as well as `soundboard/`. Both `libobdsp.so` and `libobengine.so` build and all Linux tests (312 passed, 1 skipped) plus an 824-test upstream subset pass on Linux. Then to `073f00f7e` (5 more commits, no clashes). The full suite, run in 8 parts, found: a thread join that never ended on Linux when a plugin hung (`obengine.cpp`: a timed join now, as on Windows), Settings → Add-ons blank (only Onion Watch's row is hidden now), an empty *Keys in games* card left behind, Strong offering its Windows download, gamepad settings with nothing to read a gamepad, hotkey reasons dropped or repeated. The AppImage build found `scipy.ndimage` left out of `build-linux.sh` after upstream began to ship it (`tests/test_prune_build_linux.py` compares the two scripts' scipy lists). A real desktop check is still open.

2.16.0 to the main of 2026-12-26 (`87a0b4192`, 338 commits) clashed in ten files (the ends of `midi.py`, now split into `midi.py` and `winmidi.py`, `micdiag.py`, `usagelog.py`'s own words for a failed mic set-up, `customvoices.py`, `setupwizard.py`, the mic helper's digest). What the suite and a check of every replaced function found: **updating itself** never worked in 2.16.0 (`updates.start_install` gets a version and more now, and the Linux one took two arguments: "Couldn't update"), so that version's users download the next one by hand; the **overlay** no longer opened (`_screen()` lost an argument); an add-on with no packages for the distribution's python3 got a Windows Python and started over for ever (`pyget.get_instead`); the voice trainer couldn't be removed, and shipped without AI voices' export tools (`build-linux.sh`). An update by itself in the tray waits for a call or a full-screen game to end here too (`appaudio.someone_talking`, `voicesdk.fullscreen_in_front`). `tests/test_linux_signatures.py` now also compares every method the hooks patch (`thing.name = function`) with upstream's. The leveler's own noise floor for Linux is gone: upstream's leaves a mic's hiss alone now. Then to `c6d9ad03e` (28 more commits, 2026-12-27): only the mic helper's digest clashed; the Apps tab's new look for a restarted program's other process (`appaudio.another_copy`) got its Linux version. Then to 2.17.0 (`9f9562c9c`, 40 commits, 2026-12-28): the digest again. The engine opens the mic with `portaudio.open_input()` now, which uses that module's own `sd`: `linux/engine.py` swaps that one too, or no mic opens. Pressing the wheel to scroll left text boxes without middle-click paste (`patch_autoscroll`), and the What's new note has two rows only for Windows (`patch_whats_new`). Then to `7502f29a2` (16 more commits, 2026-12-28): the README, `usagelog.py`'s own words and the digest. **Play by number** ends a number when the held key comes up, which nothing says on Wayland (#56 played #5, then #6): there it ends 0.8 s after the last digit (`linux/ui.py` `patch_number_keys`), and `keys.is_down` knows the right Ctrl, Shift and Alt too. Then to `c07be97e4` (19 more commits, 2026-12-28): only the README's badges clashed. Upstream passes over an FFmpeg that won't start, but looked for the next one only in winget's folders: `linux/library.py` `_ffmpegs` gives every one on PATH. Then to 2.18.0 (`7e9f452d9`, 1 more commit): no clash, one more What's new row only for Windows. The language catalogs merge by key only with `git config merge.langjson.driver "python tools/merge_json.py %O %A %B"` (the script moved from `scripts/`).

## Done

| Area | Linux | Files |
|---|---|---|
| Global hotkeys | X11 key grabs (also games under XWayland), real key-up for hold-to-play, the keyboard grab dropped at once so the game keeps its keys; survives the X server going away. On a Wayland desktop with a GlobalShortcuts portal (KDE Plasma, GNOME 48+) the portal is used even though XWayland is there too (`DISPLAY` is set on every normal login): X11 grabs there see no keys unless an X11 window is in front (GNOME 50: F9 never reached them, with the app or a terminal in front). Wayland with no portal (Sway, older GNOME) falls back to X11 grabs (games under XWayland) and the status line says they only work with an X11 window in front and points at the remote control; a dialog the user said no to, or no X either, get their own words too. The portal over D-Bus (jeepney): the desktop asks the user once, binds what it allows (the rest show as failed), Activated / Deactivated give press and release. The portal only takes an app id it finds a `.desktop` file for, which an AppImage doesn't install: the app writes a hidden one (`NoDisplay`) to `~/.local/share/applications/io.github.Onion_Alien.OnionBoard.desktop` before it registers (and removes the `onionboard.desktop` earlier builds wrote: GNOME throws a bind away for an id with no dots, "invalid app_id", where Plasma took it), and names each shortcut in words ("Stop everything", a sound by its name, "Overlay: 1"). Checked on Fedora 44 KDE Plasma (Wayland, no X display): the desktop's dialog, hold-to-play (down / up), a changed set of hotkeys asking again for the new one only. Checked on Fedora 44 Workstation (GNOME 50, a normal login with XWayland): GNOME's dialog, F9 held and let go with the app, a terminal and an X11 window in front. GNOME's dialog has no parent window: asked for before the app's window (and the first start's setup guide) showed, it opened under them, unseen, and no hotkey worked that session (Ubuntu 26.04); at start-up the app now binds 1.5 s after the window is built (`portal.may_bind`, `linux/ui.py` BIND_AFTER_MS), checked on Ubuntu 26.04 with the AppImage (dialog on top of the guide, F9 with the app and a terminal in front). Fedora 44 Sway (no portal, from source): the note in the status line and at the top of Settings → Hotkeys, F9 played and let go with an X11 window in front and nothing with a Wayland one, as said; Hyprland (it has its own portal) is untested. When the desktop turns down a set with new keys in it, the keys that worked before are bound again without them, and the new ones aren't asked for again until the user sets a hotkey. A portal that restarts, closes the session or doesn't answer is tried again by itself (0.5 s, then up to every 5 minutes) on a new D-Bus connection; its old session is closed in the desktop's own half of the portal too, or that one keeps the keys. Checked on GNOME 50 (Fedora 44, headless, real key presses): Cancel, xdg-desktop-portal killed, xdg-desktop-portal-gnome killed. On Plasma this is only read from its source and tested with a stand-in | `linux/keys.py`, `linux/x11.py`, `linux/portal.py` |
| Key presses (auto push-to-talk) | XTest | `linux/keys.py` |
| Hotkey capture dialog | `winkeys.event_vk()` turns Qt's X keysym into the Windows key code configs store | `winkeys.py`, `settings.py` (one line) |
| MIDI pads | ALSA raw MIDI, busy = EBUSY, unplug detected | `linux/midi.py` |
| Start at login | XDG autostart entry (AppImage path when run from one) | `linux/autostart.py` |
| One copy at a time | flock()ed lock file in `$XDG_RUNTIME_DIR` (the temp folder when that is unset or gone, as seen on WSL), same "come to the front" socket | `linux/singleinstance.py` |
| Restart | the new copy starts in a session of its own (from an AppImage: its file, not the program in its mount) and waits for the old copy's PID to go, so its lock is free | `linux/appstart.py` |
| Data folder | `~/.local/share/OnionBoard` | `linux/__init__.py` |
| Removed sounds | the desktop's Trash | `linux/library.py` |
| Proxy / privacy relay | proxy variables set in both spellings (Linux's environment is case-sensitive), and neither `no_proxy` nor `NO_PROXY` (a radio station redirecting to 127.0.0.1 would step around the relay, as upstream fixed in 1.6.8) | `linux/net.py` |
| Secure connections | a built copy carries the build machine's OpenSSL (Ubuntu's), which looks for the certificate authorities in `/usr/lib/ssl`; Fedora keeps them under `/etc/pki`, so on Fedora 44 every HTTPS connection (update check, radio, voice downloads) failed with "certificate verify failed". At start, when OpenSSL's own place has none, `SSL_CERT_FILE` (or `SSL_CERT_DIR`) points at the distribution's bundle (Debian / Ubuntu / Arch, Fedora / RHEL, openSUSE, Alpine paths), read by Python, Qt and FFmpeg alike; a user's own setting is kept. Checked on Fedora 44: the update check fails without it and works with it | `linux/__init__.py` |
| Tor | Linux Expert Bundle (pinned SHA-256), bundled libs via `LD_LIBRARY_PATH`, exec bits, `/` in transport paths, distro `tor` as fallback; exits with the app via `__OwningControllerProcess`. `SHA256_FOR` names the Tor release the Linux SHA-256 belongs to: a test fails when upstream's `VERSION` moves on, so the two can't drift apart unseen | `linux/tor.py`, `linux/torget.py` |
| FFmpeg | the distribution's package; neither the AppImage nor the app brings it. Upstream's own copy is a Windows build, so there's no download, no try at each start and no download switch: the bar and Settings → Updates say to install `ffmpeg` and their button looks again, and Updates' Helper programs says the distribution keeps it up to date (all in every language) | `linux/ffmpegget.py`, `linux/ui.py` |
| Text-to-speech | eSpeak NG voices (short list: translation languages, English accents, the desktop's language); Piper / voice servers unchanged | `linux/tts.py` |
| Audio devices | the sound server's devices by name (`pactl`: the system's, or else the one the AppImage ships with its libpulse, since Ubuntu 26.04's desktop has PipeWire's pulse server but no pulseaudio-utils and the app listed no speakers or mics at all there; the bundle's pactl lists, loads and unloads modules and subscribes on Ubuntu 26.04); each stream opens on PortAudio's `pulse` device aimed with `PULSE_SINK` / `PULSE_SOURCE`, or where there's none (Fedora doesn't install alsa-plugins-pulseaudio: only PipeWire's own ALSA device) on `pipewire` aimed with `PIPEWIRE_NODE`, never under 40 ms there (it feeds PipeWire's graph a quantum, ~21 ms, at a time: at "low", 8.7 ms, the cable stalled and the speakers dropped out hundreds of times in 10 s on Fedora 44; at 40 ms none); shows as "Onion Board" in volume mixers. Verified end to end on PipeWire and on plain PulseAudio. A device unplugged mid-stream: the sound server quietly moves its stream to the default device (sounds meant for the cable on the speakers) and the watchdog sees no stall, so the engine asks (on a thread) whether each stream's device is still there whenever the sound server reports a device coming or going (one `pactl subscribe` kept open, ended by a shell when the app's side closes, so a crash leaves nothing behind; it used to ask every 2 s, and each `pactl list` stalled every stream ~20 ms on PulseAudio: WSLg's at "low" underran 30 times in 45 s with the app open, 4 now, all at start, as with the engine alone; every 2 s again if the watcher can't run), closes the stream if not ("device not found", as on Windows) and the watchdog's retry reopens it once the device is back; a device that's gone is never opened. Tested by unplugging and replugging a device on a real PulseAudio 16 and PipeWire 1.0.5. On PulseAudio the cable is a null sink, which gives a new stream a few callbacks and then none for 1.6-2 s, and does the same after every underrun: the watchdog (1.5 s) reopened it forever and at "low" buffering busy moments underran it, so the cable carried sound in bursts (found by the WSL "call" test; PipeWire and sound cards don't do it). A stream now gets `START_S` (3 s) from opening before it counts as stalled, and a PulseAudio null sink opens at "high" (Safer, ~0.1 s more delay for listeners). A Bluetooth headset's mic (`bluez_input.…` on PipeWire, `bluez_source.…` on PulseAudio; Linux doesn't name it "Hands-Free") gets upstream's call-quality warning when picked. See `docs/LINUX-AUDIO-SPIKE.md` | `linux/audio.py`, `linux/engine.py` |
| Apps tab and instant replay | PipeWire: each program's stream nodes (`pw-dump`) recorded with `pw-record --target`, several mixed; a capture starts and stops without waiting (upstream 1.9), and a quiet program whose process still runs keeps its row (`running()` from `/proc`); "everything but Onion Board" for replay. A program's processes are grouped by upstream's rules (`root_pid`) on a table read from `/proc`, with the Linux names of the shared helpers folded into the program that started them (`steamwebhelper`, `QtWebEngineProcess`), never into systemd. Verified on PipeWire. No per-program level meters on Linux (rows show playing / quiet) | `linux/appaudio.py` |
| Virtual cable | made by the app: "Onion Board Cable Input" → "Onion Board Cable Output" (VB-Cable's naming, so the cable detection already works); pactl now, PipeWire drop-in / default.pa for every login. The setup guide's and main window's cable buttons make it (no download, permission or restart) | `linux/vcable.py`, `linux/ui.py` |
| Packaging | `build-linux.sh`: our own PortAudio (ALSA only, see Licences below) → PyInstaller (no `readline` / `dbm`) → fails if a library couldn't be bundled → PortAudio swapped in, JACK / Berkeley DB out → fails if a GPL / Berkeley DB / JACK library is in → `tools/prune_build_linux.py` → `--selftest` → AppImage (`tools/make_appdir.py`: AppRun, .desktop, icon painted by the app). The prune follows `prune_build.py`'s rules with ELF `DT_NEEDED` instead of pefile: unused Qt modules and libraries, QML, spare platform plugins (keeps xcb, wayland, offscreen), the touch keyboard, dev tools, translations; 695 → 518 MB unpacked, AppImage 207 MB (Chromium's library alone is 195 MB). Checked here: self-test, and the pruned app running on Xvfb (X11); CI builds it on Ubuntu 22.04 and uploads it as an artifact. A built copy loads the PortAudio it ships (sounddevice only searched the system: without libportaudio2 the AppImage didn't start; `--selftest` now fails on the system's copy). ALSA's and Mesa's libraries (`HOST_LIBS`: libasound, libgbm) are the user's own: libasound finds ALSA's plugins in a folder compiled into it (Ubuntu's, not Fedora's or Arch's), libgbm must match the graphics driver and needed libwayland-server, which wasn't shipped. So is the C++ runtime (libstdc++, libgcc_s): the build's (Ubuntu 22.04's) loaded first kept Fedora 44's Mesa from loading (GLIBCXX_3.4.32 not found), so Qt had no OpenGL and the AppImage's window never drew on Fedora (found 2026-10-06; earlier Fedora checks were headless or counted underruns, so nobody looked at the window); every system the app runs on has one at least as new. Checked with the CI AppImage of 57cf37a on Fedora: the window draws at once, no OpenGL errors. With the window drawing, the Fedora VM counted drop-outs again: most of them were gaps in the voice, not the window's doing (see *Next* 3b); what's left is 2-3 as the streams open and about 1 in 2 minutes while clicking through every tab (the VM renders with software OpenGL on 2 cores; a real PC is still to check: the dropouts-window row). The prune fails the build if a kept file needs a library that's neither in the build nor one every desktop has (`FROM_SYSTEM`). Both found on a fresh WSL Ubuntu (`docs/LINUX-VM-TEST.md`)  As of 2.8.2 the folder is 369 MB and the AppImage 139 MB (the web engine went with the radio's old globe). What `build.ps1` ships and this build doesn't: VB-Cable's installer, the mic effect and its helper (Windows'), RNNoise (Clean mic isn't on Linux yet), `scipy.ndimage` (only for old Onion Watch, and Triggers is hidden here), and FFmpeg's own copy (never bundled on Windows either: there the installer or the app gets it; here it's the distribution's). The self-test runs with `ONIONBOARD_NO_STATS=1`. Every `soundboard` module the app imports is in the frozen build (checked against PyInstaller's list; only `soundboard/sim`'s benches and `mic/testcheck` are left out, as on Windows) | `build-linux.sh`, `tools/prune_build_linux.py`, `tools/make_appdir.py` |
| Wording | the app's "Windows" text, reworded as it reaches the screen: Qt's text calls (labels, buttons, tooltips, message boxes, combo items, tabs, tray, clipboard) go through one table. `tests/test_linux_wording.py` fails on any new "Windows" string upstream that's neither reworded nor listed as never shown on Linux. Upstream's own tests see upstream's text (`tests/platform_hooks.py` switches the table off for them). Other languages: a translated text has no English left to match, so each catalog text the table changes takes its translation from `assets/lang/linux/<code>.json` when the language loads (the catalogs' format, keyed by the text's Linux English: `wording.catalog_wording()`). Names a translation keeps as they are (`tor.exe`, `%APPDATA%\OnionBoard`, `CABLE Output`: `wording.SAME_EVERYWHERE`) are still reworded on screen. `tests/test_linux_lang.py` fails on a text missing or stale in any language: after changing the table or merging upstream, translate what it lists into every file | `linux/wording.py`, `linux/lang.py` |
| Voice tab | no Windows voice installs: a language eSpeak has no voice for says to install the distribution's espeak-ng package (or a Piper voice) and keeps Reload voices | `linux/ui.py` |
| AI voices' *Hear it* | the add-on's Python is in `bin/` of its environment | `linux/aipreview.py` |
| Custom voices | Piper's Linux download (`piper/piper` in the voices folder, exec bit given back if lost) or `piper` on PATH; the folder's README in Linux terms | `linux/customvoices.py` |
| Add-ons (live voice, AI voices) | the add-on's environment is `.venv/bin/python`; inside the AppImage (read-only, a new mount each run) it lives in `~/.local/share/OnionBoard/envs/<add-on>`, so its code comes from the running version and its packages survive updates. So does an unpacked AppImage's (`--appimage-extract-and-run`, or no FUSE: writable but temporary; `_in_appimage`). The system's python3 is run with the user's own library path (`linux.host_env()`, through `net.child_env`): with PyInstaller's, pointing at the bundle, Fedora 44's `python3.14 -m venv` failed setting up pip, so AI voices didn't install from the AppImage. The build doesn't ship AI voices either, as on Windows (`build.ps1`): they're an optional download with their voice model in it (`aiaddon.py`); shipped without the model, the Voice tab offered Install instead of Get and the install stopped at the model download (found on Fedora). Checked with the CI AppImage of 00706e3 on Fedora 44: Get AI voices downloads the add-on (39 MB, checksum checked) into the data folder, installs it with python3.14, and a voice (Bear: CPU 23%, about 75 ms behind) is heard through Onion Board Mic; a quit leaves no helper running. Made from the newest `python3` ≥ 3.12 on PATH (the add-ons pin numpy 2.5, which needs 3.12: a 3.11, Debian 12's, failed halfway through pip). `modules/<add-on>/install.sh` is the fallback (the Linux twin of each `install.bat`). The build ships the add-ons and the licence files: `tools/linux_notices.py` adds jeepney and, via dpkg, each bundled system library's package and copyright file | `linux/modules.py`, `build-linux.sh`, `tools/linux_notices.py` |
| Settings | no "Virtual cable download" switch (nothing is downloaded for the cable); a built copy that can't update itself (a folder build, an AppImage in a folder the user can't write to) says why instead of "runs from source: git pull" | `linux/ui.py`, `linux/wording.py` |
| Self-update | the release's `OnionBoard-x86_64-update.AppImage` (1.9.1's update copy, counted apart from new downloads), else its `OnionBoard-x86_64.AppImage`, never the Windows installer or its update copy (SHA-256 checked as on Windows); "Restart to update" renames it over the running AppImage (same folder: atomic, the running copy keeps its open file) and a shell starts it once this process is gone (else the single-instance lock sends it back). Only from an AppImage in a writable folder; LD_LIBRARY_PATH as it was before PyInstaller's loader, no AppImage runtime variables | `linux/updates.py` |
| Import from other soundboards | Soundux for Linux's own config (`~/.config/Soundux`, or its Flatpak's), its hotkeys X key codes turned into Windows ones; EXP Soundboard's last board from Java's preferences file; Soundpad and Resanance (and Soundux for Windows) in Wine / Proton prefixes (`$WINEPREFIX`, `~/.wine`, Steam's `compatdata`). A board's Windows paths are found here: `\` turned into `/`, `Z:` is `/`, another drive is that drive in the board's own prefix (else `$WINEPREFIX` / `~/.wine`); a file's name comes out right even when it's missing | `linux/otherboards.py`, `linux/soundux.py`, `linux/expboard.py`, `linux/wine.py` |
| Straight into my mic | the board makes a mic of its own, "Onion Board Mic" (a null sink the engine plays the send mix into + a source remapped from its monitor, both hidden from the app's device lists so nobody picks them as their own mic or speakers), and on the one click makes it the default input: Discord, games and browsers on Default hear your voice and your sounds with nothing to pick; no plug-in, root or restart (see *the design* below). The board keeps recording your real mic by name: WirePlumber 0.5 moves a stream aimed at the default along when the default changes, so the board's mic is opened again once its own mic is the default (it had followed onto it: the board heard itself and the voice was lost). It exists only while the board runs: a quit or another route puts your mic back as the default and takes it away, and a holder shell does the same when the app dies (kill -9, a crash, a logout), even through Ctrl+C sent to the app's group. Checked on Fedora 44 (PipeWire 1.6.2, a stand-in mic fed a tone): a recorder on Default hears the voice and the pads, the board records the real mic, kill -9 and SIGTERM leave the real mic the default with nothing left; on WSLg's PulseAudio the holder's clean-up moved a recorder on Default back to the real mic. The CI AppImage (e5363f3) does the same on Fedora (the frozen app's pactl and holder shell work; kill -9 leaves the real mic the default, nothing left) with 0 underruns and 0 stalls at "low", headless on the cable and with the window on Plasma on the mic route: the 4 drop-outs a from-source run showed were the source run's (Python 3.14), not the status thread. The status is asked on a thread (each pactl stalled the window and, on PulseAudio, every stream). The cable stays as the fallback ("Use the virtual cable instead") and gets the same mix while it exists | `linux/directmic.py`, `linux/engine.py`, `linux/audio.py`, `linux/ui.py` |
| The mic effect's Windows parts (2.8) | none of it runs: the admin prompt's ways in (`_elevated`, `run_elevated`) answer without asking, the mic helper is never looked for or started (`schtasks`, its folders; `linux/michelper.py`), and VB-Cable's removal finds nothing to remove (`linux/cableremove.py`; "since the PC started" reads the boot clock). `tests/test_linux_signatures.py` fails when a function a Linux module replaces in these areas stops taking upstream's arguments. Clean mic runs on RNNoise built from source (`tools/fetch_rnnoise_linux.py`, `linux/cleanmic.py`). Not on Linux yet: its *Strong* (DeepFilterNet: upstream downloads its Windows plugin, so Strong and the presets that need it are hidden and settings from Windows go to Normal, `patch_clean_mic`; the project publishes Linux builds, the way to bring it back), the speakers warning (`output_form_factors` is empty) and `endpoint_names` (None: a device plugged in is found through the watcher's re-read, `patch_devices` in `linux/ui.py`: the boxes, the default speakers and the first mic follow by themselves, in an open setup guide too, and only what isn't open is opened) | `linux/directmic.py`, `linux/michelper.py`, `linux/cableremove.py` |
| Control API after a restart | upstream turns SO_REUSEADDR off (on Windows it lets two programs share the port); on Linux it only lets a new listener bind while the old connections wait out TIME_WAIT, so a board restarted within a minute of answering a request couldn't listen (Onion Pocket, Stream Deck dead until the next start; found by the Fedora mic test). On here; two boards still can't share the port | `linux/remote.py` |
| Usage count (1.9.0) | as upstream: only a built copy sends, switched off in Settings → Privacy & security. Since upstream's own count server (2.9.x) every send says which system it came from (`os`: `linux` here, `usagetags.os_tag`), so Linux needs no hook of its own; the old GoatCounter paths (`/app/linux/<version>`) went with it. The Windows installer's "Count me in" box has no AppImage twin, so a Linux copy is counted from its first start unless switched off | upstream's `usage.py` and `usagetags.py` |
| Triggers tab | hidden (not removed: everything that looks it up still finds it), and it never nudges. Onion Watch (its own repo) captures the screen with DXGI / GDI; 0.6.5's module zip does install and load here without errors, but only says it works on Windows. Porting it (X11 capture: XShm, XComposite for one window; a portal on Wayland) is its own project, in that repo; then this tab comes back | `linux/ui.py` |
| Overlay | "The one the game is on" follows the X11 window in front (its middle picks the monitor; `overlay.pick_screen` matches it as on Windows). Upstream only asks on Windows, so `linux/ui.py` patches the overlay's screen choice. A Wayland window in front: its chosen screen. *Show preview* lets clicks through while it's up (upstream: a Windows window style; here Qt's `WindowTransparentForInput`, an empty X11 input shape, checked on Xvfb; on native Wayland an empty input region: on Fedora 44 Plasma the CI AppImage's preview let a click through to the dropdown under it. It shows mid-screen there, not at *Position*: Wayland apps can't place their windows). On Wayland its window reads its own keys: claimed through the GlobalShortcuts portal they were asked about (GNOME 50: at every open, it remembers only the last set; Plasma 6.8: the first time). Both give the window the keyboard above a full-screen game, native or XWayland, so the game gets no keys meanwhile, and gets them back with a click into it (the overlay's keys then go to the game until the overlay is clicked or opened again). A desktop that leaves the focus alone (GNOME `focus-new-windows` strict, Plasma's extreme focus stealing prevention): after a second the portal is asked after all. Hold mode there goes by the portal's Deactivated, not the key's state (XWayland takes a held key for up while a Wayland window has the keyboard: it closed at once). Plasma 6 sends it when the key comes up. GNOME 50 repeats Activated while the key is held and sends no Deactivated at all when Ctrl or Alt comes up before the key, so the overlay's window looks for the key coming up too, and hold mode closes when that window has no keyboard (a toast says why) | `linux/keys.py`, `linux/portal.py`, `linux/voicesdk.py`, `linux/ui.py` |
| Voice engine suggestion | *Who's listening* suggests the game in front's voice engine: the X11 active window (`_NET_ACTIVE_WINDOW`, so games under XWayland too) → `_NET_WM_PID` → a Proton / Wine game's .exe from its command line (`Z:\` is `/`, another drive in its `WINEPREFIX`), a native program's `/proc/<pid>/exe`; the scan is upstream's. Desktop and Wine programs (`/usr`, `C:\windows`) don't count. A native libvivoxsdk.so isn't looked for; Wayland windows give nothing | `linux/voicesdk.py`, `linux/x11.py`, `linux/ui.py` |
| "✓ done" labels | a label wider than the one it replaced now gets its room (showed with Linux fonts) | `ui/kit/busy.py` |
| Tests | `tests/test_linux_*.py`; `tests/platform_hooks.py` skips tests of Windows itself (each with its reason) and guards real MIDI / autostart / sound server. Upstream's suite runs on 4 workers (pytest-xdist); each test's Xvfb picks a free display itself (`-displayfd`) and each dbus-daemon has its own address, so workers never share one. The tests never see the desktop's own `DISPLAY` / `WAYLAND_DISPLAY` (`tests/platform_hooks.py`): run from a desktop, the apps tests made grabbed hotkeys on the real X server and their leftover hotkey threads segfaulted later tests | |
| The PC's own programs | PyInstaller's loader points `LD_LIBRARY_PATH` at the bundle, and every program started from the app got it: on Arch and openSUSE the distribution's `ffmpeg` stopped with exit 127 (`libass.so.9: undefined symbol: FcConfigSetDefaultSubstitute`), on Fedora 43 with exit 1 (`OPENSSL_3.2.0' not found`), and the app called it broken; `node`, `gio` and `python3` failed the same way. `linux.free_library_path()` puts the user's own path back in the app's environment at start (the system's loader has read it by then), so FFmpeg, eSpeak, PipeWire's tools, yt-dlp's programs and Qt's all get it; `PYINSTALLER_RESET_ENVIRONMENT` makes the app's own helpers set theirs up afresh, and the bundled pactl is handed the bundle's path. Links and folders open through `net.own_env()`, without the bundle's Qt folders. Nothing to remember for a new program: start it with the app's environment | `linux/__init__.py`, `linux/net.py`, `ui/kit/weblinks.py`, `tests/test_linux_hostprograms.py` |
| Dependencies | `requirements-linux.txt` = `requirements.txt` + jeepney (kept apart so upstream merges never touch `requirements.txt`) | |
| CI | `.github/workflows/linux.yml`: tests on Ubuntu 24.04 (Xvfb with keymap), the AppImage on 22.04, and on a published release the AppImage attached to it. `checks.yml` runs the Windows tests, on pull requests and by hand. This repo is private and pays for its minutes, so a PR here runs only those two: `pages`, `release`, `download-badges`, `links`, `packages`, `pin-bumps`, `security` and `checks`' nightly each check `github.repository` and only run in the main repo. Dependabot can't check that: `.github/dependabot.yml` has `open-pull-requests-limit: 0` on each entry, **to take out at launch**, or the main repo loses its version bumps. Since 1.8.0 it fails about one run in two on upstream's own flaky tests (`test_radio_hitches.py`'s 6 ms timing limit on a shared runner, `test_mapped.py`'s cache race): upstream's main fails the same way; public PRs #17 and #18 change both | |
| Download links | README (*Download*, *On Linux*): `releases/latest/download/OnionBoard-x86_64.AppImage`. The README is the main repo's with only the Linux line, badge and *On Linux* added, and its Windows links point at the main repo. The website is the main repo's: this repo doesn't publish it (see *CI*), so it has no Linux link until launch | `README.md` |

## Next, in order

1. **Audio devices on real hardware.** On a real sound server here (PulseAudio 16,
   null sinks as devices): the cable end to end, made at login from `default.pa`,
   and a device unplugged mid-stream and plugged back (see *Audio devices* above).
   Left for a real desktop: a real USB headset on PipeWire (WirePlumber may move a
   stream back by itself; the watchdog copes either way), and a device never seen
   before being plugged in (done with pretend devices on PulseAudio, `patch_devices`).
2. **Setup guide on a real desktop.** Every guide page (before and after *Make it
   now*), the Steam help, every Settings page and every main tab were rendered here
   offscreen against a private PipeWire with made-up devices and read through: the
   leftovers (VB-Cable's "CABLE Output", "by the clock", "install the free virtual
   cable", the Onion Watch card) are reworded or hidden, and
   `tests/test_linux_wording.py` now also catches VB-Cable / "CABLE …" text and only
   skips the guide's installer strings, not the whole guide. Clicked through on
   Fedora 44 Plasma with the CI AppImage, both routes: *Put my sounds straight into
   my mic* and *Use the virtual cable instead* (fresh profile: one click made the
   cable, `onionboard_cable` + `onionboard_cable_out` + the `pipewire.conf.d` drop-in;
   a pad clicked in the window reached `pw-record --target onionboard_cable_out` at
   peak 0.71). Ubuntu 26.04 (a CI-style AppImage, 2026-10-08): the guide closed early,
   then *Put my sounds straight into my mic* on the Setup tab raised a crash report
   (the guide's `mic_attached` hook outlived it; upstream code): fixed. The Setup
   tab's cable card says *Make the virtual cable* on every refresh, not Windows'
   install words. Left: a real Discord. Small: the last page's "Steam games (CS2, Dota 2,
   Deadlock…)" button cuts its text off with Linux fonts.
3. **Wayland hotkeys on GNOME 48+**: done (see *Done*): the bare app id was thrown
   away by GNOME, and on a normal login (XWayland there too) the app used X11 grabs
   that see no keys; both fixed and checked on GNOME 50. The overlay preview's
   click-through on native Wayland is done too, see *Overlay*.
3a. **Drop-outs with the whole app at "low"**: done. Found and fixed on WSLg (not the
   GIL: the unplug check's `pactl list` every 2-3 s stalled every stream at once; see
   *Audio devices*). Fedora 44 with the CI build (a4ecac5), 45 s at "low" with three
   pad presses, headless and the window on Plasma: 0 underruns, 0 stalls, clean
   peaks through the cable (the build before was 0 there too: Fedora's `pipewire`
   device never goes under 40 ms); the `pactl subscribe` watcher is gone after a
   normal quit and after `kill -9`.
3b. **Gaps in the voice on the mic route**: done. A clean quit's log on Fedora said
   "mic into cable gaps 111" after ~3 minutes: the mic's ring (mic -> what others hear)
   ran dry. A probe on every write and read (a local probe script, not
   in the repo) showed it isn't the window (no window: 41 gaps in 110 s, the window
   idle: 16): PipeWire moves sound a quantum (1024 frames, 21 ms) at a time, so the
   mic writes 1024 frames and then the output reads two 480-frame blocks, and every 7th
   or 8th quantum three (1440 frames). Windows' 15 ms cushion (720 frames; its blocks
   are 10 ms) and the drift control aiming at cushion + one read leave the three-read
   burst under 1 ms to spare, so the smallest wobble ran it dry (it found ~1410 frames).
   `linux/engine.py` gives the mic's three rings 30 ms, growing by half per gap up to
   60 ms, and moves the skip-ahead line to 120 ms: 0 gaps in 110 s with and without the
   window, 1 in 150 s while clicking through every tab (the mic itself 53 ms late),
   about 15 ms more delay on the voice. `test_the_mics_rings_cover_the_sound_servers_quantum`
   replays the measured pattern. The CI AppImage of 62a2b4e on Fedora, 3 minutes on the mic
   route with the window drawing and 49 clicks through every tab, then a clean quit:
   mic into cable gaps 4 / skips 6 (the build before: 111 / 21 and 115 / 19), drop-outs
   main 6 / mon 2 (before: 10-16 / 3; most come while the Radio tab's globe starts on
   the VM's software OpenGL).
3c. **Drop-outs at start-up**: the window's first `show()` and paint are Qt work on the
   UI thread that holds Python's lock (GIL) 40-130 ms at a time on the Fedora VM; the
   outputs were already open (upstream opens them while the window is built), so their
   callbacks waited and the 50 ms cushion ran dry: 1-5 drop-outs at every start, and
   the status line told a new user to pick safer buffering. Measured with a probe
   timing every callback plus a sleeper thread (late = the lock was held) and one in
   another process (never late: not the CPU). `linux/ui.py` now holds the output opens
   back while the app's window is built (only when its splash is up, so tests' windows
   are as upstream) and does them 0.8 s after: 0 drop-outs in 4 starts from source,
   1-2 in each of 4 without. The mic opens at once; an output set in between (the
   guide, Settings) is kept. Then 3 minutes from source, clicking every tab every 3 s
   (55 clicks): drop-outs main 3 / mon 1 (the CI AppImage before: 6-8 / 2-6), none at
   start; 3 of the 4 came in one 280 ms stall while no Python thread held the lock (the
   VM pausing, most likely). What's left is the same kind of Qt work (a tab's first
   show) and needs a real PC to judge. Not yet checked in a built AppImage: CI no longer
   runs on every push (the private repo's paid minutes ran out, 28cd6fd).
4. **Who's listening: the program recording the cable**: done. Upstream (1.7.0) names
   the program that records what the board sends and can switch the mode by itself
   (`voicesdk.Listeners`, `appaudio.recording_apps`), only on Windows.
   `linux/appaudio.recording_apps` reads PipeWire's graph (`pw-dump`, decoded an
   object at a time: one `json.loads` holds the GIL): the source with the device's
   name, its links to recording streams (`Stream/Input/Audio`, whatever the program
   asked for, Default too), each stream's process (on the stream for PulseAudio-API
   programs like Discord and browsers, on its client for native PipeWire ones), grouped
   by process tree. A Wine / Proton program is named by its .exe, so the game's folder
   is scanned for Vivox / Photon / Dissonance as on Windows; the desktop's own programs
   aren't scanned. `linux/voicesdk.py` adds the Linux names to `VOICE_APPS` (discord,
   vesktop, webcord, legcord, the browsers, zoom, teams-for-linux, mumble, TeamSpeak).
   `linux/ui.py` turns it on when PipeWire's tools are there, starts the poll timer on
   Wayland too (upstream ties it to the game watcher, X11 only here), and on the mic
   route watches Onion Board Mic and the cable, not the user's own mic (an app pinned
   to it hears the voice alone); the "still uses the cable" tip points at Default.
   Fedora 44 (from source, a copy of `pw-record` named as the app): Voice chat switched
   to the browser shaping ~5 s after a stand-in Firefox started recording the cable,
   then to Discord's when a stand-in Discord replaced it; the same on Onion Board Mic;
   a recorder on the raw mic switched nothing. `tests/test_linux_listeners.py` uses a
   real, trimmed pw-dump from that VM. Not yet: the real Discord app (Phase 5).
5. **Release**: ready for the first one after launch. Publishing a release runs
   `linux.yml`, which builds the AppImage from the tag and attaches it as
   `OnionBoard-x86_64.AppImage` (job `release`); the README and the website link
   `releases/latest/download/OnionBoard-x86_64.AppImage`, and DEVELOPING.md's release
   steps say so. Not yet tried on a real release (this repo has none).

## Straight into my mic on Linux: the design

Upstream's default since 1.9.0. On Windows it's a capture effect (an APO DLL) on the
real mic: apps keep recording the mic they already use, and the effect swaps in what
the board renders. Linux needs no hook in the mic's own path: the sound server lets
any program make a microphone, and apps on "Default" follow the default.

**What it is.** The board makes a virtual source, **"Onion Board Mic"** (a null sink
the engine plays into + a remap source of its monitor, made like the cable but its
own pair, so the cable stays as it is: the fallback, and apps already set to it keep
working), and makes it the **default input**. Discord, games and browsers left on
"Default" hear it with nothing to pick. Into it goes the whole send mix: the real mic
(after the voice changer, gate and mic volume) plus the sounds, what upstream's
replace mode sends (`MODE_REPLACE`). No plug-in, no root, no restart: `pactl` only,
on PipeWire and PulseAudio alike. Unlike the cable it is only there while the board
runs (no `default.pa` / drop-in entry): a default mic that nothing feeds would mute
the user in every call.

**The board never hears itself.** The engine captures the real mic by its own name,
never "Default": once ours is the default, "Default" is itself (a loop). Before the
switch the default input's name is saved as the user's mic (`cfg.mic_device` when it
is None, "the default mic"); a mic picked by hand stays. The mic meter, mic check and
voice changer keep working on the clean mic, as upstream's ring gives them on Windows.

**Putting the user's mic back.** On quit, on choosing another route, and when the
Settings switch turns it off: the default input goes back to the saved mic, then the
pair is unloaded. Checked on Fedora 44 (PipeWire 1.6.2): with the virtual source the
default and a `parecord` on Default recording it, unloading it moved the recording
to the real mic and the default back to it by themselves (WirePlumber keeps
`default.configured.audio.source` naming ours, so it would become the default again
whenever it reappears: the board sets it back to the user's mic before unloading).
When the board is gone without a quit (a crash, `kill -9`, a power cut):
- modules loaded with `pactl` belong to the sound server and outlive the app, so the
  pair stays, now silent: the user muted. The load goes through a small shell holding
  a pipe from the app (the unplug watcher's trick): when the app's end closes, however
  it died, the shell sets the saved mic back as the default and unloads both modules.
- a power cut or logout kills the shell too, but then the sound server restarts
  without the pair. The next start finds a leftover pair (from a holder that died
  with the session's sound server still up, say) by its name, puts the default back
  first, then makes it again.
- PulseAudio: `module-rescue-streams` (loaded by its default.pa) moves a removed
  source's recordings to the default; to check on WSLg's PulseAudio.

**Upstream's states, on Linux.**

| upstream (`directmic.status`) | Linux |
|---|---|
| missing | never set up (the one click not pressed yet), or switched off |
| ready | set up: made and the default input, or not there yet (it goes with every quit: the engine makes it, and takes the default, as it opens it; if that fails, the engine's error shows with the one-click button) |
| other | there, but another mic is the default (picked in the system's Sound settings, or by another app): one click makes it the default again |
| ready, picked by hand (`by_hand()`) | there, and the system didn't make it the default when asked: it said no, didn't do it within 2 s, or something took it straight back. The board sends into it all the same, and the card, the guide's last page and the toast say to pick **Onion Board Mic** in Discord. Before, this was *other* for ever: the click "worked", nothing was sent, the card asked again and Settings' repair "could not be checked" |
| wiped / outdated | never (nothing takes it off; no DLL version) |
| effect not running (`_direct_not_running`) | never: no effect to fail to load (`installed_on()` is []) |

The Setup tab's and the first-run guide's mic button make it, with no admin prompt
(the "Windows asks for permission once" lines get Linux text: "Onion Board makes a
mic called Onion Board Mic and sets it as the default"); "Use the virtual cable
instead" stays. Apps that pinned a mic by name (Discord's Input Device set to the
headset, OBS's Mic/Aux, a game with its own list): the guide's line "pick **Default**
or **Onion Board Mic** there"; Who's listening can later name an app recording the
real mic directly (PipeWire's `Stream/Input/Audio` nodes, the `listeners` row).

**Delay.** The path is the cable's (engine → null sink → remap source). Measured on
Fedora 44 in the VM (`fedlat.sh`: a click train into a stand-in mic, the real mic and
what the board sends recorded side by side through two identical loopbacks): your
voice arrives 84-94 ms after the real mic through Onion Board Mic, 99-116 ms through
the cable (two runs each; PipeWire's ALSA device never goes under 40 ms each way). No
slower than the cable.

**Settings saved on Windows or by 1.9.1 here.** 1.9.1 moves cable users to the mic
once and writes `"route": "mic"`; this port keeps that value on disk while it runs on
the cable (`linux/library.py`). Once the mic route exists here, those users would be
moved onto it too, as upstream moved its users. Choice 1 below decides whether that's
wanted (changing the system's default input is more visible than Windows' effect).

**Choices for the user** (asked; built this way until answered):
1. As on Windows: new users (and 1.9.1's one-time move off the cable) are on the mic
   route, but the system's default input only changes on the one click ("Put my
   sounds straight into my mic", in the guide and on the Setup tab); until then the
   cable carries everything, as upstream does before its admin prompt.
2. The mic only while the board runs (no muted calls after a quit), not kept at login
   like the cable.

## Licences in the Linux build

The AppImage carries system libraries from the build machine; THIRD-PARTY-NOTICES.txt
has each one's package and copyright file (`tools/linux_notices.py`). Two kinds
are kept out on purpose, and `build-linux.sh` fails if one gets back in:

- GPL libraries: Python's `readline` and `dbm` modules (libreadline, libgdbm) are
  excluded; a GUI app uses neither.
- Berkeley DB (`libdb`) and JACK: the distribution's PortAudio links JACK, which
  links Berkeley DB, whose licence the app can't take on. `tools/build_portaudio.sh`
  builds PortAudio 19.7.0 from its official source (MIT, pinned tag and commit)
  with only the ALSA backend the app uses, plus upstream's later fix for an endless
  loop after an xrun it can't recover (`tools/patches/portaudio-alsa-xrun-loop.patch`),
  and `tools/swap_portaudio.py` puts it in and removes what only the old copy needed.

## The test-suite segfault (found, fixed)

An intermittent segfault in full runs (first seen near `test_net_leaks.py`, later
under `test_ytdl.py::test_searching_shows_a_centred_mascot_then_the_results`, about
one run in four once the suite ran on 4 workers) was caught with `python -X
faulthandler`: the crashing thread was `ytsearch.SearchResults._work` emitting its
result. `test_ytdl.py::test_results_spin_while_searching_and_offer_every_site`
started a second search, closed the panel and returned; the search thread then
emitted on the freed widget during a later test. The test now waits for its
`web-search` thread (a test bug only: the app's panel lives as long as its window).
It's in upstream's test, so it's worth sending upstream too. Five full runs since:
clean. The same loops found a real flake earlier, also fixed: the test proxy's pipe
thread raising ValueError on Linux when its socket was closed under it. Another
upstream test fix to send back: `test_bunnywidget.py`'s frames added the real time
each paint took to the pretend 35 ms, so on a slower machine (CI, once) the hammer
act ended in the 50 ms between one blow's sawdust fading and the next blow; it now
steps exactly 35 ms a frame. A fourth, from 1.7.x: `test_radio.py`'s
`test_filter_boxes_wrap_instead_of_cutting_their_words` measured the filter boxes
without the app's style sheet unless an earlier test in the same process had applied
it, so run alone (or first on a worker) it failed every time; it applies the theme
itself now. A third, from 1.6.8: `test_audit_net.py`'s
`test_a_cut_update_download_says_why_in_plain_words` switched the connection 0.3 s
after a timer started before the download, so on a slow runner (this repo's Windows
CI, once) the switch came first, the download went direct and couldn't look up the
proxy's own `slow.test`; the timer now starts once the download is open. A fifth,
from 1.8.0: `test_clipeditor.py`'s fixture waited for the Apps tab's first look at
the running programs by watching the lister's `_busy` flag, but the lister clears it
just before it hands the result over. On a slow runner (this repo's Linux CI, three
runs in a row, 2-4 different tests each time) that late "nothing running" arrived
mid-test and stopped the clip editor's capture or dropped the card. The fixture now
waits for the result itself and stops the tab's 1.5 s re-look (the tests say what's
running); a 2 ms delay put between the two broke 7-11 of its 16 tests, 0 after. A sixth, from 1.9.0: `test_uigc.py`'s
`test_a_cycle_is_never_collected_on_another_thread` expects `collect_due((1, 1, 1))` to
collect generation 2, but with automatic collection off the older generations' counts
only grow when a younger one is collected: after a test that ended on a full
collection (or as the first one, (n, 7, 0) here) they're 0 or 1 and only generation 0
is due, every time (failed one full run in two here). It sets the counts up itself now. A seventh, from 1.9.x (#28's conftest): `closed_port()` put a port number in `_CLOSED_PORTS` for good, and connections to those are refused at once; the system hands the number to later servers too, so now and then a test's own web server was refused (`test_net.py`'s `test_environment_proxies_dont_steer_the_proxy_opener`: "the proxy closed the connection", one full run in seven here). A port stops counting as closed once something listens on it (`tests/test_closed_ports.py`).
Not a test: `MainWindow` starts `load_triggers`' 50 ms timer while `_build_ui` runs,
then the splash's `pump()` runs pending events before `__init__` sets `_shut_down`; on a
slow PC (the Fedora VM, every start with the 1.9.1 AppImage) the timer fired first:
AttributeError, logged as a crash. `linux/ui.py` gives the class a `_shut_down = False`
default; upstream would set it before `_build_ui` (`tests/test_linux_ui.py` reproduces it).

## Checking on a real Linux desktop

`docs/LINUX-VM-TEST.md` is a ready prompt for Claude Code on a Windows PC: WSL 2 with
the AppImage, the cable on PulseAudio and PipeWire, the window, and a localhost
"call" (the Linux app's cable → Opus → the Windows desktop, pads pressed from Windows
through the Remote API), then a Fedora KDE VM for Wayland hotkeys and Discord.

`python tools/linux_audio_check.py` makes the cable, plays a quiet beep through the
real engine into "Onion Board Cable Input" and checks it comes out of "Onion Board
Cable Output" (what Discord hears). Nothing goes to the speakers. `--remove` takes a
cable it made away again. It waits for the recording to flow before it plays:
PulseAudio's null sink takes up to ~2 s to start feeding a new recording (a call in
progress isn't affected).

## Running the tests here

```
python -m pytest                      # QT_QPA_PLATFORM=offscreen comes from conftest
```

The whole suite runs on 4 workers (pytest-xdist, `-n auto` in pyproject, about 75 s
here); one or two files run in one process; `-n 0` turns the workers off.

The overlay preview's X11 check runs the app on a private Xvfb with Qt's xcb
plugin, which needs `libxcb-icccm4` and `libxcb-keysyms1` (skipped without them).

WSLg mounts `/tmp/.X11-unix` read-only, so Xvfb can't make its socket there
(`tests/xvfb.py` fails at once saying so). Run the tests in a mount namespace with
a tmpfs there, as yourself:

```
unshare -rm sh -c "mount -t tmpfs tmpfs /tmp/.X11-unix && \
  exec unshare -U --map-user=$(id -u) --map-group=$(id -g) -- python -m pytest"
```

The whole suite in one go no longer fits a WSL with 8 GB: each worker grows to about
2 GB over a few thousand tests, and once memory runs out the tests after that fail in
their set-up. Run it in a few parts instead (upstream's CI splits it into jobs too),
each part a fresh set of workers:

```
ls tests/test_*.py | split -n l/8 -d - /tmp/part-
for f in /tmp/part-*; do python -m pytest -n 3 $(cat $f); done
```

WSL's mirrored networking drops a connection to a closed loopback port instead of
refusing it, so tests that expect "connection refused" wait out their timeout there
(`test_customvoices.py::test_server_errors_say_what_happened` takes 60 s); a real
Linux refuses at once.

One full-suite run hung once (2026-10-06, at 96%, killed by the outer `timeout`
with no stacks); 17 full runs since haven't. Run the whole suite with
`--timeout 120` (pytest-timeout): a test stuck that long fails and prints every
thread's stack, so a repeat says where.

As root (containers), Chromium needs `QTWEBENGINE_DISABLE_SANDBOX=1` or the radio
globe test aborts the run. A machine whose own `https_proxy` / `no_proxy` are set can
fail `test_net.py`'s environment tests: unset them for the run.
