"""A pretend iPhone for iDrive's Bluetooth, without a Bluetooth adapter: the chip behind the car's serial port, and a phone
that is near it. Needs Bumble (Google's Bluetooth library) in /home/cpbuild/bumble, see get-tools.sh.
  fake-phone.py run FILE_FOR_PORT_NAME LOG     (evo-run.sh does this for EVO_BT=fake)
  fake-phone.py pair | connect | ring | answer | dial | hangup | leave      tell the running phone what to do
Calls also work without the Bluetooth connection (after leave): then only an add-on with a pretend CarPlay iPhone sees them,
in the file CALL: none, ringing, dialing or active.
Name, number and keys are made up."""
import asyncio
import logging
import os
import pty
import socket
import struct
import sys
import tty

KEYS, CAR_KEYS, CALL = '/home/cpbuild/evo-shots/phone-keys', '/home/cpbuild/evo-shots/keys', '/home/cpbuild/evo-shots/call'
HOME = '/home/cpbuild/evo-fake-phone'  # its own pairing, apart from real phones
if sys.argv[1] != 'run':
    socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM).sendto(' '.join(sys.argv[1:]).encode(), KEYS)
    sys.exit()

from bumble import hci, hfp, rfcomm
from bumble.controller import Controller
from bumble.core import PhysicalTransport
from bumble.device import Device, DeviceConfiguration
from bumble.host import Host
from bumble.link import LocalLink
from bumble.pairing import PairingConfig, PairingDelegate
from bumble.transport.common import AsyncPipeSink, StreamPacketSink, StreamPacketSource

CAR, PHONE = '02:00:00:00:CA:12', '02:00:00:00:1F:0E'
NAME, NUMBER = 'Test iPhone', '+15550100'
log = logging.getLogger('phone')


def handle_of(p):
    return p[:2]


# Commands Bumble's chip doesn't know, by number: what to answer after "done". The other unknown ones get only "done".
ANSWERS = {
    0x0c12: lambda p: b'\0\0', 0x0c19: lambda p: b'\0', 0x0c37: handle_of, 0x080d: handle_of,
    0x0c42: lambda p: b'\0', 0x0c44: lambda p: b'\0', 0x0c46: lambda p: b'\0', 0x0c57: lambda p: bytes(32),
    0x1403: lambda p: p[:2] + b'\xff', 0x1405: lambda p: p[:2] + b'\0',
}


