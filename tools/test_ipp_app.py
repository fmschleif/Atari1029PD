#!/usr/bin/python3
"""Real IPP client/server round trip, simulated SIO only."""
from pathlib import Path
import json
import os
import socket
import subprocess
import tempfile
import time
ROOT=Path(__file__).resolve().parents[1]

def main():
    with tempfile.TemporaryDirectory(prefix='atari1029pd-ipp-test-') as td:
        state=Path(td)/'state'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        with (Path(td)/'server.log').open('w+') as log:
            child=subprocess.Popen(['/usr/bin/python3',str(ROOT/'tools/printer_app.py'),'--port',str(port),'--state-dir',str(state)],stdout=log,stderr=log)
            try:
                for _ in range(100):
                    if child.poll() is not None:raise RuntimeError('Server exited')
                    try:
                        with socket.create_connection(('127.0.0.1',port),timeout=.1):break
                    except OSError:time.sleep(.1)
                else:raise RuntimeError('Server startup timed out')
                listeners=[]
                for table in ('/proc/net/tcp','/proc/net/tcp6'):
                    for row in Path(table).read_text().splitlines()[1:]:
                        fields=row.split();address,number=fields[1].split(':')
                        if int(number,16)==port and fields[3]=='0A':listeners.append(address)
                assert listeners and all(a in ('0100007F','00000000000000000000000001000000') for a in listeners),listeners
                template=Path('/usr/share/cups/ipptool/print-job-and-wait.test').read_text()
                # Reject aborted/canceled jobs as well as an indefinitely pending job.
                template=template.replace('EXPECT job-state WITH-VALUE >5 REPEAT-NO-MATCH','EXPECT job-state WITH-VALUE >5 REPEAT-NO-MATCH\n\tEXPECT job-state WITH-VALUE 9')
                test=Path(td)/'print.test';test.write_text(template)
                result=subprocess.run(['ipptool','-T','30','-t','-f',str(ROOT/'examples/pdf-test.pdf'),f'ipp://localhost:{port}/ipp/print',str(test)],capture_output=True,text=True,timeout=45)
                print(result.stdout)
                if result.returncode:raise RuntimeError(result.stderr or 'IPP test failed')
                results=list(state.glob('jobs/*/result.json'))
                assert len(results)==1,results
                assert json.loads(results[0].read_text())==dict(result='completed',hardware=False)
                summaries=list(state.glob('jobs/*/transport/*/summary.json'))
                assert len(summaries)==1
                summary=json.loads(summaries[0].read_text())
                assert summary['result']=='mock_pass' and not summary['hardware_verified']
                print('PASS: PDF → IPP → native raster → simulated SIO; no USB opened.')
            except BaseException:
                log.flush();log.seek(0);print(log.read());raise
            finally:
                child.terminate()
                try:child.wait(timeout=10)
                except subprocess.TimeoutExpired:child.kill();child.wait()

if __name__=='__main__':main()
