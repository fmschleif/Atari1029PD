"""Bounded standard-rate SIO host transactions, without automatic retries."""
import time

ACK, NAK, COMPLETE, ERROR = 0x41, 0x4e, 0x43, 0x45
EXPECTED_STATUS = bytes.fromhex('00001429')


def checksum(data):
    value = 0
    for byte in data:
        value += byte
        value = (value & 255) + (value >> 8)
    return value


class SIOError(RuntimeError):
    def __init__(self, phase, message, ambiguous=False):
        super().__init__(f'{phase}: {message}')
        self.phase = phase
        self.ambiguous = ambiguous


class SIOHost:
    def __init__(self, wire, log, completion_timeout=30.0, sleep=time.sleep):
        self.wire, self.log = wire, log
        self.completion_timeout = completion_timeout
        self.sleep = sleep
        self.number = 0
        self.failed = False

    def expect(self, value, phase, timeout=.25, ambiguous=False):
        raw = self.wire.read_exact(1, timeout, phase)
        if raw[0] != value:
            name = 'NAK' if raw[0] == NAK else 'ERROR' if raw[0] == ERROR else 'unerwartetes Byte'
            raise SIOError(phase, f'{name} ${raw[0]:02X}, erwartet ${value:02X}', ambiguous)

    def transact(self, command, aux1=0x4e, aux2=0, payload=b'', address=0x40):
        if self.failed:
            raise SIOError('session', 'Nach Fehler keine weiteren Befehle; neuen Test bewusst starten')
        if address not in (0x40, 0x45):
            raise ValueError('Nur Druckeradressen $40/$45 erlaubt')
        if not ((command == 0x53 and not payload) or (command == 0x57 and len(payload) == 40)):
            raise ValueError('Nur Status oder genau 40 Druckdatenbytes erlaubt')
        if any(not isinstance(x,int) or not 0 <= x <= 255 for x in (aux1,aux2)):
            raise ValueError('AUX muss ein Byte sein')
        header = bytes((address, command, aux1, aux2))
        self.number += 1
        self.log(event='transaction', number=self.number, command=command, aux1=aux1, aux2=aux2,
                 address=address, payload_hex=payload.hex(), payload_checksum=checksum(payload))
        phase = 'command'; data_attempted = False
        try:
            self.wire.clear_input()
            self.wire.command(True)
            self.sleep(.001)  # AtariSIO T0
            self.wire.write_all(header + bytes([checksum(header)]), 'command')
            self.wire.drain(5)
            self.sleep(.00085)  # AtariSIO T1
            self.wire.command(False)
            phase = 'command_ack'; self.expect(ACK, phase)
            if command == 0x57:
                self.sleep(.001)  # AtariSIO T3
                phase = 'data'; data_attempted = True
                self.wire.write_all(payload + bytes([checksum(payload)]), phase)
                self.wire.drain(41)
                phase = 'data_ack'; self.expect(ACK, phase, ambiguous=True)
            phase = 'complete'
            self.expect(COMPLETE, phase, self.completion_timeout, ambiguous=data_attempted)
            result = b''
            if command == 0x53:
                phase = 'status_data'
                raw = self.wire.read_exact(5, .5, phase)
                if checksum(raw[:4]) != raw[4]:
                    raise SIOError(phase, f'Pruefsumme falsch: {raw.hex()}')
                result = raw[:4]
            self.log(event='transaction_ok', number=self.number, response_hex=result.hex())
            return result
        except BaseException as exc:
            self.failed = True
            if data_attempted:
                exc.ambiguous = True
            self.log(event='transaction_failed', number=self.number, phase=phase,
                     error=str(exc), print_outcome_uncertain=data_attempted)
            raise
        finally:
            self.wire.command(False)
