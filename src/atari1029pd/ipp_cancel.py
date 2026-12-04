"""Observe ippeveprinter cancellation before sending another SIO request."""
import http.client
import struct
import time


def attribute(tag, name, value):
    name = name.encode()
    return bytes([tag]) + struct.pack('!H', len(name)) + name + struct.pack('!H', len(value)) + value


def response_attributes(data):
    if len(data) < 9 or struct.unpack('!H', data[2:4])[0] >= 0x100:
        raise RuntimeError('Cannot verify IPP job state')
    offset = 8
    name = ''
    while offset < len(data):
        tag = data[offset]; offset += 1
        if tag == 3:
            return
        if tag < 16:
            continue
        size = struct.unpack_from('!H', data, offset)[0]; offset += 2
        if size:
            name = data[offset:offset+size].decode('ascii')
        offset += size
        size = struct.unpack_from('!H', data, offset)[0]; offset += 2
        value = data[offset:offset+size]; offset += size
        if len(value) != size:
            raise RuntimeError('Truncated IPP job state')
        yield name, value
    raise RuntimeError('Truncated IPP job state')


class CancellationMonitor:
    def __init__(self, port, job_id):
        self.port = int(port)
        self.job_id = int(job_id)
        self.next_check = 0

    def __call__(self):
        if time.monotonic() < self.next_check:
            return
        uri = f'ipp://localhost:{self.port}/ipp/print'.encode()
        body = struct.pack('!BBHI', 2, 0, 9, 1) + b'\x01'
        body += attribute(0x47, 'attributes-charset', b'utf-8')
        body += attribute(0x48, 'attributes-natural-language', b'en')
        body += attribute(0x45, 'printer-uri', uri)
        body += attribute(0x21, 'job-id', struct.pack('!i', self.job_id))
        body += attribute(0x44, 'requested-attributes', b'job-state')
        body += attribute(0x44, '', b'job-state-reasons') + b'\x03'
        connection = http.client.HTTPConnection('localhost', self.port, timeout=2)
        try:
            connection.request('POST', '/ipp/print', body, {'Content-Type': 'application/ipp'})
            response = connection.getresponse()
            if response.status != 200:
                raise RuntimeError('Cannot verify IPP job state')
            attrs = list(response_attributes(response.read(65536)))
        finally:
            connection.close()
        states = [struct.unpack('!i', value)[0] for name, value in attrs if name == 'job-state']
        if states != [5] or any(value in (b'processing-to-stop-point', b'job-canceled-by-user') for name, value in attrs if name == 'job-state-reasons'):
            raise RuntimeError('IPP job canceled or no longer processing; transmission stopped')
        self.next_check = time.monotonic() + 0.25
