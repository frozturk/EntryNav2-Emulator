# What we found out about BMW's software

Seen in the emulator and in the program files (software `202402191339`). Only what was needed so far.

## Messages between the parts of the car (MOST, through `vmostd`)

An address is block.instance.function, for example `E5.03.C47`. The kinds of message: 1 get, 2 start, 6 start with a handle, C answer or status, D answer with a handle, F error.

| Address | Meaning |
|---|---|
| `D1.02` | power is on |
| `E5.03`, `C46` / `C47` | controller: turn, push, tilt / buttons |
| `F1`, function 1, kind C, no data | the car is switching off. Only then do BMW's programs save paired phones |
| `03.00` | connection master, connects sound sources with the speakers |
| `F3.08` | stream manager, hands out sound channels |
| `22.02.005` | amplifier: list of what is out of order, after two zero bytes. No answer within 3 seconds after switching on: iDrive shows "No warning tones" |

The answer to a program inside the head unit must come from the car's address `0x101`, or it doesn't arrive.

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
