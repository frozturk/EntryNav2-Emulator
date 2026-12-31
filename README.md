# EntryNav2 emulator

BMW's own iDrive software, running on your computer. Not a copy of the design: the real programs from an EntryNav2 (EntryEvo) head unit, with stand-ins for the car around them. Use it to try your own iDrive plugins without sitting in the car.

![iDrive running on the PC](docs/idrive.webp)

| | Windows | Mac | Linux |
|---|---|---|---|
| Runs in | WSL 2 | Docker | Docker, not tried yet |
| Pictures a second while moving | about 40, on the graphics card | a few, on the processor | a few, on the processor |
| Controller, buttons, menus, parking view | yes | yes | yes |
| Pretend phone for calls | yes | yes | yes |
| Sound | yes | no | no |
| Real phone over Bluetooth | yes | no | no |

> **No BMW files are in this repository.** You copy them from your own car. Don't publish them: they belong to BMW, and the copy can contain your car's VIN. See the [disclaimer](#disclaimer).

## What you need

- A car with an EntryNav2 head unit that you can already log in to over SSH, and a network cable to it (ENET, OBD to Ethernet)
- About 10 GB of free space
- [Git](https://git-scm.com/downloads) and [Python 3](https://www.python.org/downloads/)
- **Windows 11**, or a **Mac** or Linux PC with [Docker Desktop](https://docs.docker.com/get-started/get-docker/)

So far this has run with the software of one car (F20, `201806271558`). Other versions may need changes.

## Set it up

Get this repository first:

    git clone https://github.com/frozturk/EntryNav2-Emulator.git

If the car's login needs a password, put it in a file called `.env` in the folder *above* `EntryNav2-Emulator`:

    USERNAME=root
    PASSWORD=your password

Then three steps, each only once except the last:

| | Windows: double-click | Mac, Linux: in a terminal, in this folder |
|---|---|---|
| **1. Install the tools.** At home, needs the internet | `Setup.cmd` | `./emulator.sh setup` |
| **2. Copy iDrive from the car.** Parked, ignition on, cable connected | `Copy from car.cmd` | `./emulator.sh copy` |
| **3. Start iDrive.** No car needed any more | `iDrive.cmd` | `./emulator.sh start` |

**Step 2** shows what it would copy and asks before it starts. It only reads from the car. It never reads `/var`, `/home`, `/root` or `/mnt`, where personal data is, and skips keys, passwords, logs, map data and files over 300 MB. The first time it also asks whether to trust the car: type `yes`. The copy is in a folder `car-<date>` here, which Git ignores.

**Step 3** takes about a minute the first time, because it unpacks the copy and builds the stand-ins. Later it takes about half of that.

## Use it

On Windows iDrive has its own window, and `Buttons.cmd` opens a second one with the car's buttons. On a Mac both are on one page in the browser: <http://localhost:8770>. Click on iDrive's picture before you use the keyboard.

![Buttons and iDrive in the browser](docs/browser.png)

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
| C | a call begins or ends (only apps in the menu hear about it) |

A key stays down as long as you hold it, and a held arrow key keeps turning.

**To stop,** close iDrive's window on Windows. On a Mac: `./emulator.sh stop`. `./emulator.sh` alone lists everything else it can do.

Not there: fuel and trip data, navigation maps, cameras. Vehicle settings open, but the pretend car ignores what you change. iDrive itself makes no sound: in the car the amplifier makes the gongs.

## If something goes wrong

| You see | Do this |
|---|---|
| `No connection over the cable` | Switch the ignition on, wait a few seconds, try again. The cable must be directly in the computer or its adapter |
| `Could not log in to the car` | Check `.env`. SSH must already be open on the head unit |
| `There are no files from a car yet` | Step 2 is missing, or was cut off: run it again |
| `The tools are missing` | Run step 1 again. It continues where it stopped |
| `Docker is not running` | Start Docker Desktop, wait until it says it is running |
| `the emulator is already running` | Only one can run. Close the other one first |
| `iDrive did not start` | `./emulator.sh logs` saves everything it wrote. `evo-root/evo-out.log` is iDrive's own log |
| An add-on breaks the start | Mac, Linux: `EVO_ADDONS=0 ./emulator.sh start` starts without them |

**To begin again with a new copy from the car:** on a Mac or Linux PC `docker rm -f entrynav2-emulator`, then `docker volume rm entrynav2-emulator`. On Windows delete `/home/cpbuild/evo-root` in WSL. Both also forget what you installed into iDrive and its settings. The newest complete copy is unpacked at the next start.

## More

| | |
|---|---|
| [Your own plugins](docs/plugins.md) | put a plugin into iDrive, build it at each start |
| [Phones](docs/phones.md) | calls with a pretend phone, music from a real one |
| [Testing and tools](docs/testing.md) | press keys from scripts, take pictures, find out why something is wrong |
| [How it works](docs/how-it-works.md) | what is real, what is pretended, and how it fits together |
| [Notes](NOTES.md) | what we found out about BMW's messages |

## Disclaimer

This is a private hobby project for learning and for testing your own plugins. It is not affiliated with, authorised, sponsored or endorsed by Bayerische Motoren Werke AG (BMW) or any of its suppliers.

"BMW" and "iDrive" are trademarks of Bayerische Motoren Werke AG. All other product and company names are trademarks of their owners. They are used here only to say what the project works with.

The repository contains no BMW programs, keys or activation codes, and doesn't unlock any paid function. The pictures show BMW's software running, only to illustrate the project. You are responsible for having the right to copy and use the software of your car.

Use it at your own risk, without any warranty. Working on a car's head unit can damage it or void its warranty.

## License

[MIT](LICENSE). BMW's software, and the pictures of it in `docs`, belong to BMW and are not covered.

The folder `vita3k` is only a reference to [Vita3K](https://github.com/Vita3K/Vita3K), a separate project under the GPL (version 2 or later). None of its code is in this repository. The shader translator reads the instruction patterns of the graphics chip from one of its files. Thanks to the Vita3K team for working them out.