class Chip(Controller):
    # what a usual chip can do: everything for phones, and "simple pairing" with a number to compare
    lmp_features = hci.LmpFeatureMask(int.from_bytes(bytes.fromhex('ffff8ffedbff5b87'), 'little'))
    acl_data_packet_length, total_num_acl_data_packets = 1021, 8

    def raw(self, event, data):
        self.host.on_packet(bytes([4, event, len(data)]) + data)

    def on_hci_command_packet(self, command):
        name = f'on_{command.name.lower()}'
        if command.op_code == 0x0c35:  # "I have room again" gets no answer
            return
        if hasattr(self, name):
            if self.name == 'car':
                log.debug('car %04x', command.op_code)
            return super().on_hci_command_packet(command)
        extra = b'' if command.op_code >> 10 == 0x3f else ANSWERS.get(command.op_code, lambda p: b'')(bytes(command)[4:])
        log.info('%s %04x answered here', self.name, command.op_code)
        self.raw(0x0e, struct.pack('<BHB', 1, command.op_code, 0) + extra)

    # A phone that has left doesn't answer; a real chip gives up after 5 seconds.
    def on_hci_create_connection_command(self, command):
        far = self.link.find_classic_controller(command.bd_addr)
        if far is not None and not getattr(far, 'away', False):
            return super().on_hci_create_connection_command(command)
        self._send_hci_command_status(hci.HCI_COMMAND_STATUS_PENDING, command.op_code)
        asyncio.get_running_loop().call_later(5, self.no_answer, command.bd_addr)

    def no_answer(self, address):
        if address not in self.classic_connections:  # it can have come back and connected by itself
            self.raw(3, struct.pack('<BH6sBB', 4, 0, bytes(address), 1, 0))

    def other(self, connection):
        return next(c for c in self.link.controllers if c.public_address == connection.peer_address)

    # Both sides are asked for their saved key first, like by a real chip; Bumble's would always pair again.
    def on_hci_authentication_requested_command(self, command):
        connection = self.find_classic_connection_by_handle(command.connection_handle)
        if connection is None:
            return super().on_hci_authentication_requested_command(command)
        self._send_hci_command_status(hci.HCI_COMMAND_STATUS_PENDING, command.op_code)
        self.ask_key(connection, first=True)

    def ask_key(self, connection, first):
        connection.asked_first = first
        self.send_hci_packet(hci.HCI_Link_Key_Request_Event(bd_addr=connection.peer_address))

    def on_hci_link_key_request_reply_command(self, command):
        connection = self.classic_connections[command.bd_addr]
        connection.key = bytes(command.link_key)
        far = self.other(connection)
        if connection.asked_first:
            far.ask_key(far.classic_connections[self.public_address], first=False)
        else:
            far.compare_key(self.public_address, connection.key)
        return hci.HCI_StatusAndAddressReturnParameters(status=0, bd_addr=command.bd_addr)

    def on_hci_link_key_request_negative_reply_command(self, command):
        connection = self.classic_connections[command.bd_addr]
        if connection.asked_first:
            return super().on_hci_link_key_request_negative_reply_command(command)
        self.other(connection).compare_key(self.public_address, None)
        return hci.HCI_StatusAndAddressReturnParameters(status=0, bd_addr=command.bd_addr)

    def compare_key(self, address, key):
        connection = self.classic_connections[address]
        status = 0 if key == connection.key else hci.HCI_ErrorCode.PIN_OR_KEY_MISSING_ERROR
        log.info('%s: saved key %s', self.name, 'fits' if not status else 'not known to the other side')
        self.send_hci_packet(hci.HCI_Authentication_Complete_Event(status=status, connection_handle=connection.handle))

    def on_hci_set_connection_encryption_command(self, command):
        connection = self.find_classic_connection_by_handle(command.connection_handle)
        self._send_hci_command_status(hci.HCI_COMMAND_STATUS_PENDING, command.op_code)
        far = self.other(connection).classic_connections[self.public_address]
        for chip, handle in ((self, connection.handle), (self.other(connection), far.handle)):
            chip.raw(8, struct.pack('<BHB', 0, handle, command.encryption_enable))


class Answers(PairingDelegate):
    async def compare_numbers(self, number, digits):
        log.info('pairing number %0*d, accepted on the phone', digits, number)
        return True


class Calls(hfp.AgProtocol):
    """What a phone says about calls (Hands-Free Profile, phone side)."""

    def _read_at(self, data):
        log.debug('car says %r', bytes(data))
        super()._read_at(data)

    def send_response(self, response):
        log.debug('phone says %r', response)
        super().send_response(response)

    def _on_cnum(self):
        self.send_response(f'+CNUM: ,"{NUMBER}",145,,4')
        self.send_ok()

    def _on_cops(self, *_):
        self.send_ok()

    def _on_cops_read(self):
        self.send_response('+COPS: 0,0,"Test network"')
        self.send_ok()

    def _on_creg_read(self):
        self.send_response('+CREG: 0,1')
        self.send_ok()

    def _on_cgmi(self):
        self.send_response('Apple Inc.')
        self.send_ok()

    def _on_cgmm(self):
        self.send_response('iPhone')
        self.send_ok()

    def _on_nrec(self, *_):
        self.send_ok()

    def caller(self):  # with quotes, which Bumble leaves out
        self.send_response(f'+CLIP: "{self.calls[0].number}",145')

    def _on_xapl(self, *_):
        self.send_response('+XAPL=iPhone,7')
        self.send_ok()


I = hfp.AgIndicator


