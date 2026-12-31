# How it works

[Back to the start](../README.md)

BMW's programs run unchanged. They were made for a car, so everything they expect around them is replaced by a small stand-in:

```mermaid
flowchart LR
  You["Your keys or the buttons page"] --> car["car.py<br>pretends to be the car"]
  car <--> vmostd["vmostd (BMW)<br>passes the car's messages on"]
  vmostd <--> hmi["HmiMain3D (BMW)<br>iDrive itself"]
  plugin["Your plugin"] <--> hmi
  hmi --> gpu["shaders.c, virgl<br>pretend graphics chip"]
  gpu --> screen["show-all.c, Weston<br>the screen"]
```

BMW's programs are for an ARM processor. QEMU translates them while they run.

What happens at a start:

1. `standins/run.sh` unpacks the car's files if that hasn't happened yet, builds the stand-ins and prepares your add-ons
2. `evo-run.sh` makes a closed-off place with its own network, starts the pretend car, the screen and the sound
3. `standins/start-idrive.sh` starts BMW's programs in there, iDrive last

## Windows, Mac and Linux

`standins/get-tools.sh` installs the same tools everywhere: in WSL on Windows, in a Docker image on a Mac or Linux PC. `/home/cpbuild` holds everything that is made from the car's files; in Docker it is the volume `entrynav2-emulator`.

On Windows it draws on the PC's graphics card (NVIDIA if there is one): ARM programs have no driver for it, so they send their drawing commands to `virgl_test_server` on the PC side. About 40 pictures a second while moving, against 1 to 3 with the processor. `EVO_GPU=0` uses the processor. `FRAMES` in iDrive's log counts the pictures of each second.

In Docker the processor draws. `EVO_X=1` puts the screen on VNC, and the page of `panel.py` shows it with noVNC. Only this PC can reach both.

## The stand-ins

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
