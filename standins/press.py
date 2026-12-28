"""Use the iDrive controller of the running emulator, as root in WSL: python3 press.py turn 1 push button 2
turn N (minus: left), push, up, down, left, right, button 1-7, hold or let before one of these: only down or up,
gear P/R/N/D, speed KMH, engine COOLANT OIL (temperatures), outside CELSIUS, revs N, key stop/off/on/start (the engine and the ignition, as a car sends them), call on/off/switch, tel, voice (the wheel's keys, also with hold or let), radio, othercall on/off, voicecontrol listens/speaks on/off (the car takes the sound), parking on/off (park assist), behind/ahead CENTIMETRES or off (parking sensors), say BLOCK INSTANCE FUNCTION DATA (hex)"""
import socket
import sys

socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM).sendto(' '.join(sys.argv[1:]).encode(), '/home/cpbuild/evo-shots/keys')