class Phone:
    def __init__(self, link):
        self.chip = Chip('phone', link=link, public_address=PHONE)
        self.device = Device(config=DeviceConfiguration(name=NAME, address=hci.Address(PHONE), class_of_device=0x7A020C, classic_enabled=True, le_enabled=False,
                             keystore=f'JsonKeyStore:{HOME}/phone-keys.json'), host=Host(self.chip, AsyncPipeSink(self.chip)))
        self.device.pairing_config_factory = lambda _: PairingConfig(delegate=Answers(PairingDelegate.IoCapability.DISPLAY_OUTPUT_AND_YES_NO_INPUT))
        self.settings = hfp.AgConfiguration(
            supported_ag_features=[hfp.AgFeature.THREE_WAY_CALLING, hfp.AgFeature.REJECT_CALL, hfp.AgFeature.ENHANCED_CALL_STATUS,
                                   hfp.AgFeature.ENHANCED_CALL_CONTROL, hfp.AgFeature.EXTENDED_ERROR_RESULT_CODES, hfp.AgFeature.IN_BAND_RING_TONE_CAPABILITY],
            supported_ag_indicators=[], supported_hf_indicators=[],
            supported_ag_call_hold_operations=[hfp.CallHoldOperation.RELEASE_ALL_HELD_CALLS, hfp.CallHoldOperation.HOLD_ALL_ACTIVE_CALLS],
            supported_audio_codecs=[hfp.AudioCodec.CVSD])
        self.calls = self.ringing = self.dialing = None
        self.info, self.values, self.following = None, {}, False  # the call and its indicators, also while there is no connection
        self.set_state('none')

    async def start(self):
        await self.device.power_on()
        rfcomm.Server(self.device).listen(self.car_opens_calls, 8)
        self.device.sdp_service_records = {0x10001: hfp.make_ag_sdp_records(0x10001, 8, self.settings, hfp.ProfileVersion.V1_7)}
        self.device.on('connection', self.connected)
        await self.device.set_connectable(True)
        await self.device.set_discoverable(True)

    def connected(self, connection):
        log.info('connected with the car')
        connection.on('disconnection', self.gone)

    def gone(self, reason):
        log.info('disconnected (%02x)', reason)
        self.calls, self.following = None, False
        self.tell_car('off')

    def car_opens_calls(self, channel):
        self.settings.supported_ag_indicators = [
            hfp.AgIndicatorState.service(), hfp.AgIndicatorState.call(), hfp.AgIndicatorState.callsetup(), hfp.AgIndicatorState.callheld(),
            hfp.AgIndicatorState.signal(), hfp.AgIndicatorState.roam(), hfp.AgIndicatorState.battchg()]
        self.calls = c = Calls(channel, self.settings)
        for state in c.ag_indicators:
            state.current_status = {I.SERVICE: 1, I.SIGNAL: 4, I.BATTERY_CHARGE: 5, **self.values}.get(state.indicator, 0)
        if self.info:  # a call that began without the car
            c.calls = [self.info]
            self.tell_car('on')
        c.on('slc_complete', self.followed)
        c.on('answer', self.answer)
        c.on('hang_up', self.hangup)
        c.on('dial', self.dial)

    def followed(self):
        log.info('the car follows calls now')
        self.following = True

    def set_state(self, state):
        self.state = state
        with open(CALL + '.new', 'w') as f:
            print(state, file=f)
        os.replace(CALL + '.new', CALL)
        log.info('call: %s', state)

    def tell_car(self, value):
        """The car's own "a call is on" for apps in iDrive's menu. In the car the telephone sets it; here car.py does."""
        try:
            socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM).sendto(f'call {value}'.encode(), CAR_KEYS)
        except OSError as e:
            log.info('car.py not told: %s', e)

    # one call at a time
    def call(self, outgoing, status, number=NUMBER):
        self.info = hfp.CallInfo(1, hfp.CallInfoDirection(0 if outgoing else 1), status, hfp.CallInfoMode.VOICE, hfp.CallInfoMultiParty.NOT_IN_CONFERENCE, number, 145)
        if self.calls:
            self.tell_car('on')
            self.calls.calls = [self.info]

    def indicate(self, *values):
        self.values.update(values)
        for indicator, value in values if self.calls else ():
            if next(s for s in self.calls.ag_indicators if s.indicator == indicator).current_status != value:
                self.calls.update_ag_indicator(indicator, value)

    def ring(self):
        if self.state != 'none':
            return
        self.set_state('ringing')
        self.call(False, hfp.CallInfoStatus.INCOMING)
        self.indicate((I.CALL_SETUP, 1))

        async def every_3_s():
            while True:
                if self.calls and self.following:
                    self.calls.send_ring()
                    self.calls.caller()
                await asyncio.sleep(3)
        self.ringing = asyncio.create_task(every_3_s())

    def stop_ringing(self):
        if self.ringing:
            self.ringing.cancel()
        self.ringing = None

    def answer(self):
        self.stop_ringing()
        if self.state not in ('ringing', 'dialing'):
            return
        if self.dialing:
            self.dialing.cancel()
        self.set_state('active')
        self.info.status = hfp.CallInfoStatus.ACTIVE
        self.indicate((I.CALL, 1), (I.CALL_SETUP, 0))

    def dial(self, number=NUMBER):
        async def the_other_side():
            self.indicate((I.CALL_SETUP, 2))
            await asyncio.sleep(1)
            self.info.status = hfp.CallInfoStatus.ALERTING
            self.indicate((I.CALL_SETUP, 3))
            await asyncio.sleep(3)
            self.answer()
        if self.state != 'none':
            return
        self.set_state('dialing')
        self.call(True, hfp.CallInfoStatus.DIALING, number.rstrip(';'))
        self.dialing = asyncio.create_task(the_other_side())

    def hangup(self):
        self.stop_ringing()
        if self.dialing:
            self.dialing.cancel()
        self.set_state('none')
        self.info = None
        if self.calls:
            self.tell_car('off')
            self.calls.calls = []
        self.indicate((I.CALL, 0), (I.CALL_SETUP, 0))

    async def connect(self):
        self.chip.away = False
        if self.device.connections:
            return
        connection = await self.device.connect(CAR, transport=PhysicalTransport.BR_EDR)
        try:
            try:
                await connection.authenticate()
            except hci.HCI_Error as e:
                if e.error_code != hci.HCI_ErrorCode.PIN_OR_KEY_MISSING_ERROR:
                    raise
                await self.device.keystore.delete_all()  # the car has forgotten this phone
                await connection.authenticate()
            await connection.encrypt()
        except Exception:
            if connection in self.device.connections.values():  # or the next try would find it and do nothing
                await connection.disconnect()
            raise
        log.info('connection is encrypted')

    pair = connect

    async def leave(self):
        self.chip.away = True
        for connection in list(self.device.connections.values()):
            await connection.disconnect()

    async def do(self, what):
        try:
            done = getattr(self, what)()
            if done is not None:
                await done
        except Exception:
            log.exception('%s failed', what)


