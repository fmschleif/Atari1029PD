import http.server
import struct
import threading
import unittest
from atari1029pd.ipp_cancel import CancellationMonitor, attribute


class CancellationTests(unittest.TestCase):
    def test_processing_then_cancel_stops_worker(self):
        reasons = [b'job-printing']
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                request = self.rfile.read(int(self.headers['Content-Length']))
                self.server.request = request
                body = struct.pack('!BBHI', 2, 0, 0, 1) + b'\x02'
                body += attribute(0x23, 'job-state', struct.pack('!i', 5))
                body += attribute(0x44, 'job-state-reasons', reasons[0]) + b'\x03'
                self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)
            def log_message(self, *args): pass
        with http.server.HTTPServer(('localhost', 0), Handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
            try:
                monitor = CancellationMonitor(server.server_port, 42)
                monitor()
                self.assertIn(b'job-id\x00\x04\x00\x00\x00*', server.request)
                reasons[0] = b'processing-to-stop-point'
                monitor.next_check = 0
                with self.assertRaisesRegex(RuntimeError, 'canceled'): monitor()
            finally: server.shutdown(); thread.join()

    def test_unavailable_server_stops_transmission(self):
        with http.server.HTTPServer(('localhost', 0), http.server.BaseHTTPRequestHandler) as server:
            port = server.server_port
        with self.assertRaises(OSError): CancellationMonitor(port, 1)()

    def test_real_server_cancel_marks_running_callback(self):
        import os
        import pathlib
        import shutil
        import socket
        import subprocess
        import tempfile
        import time
        from atari1029pd.cups_driver import ROOT
        import http.client
        if not shutil.which('ippeveprinter'): self.skipTest('ippeveprinter unavailable')
        with tempfile.TemporaryDirectory() as td:
            path = pathlib.Path(td)
            worker = path/'worker'
            worker.write_text('''#!/usr/bin/python3
import os,sys,time
sys.path.insert(0, %r)
from atari1029pd.ipp_cancel import CancellationMonitor
from pathlib import Path
Path(%r).write_text(os.environ['IPP_JOB_ID'])
monitor=CancellationMonitor(%d,os.environ['IPP_JOB_ID'])
try:
    for _ in range(500): monitor();time.sleep(.02)
except RuntimeError:
    Path(%r).write_text('stopped');sys.exit(1)
''' % (str(ROOT/'src'),str(path/'ready'),0,str(path/'stopped')))
            with socket.socket() as sock:
                sock.bind(('localhost',0));port=sock.getsockname()[1]
            worker.write_text(worker.read_text().replace('CancellationMonitor(0,','CancellationMonitor('+str(port)+','))
            worker.chmod(0o755)
            server=subprocess.Popen(['ippeveprinter','-n','localhost','-p',str(port),'-r','off','-a',str(ROOT/'config/ipp-printer.conf'),'-d',td,'-c',str(worker),'cancel-test'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            def request(operation,attrs,document=b''):
                body=struct.pack('!BBHI',2,0,operation,1)+b'\x01'
                body+=attribute(0x47,'attributes-charset',b'utf-8')+attribute(0x48,'attributes-natural-language',b'en')
                body+=attribute(0x45,'printer-uri',f'ipp://localhost:{port}/ipp/print'.encode())+attrs+b'\x03'+document
                connection=http.client.HTTPConnection('localhost',port,timeout=3)
                try:
                    connection.request('POST','/ipp/print',body,{'Content-Type':'application/ipp'})
                    return connection.getresponse().read()
                finally: connection.close()
            try:
                for _ in range(100):
                    try:
                        with socket.create_connection(('localhost',port),timeout=.1):break
                    except OSError:time.sleep(.05)
                # The callback doesn't decode this document: no printer is opened.
                response=request(2,attribute(0x49,'document-format',b'image/pwg-raster'),b'RaS2test')
                self.assertEqual(response[2:4],b'\x00\x00')
                for _ in range(100):
                    if (path/'ready').exists():break
                    time.sleep(.02)
                job=int((path/'ready').read_text())
                response=request(8,attribute(0x21,'job-id',struct.pack('!i',job)))
                self.assertEqual(response[2:4],b'\x00\x00')
                for _ in range(100):
                    if (path/'stopped').exists():break
                    time.sleep(.02)
                self.assertTrue((path/'stopped').exists())
            finally:
                server.terminate();server.wait(timeout=5)
