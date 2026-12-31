# Testing and tools

[Back to the start](../README.md)

## Press keys from a script

On a Mac or Linux PC: `./emulator.sh press WORDS`. In Windows, as root in WSL: `python3 standins/press.py WORDS`. The words are the same:

| Words | What happens |
|---|---|
| `turn 1`, `turn -2`, `push`, `up`, `down`, `left`, `right` | the controller |
| `button 1` to `button 7` | menu, back, options, then the direct buttons |
| `hold push`, `let push` | press and let go, for a long press |
| `tel`, `voice` | the keys on the wheel, also with `hold` and `let` |
| `gear R`, `speed 30`, `revs 950` | gear, km/h, engine speed |
| `behind 60`, `ahead 60`, `behind off` | how many centimetres the parking sensors see, or nothing |
| `parking on` | park assist |
| `engine 92 104`, `outside 7` | coolant and oil, outside temperature |
| `key stop`, `key off`, `key on`, `key start` | the engine and the ignition, step by step as a car sent it |
| `call on` | a call, for apps in the menu |
| `radio`, `othercall on`, `voicecontrol listens on` | the car takes the sound |

Several can follow each other: `turn 2 push`. `standins/replay.py RECORDING 30` plays them from a car's recording, here 30 times faster.

## Run without a window

`standins/run.sh` runs 45 seconds on an invisible screen. These settings go in front of it, or in front of `./emulator.sh start`:

| Setting | |
|---|---|
| `EVO_SIZE=800x480` | the small screen, instead of 1440x540 |
| `EVO_ADDONS=0` | without your add-ons |
| `EVO_SECONDS=300` | how long it runs |
| `EVO_GPU=0` | draw with the processor only |

## Where the results are

| | |
|---|---|
| `/home/cpbuild/evo-shots` | a picture every few seconds, and `car.log`, the car's messages |
| `/home/cpbuild/evo-root/evo-out.log` | iDrive's log. `FRAMES` counts the pictures of each second |

On a Mac or Linux PC `./emulator.sh logs` copies them out of Docker, also after a crash.

## Tools

They are in the folder `tools`. Each file says at the top how to use it.

- **Windows:** as root in WSL, unless noted: `wsl -d EntryNav2-Build -u root --cd <this folder>\tools bash screens.sh ...`
- **Mac, Linux:** `./emulator.sh shell` opens a shell in that folder, then `bash screens.sh ...`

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

What we found out about BMW's messages is in [NOTES.md](../NOTES.md).