async def serial_port(name_file):
    ours, theirs = pty.openpty()  # theirs stays open, so the port survives BMW's side closing it
    tty.setraw(ours)
    tty.setraw(theirs)
    os.chmod(os.ttyname(theirs), 0o666)
    loop = asyncio.get_running_loop()
    _, source = await loop.connect_read_pipe(StreamPacketSource, os.fdopen(ours, 'rb', closefd=False))
    writer, _ = await loop.connect_write_pipe(asyncio.BaseProtocol, os.fdopen(ours, 'wb', closefd=False))
    with open(name_file, 'w') as f:
        print(os.ttyname(theirs), file=f)
    return source, StreamPacketSink(writer), theirs


async def main(name_file):
    link = LocalLink()
    source, sink, _keep = await serial_port(name_file)
    car = Chip('car', host_source=source, host_sink=sink, link=link, public_address=CAR)
    phone = Phone(link)
    await phone.start()
    keys = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM | socket.SOCK_NONBLOCK)
    if os.path.exists(KEYS):
        os.unlink(KEYS)
    keys.bind(KEYS)
    log.info('%s and phone ready', car.name)
    while True:
        what = (await asyncio.get_running_loop().sock_recv(keys, 100)).decode()
        if what in ('pair', 'connect', 'ring', 'answer', 'dial', 'hangup', 'leave'):
            log.info('told to %s', what)
            asyncio.create_task(phone.do(what))


logging.basicConfig(filename=sys.argv[3], filemode='w', level=logging.INFO, format='%(asctime)s.%(msecs)03d %(name)s: %(message)s', datefmt='%H:%M:%S')
log.setLevel(logging.DEBUG)
asyncio.run(main(sys.argv[2]))
