"""Deterministic device simulator. Does not import pyserial or touch USB."""
from .protocol import checksum


class MockWire:
    def __init__(self,log):self.log=log;self.rx=bytearray();self.pending=None;self.commands=[]
    def clear_input(self):self.rx.clear()
    def command(self,value):self.log(event='mock_command_line',asserted=value)
    def write_all(self,data,phase):
        self.log(event='mock_tx',phase=phase,hex=data.hex())
        if checksum(data[:-1])!=data[-1]:raise AssertionError('Mock received invalid checksum')
        if phase=='command':
            self.commands.append(data)
            if data[1]==83:self.rx.extend(b'AC'+bytes.fromhex('00001429')+bytes([checksum(bytes.fromhex('00001429'))]))
            elif data[1]==87:self.rx.extend(b'A')
            else:raise AssertionError('Unknown mock command')
        else:self.rx.extend(b'AC')
    def drain(self,count):pass
    def read_exact(self,count,timeout,phase):
        if len(self.rx)<count:raise AssertionError('Mock underflow')
        data=bytes(self.rx[:count]);del self.rx[:count]
        self.log(event='mock_rx',phase=phase,hex=data.hex());return data
    def close(self):pass
