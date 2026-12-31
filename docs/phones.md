# Phones

[Back to the start](../README.md)

## A pretend phone

For testing calls without a phone or a Bluetooth adapter. BMW's Bluetooth programs talk to a pretend chip with a pretend phone near it, "Test iPhone".

| | Windows | Mac, Linux |
|---|---|---|
| Start | `iDrive with pretend phone.cmd` | `./emulator.sh start phone` |
| Buttons for calls | `Buttons.cmd` | on the page with iDrive |
| From a script | `python3 standins/bluetooth/fake-phone.py WORD`, as root in WSL | `./emulator.sh phone WORD` |

The words:

- `pair` once: in iDrive open M, Communication, Contacts, "Connect new telephone", then send the word and press Enter on OK. Close the emulator normally afterwards. From then on it connects by itself
- `ring`, `answer`, `dial`, `hangup`, `leave` (disconnect and stay away), `connect`

Ringing, accepting with the controller, the call screen, hanging up and calling out work, with BMW's ringtone on the PC's speakers (Windows). Not there: voices, contacts, music. Its pairing is in `/home/cpbuild/evo-fake-phone`; the lists of real phones are not touched. Log: `/home/cpbuild/evo-shots/fake-phone.log`.

## A real phone (Windows only)

**Double-click `iDrive with Bluetooth.cmd`.** It lends the PC's Bluetooth to iDrive. Windows has none meanwhile (headphones, mouse) and gets it back when the window closes. Once per PC, as administrator: `winget install usbipd`, then `usbipd bind --busid X` (number from `usbipd list`).

- Pair once: M, Communication, Contacts, "Connect new telephone". On the phone choose `EVOLUTION_GENIVI`, compare the numbers, press Enter on OK. After that the phone reconnects by itself.
- Music: 4, then the phone's name. Title, position and sound on the PC's speakers work (tested with an iPhone).
- Close the window with its X. BMW's software saves the phone only when the car switches off, which takes about 4 seconds here.
- Not working: the sound of calls (in the car it goes over a separate line of the Bluetooth chip), a microphone, BMW Apps such as Spotify (they need Apple's chip). Not tested: contacts, recent calls, messages.

Private data stays on the PC, outside this folder: paired phones with their keys in `/home/cpbuild/evo-root/mock/BT_DEVICE_LIST`, contacts in `/home/cpbuild/evo-root/var/local/data/PIM`. To forget the phone: "Manage mobile devices" in iDrive, or delete these. The Bluetooth programs' logs are only in memory; `bluetooth.log` leaves contents and keys out.
