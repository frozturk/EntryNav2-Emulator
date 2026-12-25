# What we found out about BMW's software

Seen in the emulator and in the program files (software `201806271558`). Only what was needed so far.

## Messages between the parts of the car (MOST, through `vmostd`)

An address is block.instance.function, for example `E5.03.C47`. The kinds of message: 1 get, 2 start, 6 start with a handle, C answer or status, D answer with a handle, F error.

| Address | Meaning |
|---|---|
| `D1.02` | power is on |
| `05.00.224` | ignition key. No answer within 5 seconds after the start: iDrive goes on without it, that much later |
| `05.00.21F` | three bytes: ignition (10 on, 12 and 13 while the engine starts), engine (5 off, 7 running, 8 driving), 13. Without it My Vehicle's pages stay grey |
| `05.00.228` | gear: 1 N, 2 R, 3 P, from 5 on D, counting up with the gear |
| `05.00.621` / `CD0` / `CB8` | speed x 64 / engine speed x 4 / coolant and oil, each + 48. They fit a recorded drive, not compared with the car's displays |
| `C0.03.C27` | parking sensors: `A0` on (from reverse until 15 km/h), `20` off |
| `C0.03.C26` / `C25` | distances behind / ahead in centimetres, six bytes from left to right: outer corner, corner, two in the middle, corner, outer corner. `FD` nothing near, `FE` no sensor |
| `C0.03.C22` | opens the parking view: which one (bits: 1 only sensors, 2 from above, 4 rear camera), then 1 show or 0 close. From BMW's code, not seen in a car |
| `E0.01.515` | time and date, from the instrument cluster: 2 bytes `00`, status (bits: 1 valid, 2 summer time), hour, minute, second, day, weekday (Monday: 1), month, year (2 bytes). iDrive's clock only shows what this says. From BMW's code, not seen in a car. BMW's `TimeServer` would set the PC's clock, so it does not run here |
| `E5.03`, `C46` / `C47` | controller: turn, push, tilt / buttons |
| `F1`, function 1, kind C, no data | the car is switching off. Only then do BMW's programs save paired phones |
| `03.00` | connection master, connects sound sources with the speakers |
| `F3.08` | stream manager, hands out sound channels |
| `22.02.005` | amplifier: list of what is out of order, after two zero bytes. No answer within 3 seconds after switching on: iDrive shows "No warning tones" |

The answer to a program inside the head unit must come from the car's address `0x101`, or it doesn't arrive.

### Who gets a message

Read from the code of `vmostd` and checked in the emulator:

- A program that joins a block ("shadow") hears about it. If another program here listens to that block already, nothing goes out to the car. The first one to join, and the last one to leave, are announced to the car.
- `vmostd.conf` has `EnableFunctionBasedFiltering`: a program gets news of a function only after it has sent a message for that function itself, such as a get. It isn't exact: block + function decide on one of 256 slots, and an open slot lets everything through that falls into it. Block `05` has slots of its own. Blocks `01`, `F0` to `FF` and the network master `02.00` are not filtered.
- Operation 1 means "get" for a value, but "abort" for an action, and iDrive subscribes to both. BMW's `libhmil6services.so` tells them apart: a value's class has `get()`, an action's `startResult()` or `startResultAck()`. `tools/questions.sh` uses that.
- Joining `FF.FF` means every block. That request goes out to the car; what the car does with it isn't known.

## How Bluetooth music gets to the speakers

1. iDrive asks `03.00`, function `053`, for connection `00c7` (kind 6, with a handle).
2. The connection master tells the player `24.0e`, function `101`, to get ready (kind 2, data 1).
3. The player asks `f3.08`, function `200`, for channels and gets four channel numbers.
4. The player answers `101`; the connection master sends `103` (kind 2, data 1 2), and the player answers that.
5. The connection master answers iDrive (`053`, kind D) and sends the new table `03.00.c03`: `00 00 | 00c7 02`.

## Bluetooth

- `evo_hli_socket` and `evo_genivi_bt` are Bluetooth itself, `btmbt` looks after connections, `vmostAuxInBT` plays music.
- The player accepts an iPhone without Apple's own link only when the coding says `API_APPLE_AUTH_CHIP_ON_OFF` = 1 and `ENT_BTAS_IAP` = 0.
- Coding blocks must be returned in their full length (149 bytes), filled up with zeros.

## Wi-Fi

- The software has drivers only for the built-in TI chip (`wl18xx`), none for USB Wi-Fi sticks. The kernel is 3.12.25 and accepts unsigned modules, but they must match it exactly.
- Drivers for USB network cable adapters are there (ASIX AX88772 family, AX88179/178A) but are on BMW's blocklist (`/etc/modprobe.d/security.conf`), so they don't load by themselves.
