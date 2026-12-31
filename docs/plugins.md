# Your own plugins

[Back to the start](../README.md)

iDrive loads plugins from `/home/cpbuild/evo-root/opt/hmi/data/ro/Plugins/<Name>`. Put yours there and start again. On a Mac or Linux PC that folder is inside Docker: `docker cp MyPlugin entrynav2-emulator:/home/cpbuild/evo-root/opt/hmi/data/ro/Plugins/`.

## Add-ons

If your plugin needs more, such as building it first or a program that runs next to it, make a folder for it and write its path in a file `addons.txt` next to the README, one per line. For example, with your add-on in a folder beside this one:

    ../MyPlugin/emulator

On a Mac or Linux PC the add-on must be somewhere in the folder that holds this repository: Docker sees nothing else. `EVO_ADDONS=0` starts without them. Two scripts in that folder are used if they exist:

| Script | When | It gets |
|---|---|---|
| `prepare.sh` | before each start, as root | `EVO_ROOT` (the copy of the car's software), `EVO_BUILD` (a folder for built files) |
| `start.sh` | when the screen is there. What it starts ends with the emulator | the same, `EVO_SHOTS_DIR` (for logs), and the screen as `WAYLAND_DISPLAY` |

The smallest useful `prepare.sh` copies your plugin into place:

```bash
#!/bin/bash
set -eu
cp -r "$(dirname "$0")/MyPlugin" "$EVO_ROOT/opt/hmi/data/ro/Plugins/"
```

A real one to look at: [Doom for iDrive](https://github.com/frozturk/evo-doom).

## Windows and sound

A program can open its own window with a number from `0x7ec00000` to `0x7ec000ff`, and place it with BMW's `LayerManagerControl`. Sound goes to the socket `/run/pc-sound`, see [pc-sound.py](../standins/pc-sound.py).
