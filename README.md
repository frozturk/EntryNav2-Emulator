# EntryNav2 emulator

BMW's own iDrive software, running on a Windows PC. Not a copy of the design: the real programs from an EntryNav2 (EntryEvo) head unit, with stand-ins for the car around them.

![iDrive running on the PC](docs/idrive.webp)

| Main menu | Media/Radio |
|---|---|
| ![Main menu](docs/menu.png) | ![Media/Radio](docs/media-radio.png) |

- Controller, buttons and menus work, with the PC's keyboard
- Draws on the PC's graphics card, about 40 pictures a second
- A real phone can connect over the PC's Bluetooth and play music
- The car isn't needed while it runs, and iDrive has no access to the PC's network
- Your own iDrive plugins can be tried without a car

> **No BMW files are in this repository.** You copy them from your own car. Don't publish them: they belong to BMW, and the copy can contain your car's VIN. See the [disclaimer](#disclaimer).

## What you need

- Windows 11 with WSL 2, and a car with an EntryNav2 head unit that you can log in to over SSH
- An Ubuntu 24.04 in WSL, the Linux inside Windows, called `EntryNav2-Build`. BMW's programs are Linux programs and run in there. Create it once with `wsl --install -d Ubuntu-24.04 --name EntryNav2-Build` (if `--name` is unknown, run `wsl --update` first). Keep the name: the scripts use it
- In it: GCC 4.7 for ARM (`armhf`, from Debian Wheezy) as `/opt/cp-tools/gcc-4.7`, and QEMU's user mode as `/opt/armtools/usr/bin/qemu-arm-static`
- The other tools: run `standins/get-tools.sh` as root in that distribution
- The reference to Vita3K, for the shaders: `git submodule update --init` in this folder (about 20 MB)

There is no installer yet. So far this has run on one PC and one Mac, with the software of one car (F20, `201806271558`). Other versions may need changes.

## Copy the files from the car

Connect to the car once with `ssh`, so the computer knows its key (on a Mac, `en5` being the cable's port in `ifconfig`: `ssh -o ProxyCommand='nc -b en5 %h %p' root@169.254.1.0`). The login can be in a file `.env` one folder above this one, with `USERNAME=` and `PASSWORD=`. Then park, switch the ignition on, connect the cable, and:

    python -B copy_from_car.py plan
    python -B copy_from_car.py copy

`plan` only shows sizes and what would be skipped. `copy` shows the same, asks, then copies. Use `--skip /some/folder` to leave out something large. The script only reads from the car.

It never reads `/var`, `/home`, `/root` or `/mnt`, and skips keys, passwords, logs, map data and files over 300 MB. The skipped names are in `skipped.json`.

The files end up in `car-<date>/rootfs.tar.gz`. Extract it in Linux to `/home/cpbuild/evo-root`, with `tar --ignore-zeros -xzf`. Git ignores these files.

## Run iDrive

**Double-click `iDrive.cmd`.** The menu appears after 15 to 30 seconds. Close the window to stop everything.

| Key | iDrive controller |
|---|---|
| arrows | turn |
| Enter, space | push |
| W A S D | tilt up, left, down, right |
| M, Backspace, O | menu, back, options (buttons 1, 2, 3) |
| 4 | media; 5, 6 and 7 are the other direct buttons |

| Key | The car says |
|---|---|
| P | gear P, standing still (also at the start) |
| R | reverse: the parking sensors' view opens. It closes from 15 km/h, or in P |
| F | gear D, 50 km/h |
| C | a call begins or ends |

A key stays down as long as you hold it, and a held arrow key keeps turning.

**Or click: double-click `Buttons.cmd`** while iDrive runs. It opens a small window with the car's buttons, the round controller, the gears, how far away something behind the car is, and the pretend phone (see below). Only this PC can reach it.

iDrive's own pages and apps in its menu hear about gear, speed, engine speed and temperatures; only apps hear about the pretend calls. Vehicle settings and Vehicle status open, but the pretend car ignores what is changed there. Not there: fuel and trip data, navigation maps, cameras. iDrive itself makes no sound: in the car the amplifier makes the gongs.

## A real phone over Bluetooth

**Double-click `iDrive with Bluetooth.cmd`.** It lends the PC's Bluetooth to iDrive. Windows has none meanwhile (headphones, mouse) and gets it back when the window closes. Once per PC, as administrator: `winget install usbipd`, then `usbipd bind --busid X` (number from `usbipd list`).

- Pair once: M, Communication, Contacts, "Connect new telephone". On the phone choose `EVOLUTION_GENIVI`, compare the numbers, press Enter on OK. After that the phone reconnects by itself.
- Music: 4, then the phone's name. Title, position and sound on the PC's speakers work (tested with an iPhone).
- Close the window with its X. BMW's software saves the phone only when the car switches off, which takes about 4 seconds here.
- Not working: the sound of calls (in the car it goes over a separate line of the Bluetooth chip), a microphone, BMW Apps such as Spotify (they need Apple's chip). Not tested: contacts, recent calls, messages.

Private data stays on the PC, outside this folder: paired phones with their keys in `/home/cpbuild/evo-root/mock/BT_DEVICE_LIST`, contacts in `/home/cpbuild/evo-root/var/local/data/PIM`. To forget the phone: "Manage mobile devices" in iDrive, or delete these. The Bluetooth programs' logs are only in memory; `bluetooth.log` leaves contents and keys out.

## A pretend phone over Bluetooth

For testing calls without a phone or a Bluetooth adapter. BMW's Bluetooth programs talk to a pretend chip with a pretend phone near it, "Test iPhone". Install its library once, as root in WSL: `apt-get install python3-venv; python3 -m venv /home/cpbuild/bumble; /home/cpbuild/bumble/bin/pip install bumble==0.0.236`.

Double-click `iDrive with pretend phone.cmd` (or start `standins/run.sh` with `EVO_BT=fake`). `Buttons.cmd` has buttons for calls; scripts use `python3 standins/bluetooth/fake-phone.py WORD`:

- `pair` once, while iDrive shows "Connect new telephone"; press Enter on OK. Close the emulator normally afterwards. From then on it connects by itself
- `ring`, `answer`, `dial`, `hangup`, `leave` (disconnect and stay away), `connect`

Ringing, accepting with the controller, the call screen, hanging up and calling out work, with BMW's ringtone on the PC's speakers. Not there: voices, contacts, music. Its pairing is in `/home/cpbuild/evo-fake-phone`; the lists of real phones are not touched. Log: `/home/cpbuild/evo-shots/fake-phone.log`.

## Add your own plugin

iDrive loads plugins from `/home/cpbuild/evo-root/opt/hmi/data/ro/Plugins/<Name>`. Put yours there and start again.

If it needs more, make a folder for it and write its path in a file `addons.txt` here, one per line. `EVO_ADDONS=0` starts without them. Two scripts in that folder are used if they exist:

| Script | When | It gets |
|---|---|---|
| `prepare.sh` | before each start, as root in WSL | `EVO_ROOT` (the copy of the car's software), `EVO_BUILD` (a folder for built files) |
| `start.sh` | when the screen is there. What it starts ends with the emulator | the same, `EVO_SHOTS_DIR` (for logs), and the screen as `WAYLAND_DISPLAY` |

A program can open its own window with a number from `0x7ec00000` to `0x7ec000ff`, and place it with BMW's `LayerManagerControl`. Sound goes to the socket `/run/pc-sound`, see `standins/pc-sound.py`.

## Tools

In `tools`, run as root in WSL unless noted: `wsl -d EntryNav2-Build -u root --cd <this folder>\tools bash screens.sh ...`. Each file says at the top how to use it.

| Tool | For |
|---|---|
| `screens.sh "button 4" push -` | press keys in the running emulator and get one sheet with a picture of each step |
| `record.sh 20 FILE.webp` | record the screen as a moving picture, like the one above |
| `close.sh` | close the emulator properly, so a paired phone is saved |
| `sound-level.py` | record the PC's speakers for 15 seconds: loudness and gaps |
| `frame.sh`, `shader-info.py`, `check-shaders.sh`, `draw-shader.c` | wrong colours or missing parts: record one frame step by step, look into a shader, check all of them |
| `threads.sh 25` | iDrive hangs: what each thread is doing after 25 seconds |
| `start-bluetooth-only.sh` | start only BMW's Bluetooth, without iDrive |
| `hmi-code.py` (on Windows) | find functions in iDrive, read their code, see who calls them |
| `functions.sh`, `text-users.py` | the same for BMW's libraries, and for programs without function names |
| `record_car.py` (on Windows), `read-coding.c`, `listen.c`, `questions.sh`, `questions.py`, `values.c` | get from a real car what the emulator still makes up: its coding, BMW's call processing, and a recording of what the car tells iDrive. The recorder also asks the car for about 200 values, but only ones that BMW's own code reads the same way; a few, such as temperatures and engine speed, every 5 seconds. All three worked in a real car. What it gets is private |
| `test-copy-setup.sh`, `test-copy.py` | test `copy_from_car.py` against a small pretend car |

What we found out about BMW's messages is in [NOTES.md](NOTES.md).

## How it works

For tests without a window: `standins/run.sh` runs 45 seconds on an invisible screen (`EVO_SECONDS` sets how long, `EVO_SIZE=800x480` gives the small screen). `standins/press.py turn 1 push` presses keys from a script; `hold push` and `let push` press and let go; `gear R`, `speed 30`, `call on` and `parking on` (park assist) change what the car says, `behind 60` and `ahead 60` how many centimetres the parking sensors see (`off`: nothing), `engine 92 104`, `outside 7` and `revs 950` the coolant, oil and outside temperature and the engine speed. `key stop`, `key off`, `key on` and `key start` turn the engine and the ignition off and on, step by step as a car sent it. `tel` and `voice` are the keys on the wheel (`hold tel`, `let tel`); with `radio`, `othercall on` and `voicecontrol listens on` the car takes the sound. `standins/replay.py RECORDING 30` plays these from a car's recording, here 30 times faster. Pictures and the car's messages (`car.log`) land in `/home/cpbuild/evo-shots`, iDrive's log in `/home/cpbuild/evo-root/evo-out.log`. Only one emulator runs at a time.

On a Mac it runs in Docker, in an Ubuntu 24.04 container started with `--privileged` that has the same tools; mount the folder that holds this repository, and keep `/home/cpbuild/evo-root` in a volume. The processor draws there. `EVO_X=1` shows the screen through VNC, on the socket `/home/cpbuild/evo-shots/vnc` (needs `tigervnc-standalone-server`). Bluetooth isn't there, and there is no ready image yet.

It draws on the PC's graphics card (NVIDIA if there is one): ARM programs have no driver for it, so they send their drawing commands to `virgl_test_server` on the PC side. About 40 pictures a second while moving, against 1 to 3 with the processor. `EVO_GPU=0` uses the processor. `FRAMES` in iDrive's log counts the pictures of each second.

Real BMW programs: `HmiMain3D`, `vmostd`, `sd-daemon`, `PersistencyManager`, D-Bus. With Bluetooth also `evo_hli_socket` and `evo_genivi_bt` (Bluetooth itself), `btmbt` (connections), `btmtel` (telephone), `btmmo` (messages), `pimpim` (contacts), `vmostAuxInBT` (music).

| Stand-in | Replaces |
|---|---|
| `car.py` | `ipcvmost`, the link to the rest of the car: who is in the network, "power is on" (`D1.02`), the controller (`E5.03`, functions `C46` turn/push/tilt, `C47` buttons), the amplifier ("nothing is broken", `22.02`), and for Bluetooth music the connection master (`03.00`) and stream manager (`F3.08`). An add-on's own sound sources: `EVO_SOURCES="315=24.70.1 317=50.04.1+"` (connection = block.instance.source, `+`: pauses what plays), `EVO_REFUSE="318 319"` refuses each of these once; at the end it says "switching off" (`F1`, message 1). The car's own values (`05.00`: ignition, gear, speed, tyres and more) are what a real car answered while it stood in P; the chassis number and the mileage are made up. The parking sensors (`C0.03`) are as in that car; only the message that opens their view (`C22`) comes from reading BMW's code, and so does the clock's (`E0.01.515`), which shows this PC's time. Everything else iDrive asks for gets no answer |
| `ilm.c`, `show-all.c`, `window-control.c` | BMW's window manager and its `LayerManagerControl`; `show-all.c` also reads the keyboard |
| `make-coding.py`, `settings.c` | the car's coding and stored settings. With a coding from `record_car.py coding` in `recordings/`: that car's, so the menus show what it has. Without: BMW's `Rueko` defaults plus F20, no rear-seat screens and the iDrive 6 design (`HMI_ID_VERSION_id6_light`; `id5_plus_plus` is the older design with six small tiles). 1440x540 unless `EVO_SIZE` says otherwise, English, no driver profiles, and Apple's chip there but iAP not used, or BMW's player refuses iPhones |
| `make-shaders.py`, `shaders.c` | shaders compiled for the car's graphics chip (PowerVR SGX), translated instruction by instruction to GLSL. 1,709 of 1,728 are translated; the other 19 draw nothing (mostly energy flow and other models). `run.sh` prints them. The instruction patterns come from [Vita3K](https://github.com/Vita3K/Vita3K) |
| `pipelines.cpp` | nothing: it notes which shaders were prepared for the graphics card and prepares them all at the next start, so new pages open without a freeze (the first start after a change of the stand-ins is still slow) |
| `capture.c` | nothing: it counts frames and records one frame step by step into `/mock/frame` when `/mock/capture` exists, for finding wrong shaders |
| `vehicle.c` | the car's values for apps in the menu (`driving.gear`, `driving.speedActual`, `communication.callStatus0` and `1`, `sensors.PDCStatus`): passes on what `car.py` writes, through BMW's own function. The gears (1 N, 2 R, 3 P, 5 D), the speed and park assist (1 on, 2 off) look as in a real car; the form of the calls is assumed |
| `folders.c` | listing folders, which fails for 32-bit programs in QEMU |
| `log.c` | BMW's log service; prints iDrive's messages. `log-all.so` is the same for the Bluetooth programs |
| `pc-sound.py` | the car's speakers: plays what the programs send on the PC |
| `bluetooth/bridge.c` | the serial port of the car's Bluetooth chip (`/dev/ttyBT`): passes everything to the PC's adapter and answers the car chip's own commands itself |
| `bluetooth/asound.conf`, `to-speakers.c` | the car's sound outputs for BMW's own programs; everything goes to `pc-sound.py` |
| `panel.py`, `panel.html` | nothing: the window with buttons, passes clicks to `car.py` and `fake-phone.py` |
| `bluetooth/fake-phone.py` | the Bluetooth chip and a phone, for `EVO_BT=fake`; made with [Bumble](https://github.com/google/bumble) |
| `bluetooth/sound-limit.c` | the size of the sound buffer that the car's sound card would choose; without it BMW's phone program ends at the first ringtone |
| `bluetooth/lend.ps1` | nothing: it lends the PC's adapter to WSL and takes it back |
| `evo-run.sh` | the car's internal network (`vbr0.73`, `vbr0.77`), `/sys`, `/dev` |

Changed in the unpacked copy: `evo_genivi_bt` and `evo_hli_socket` (moved to `arm/`, scripts start them), `evo.cfg.*` (port and chip; BMW's are kept as `.bmw`), `nohup` (a script), `HmiMain3D.evo` (only the loader path), `LayerManagerControl` (BMW's is kept as `.bmw`), shell tools point to `busybox.pc`, `SomeIP-SD.sh` always answers "up".

## Disclaimer

This is a private hobby project for learning and for testing your own plugins. It is not affiliated with, authorised, sponsored or endorsed by Bayerische Motoren Werke AG (BMW) or any of its suppliers.

"BMW" and "iDrive" are trademarks of Bayerische Motoren Werke AG. All other product and company names are trademarks of their owners. They are used here only to say what the project works with.

The repository contains no BMW programs, keys or activation codes, and doesn't unlock any paid function. The pictures show BMW's software running, only to illustrate the project. You are responsible for having the right to copy and use the software of your car.

Use it at your own risk, without any warranty. Working on a car's head unit can damage it or void its warranty.

## License

[MIT](LICENSE). BMW's software, and the pictures of it in `docs`, belong to BMW and are not covered.

The folder `vita3k` is only a reference to [Vita3K](https://github.com/Vita3K/Vita3K), a separate project under the GPL (version 2 or later). None of its code is in this repository. The shader translator reads the instruction patterns of the graphics chip from one of its files. Thanks to the Vita3K team for working them out.
