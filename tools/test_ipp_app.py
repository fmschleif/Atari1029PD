#!/usr/bin/python3
"""Real IPP client/server round trip, simulated SIO only."""
from pathlib import Path
import argparse
import json
import socket
import subprocess
import tempfile
import time
ROOT=Path(__file__).resolve().parents[1]

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ipptool',default='ipptool')
    parser.add_argument('--server',help='Optional independently built ippeveprinter')
    args=parser.parse_args()
    with tempfile.TemporaryDirectory(prefix='atari1029pd-ipp-test-') as td:
        state=Path(td)/'state'
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        with (Path(td)/'server.log').open('w+') as log:
            command=['/usr/bin/python3',str(ROOT/'tools/printer_app.py'),'--port',str(port),'--state-dir',str(state)]
            if args.server:command.extend(['--server',args.server])
            child=subprocess.Popen(command,stdout=log,stderr=log)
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
                attrs=Path(td)/'capabilities.test'
                attrs.write_text("""{
NAME "Native capabilities"
OPERATION Get-Printer-Attributes
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
STATUS successful-ok
EXPECT printer-resolution-supported WITH-VALUE 60x63dpi
EXPECT copies-supported WITH-VALUE 1-1
EXPECT sides-supported WITH-VALUE one-sided
EXPECT media-supported WITH-VALUE iso_a4_210x297mm
EXPECT document-format-supported WITH-VALUE image/pwg-raster
EXPECT pwg-raster-document-type-supported WITH-VALUE sgray_8
}
""")
                subprocess.run([args.ipptool,'-T','30','-t',f'ipp://localhost:{port}/ipp/print',str(attrs)],check=True)
                subprocess.run([args.ipptool,'-S','-T','30','-t',f'ipp://localhost:{port}/ipp/print',str(attrs)],check=True)
                assert (state/'keys').is_dir()
                assert list((state/'keys').glob('*.key'))
                ppd=subprocess.run(['driverless',f'ipp://localhost:{port}/ipp/print'],capture_output=True,timeout=30)
                if ppd.returncode:raise RuntimeError(ppd.stderr.decode())
                ppdpath=Path(td)/'driverless.ppd';ppdpath.write_bytes(ppd.stdout)
                # Emulate the actual desktop PDF -> driverless raster filter chain.
                pwg=Path(td)/'example.pwg'
                with pwg.open('wb') as output:
                    filtered=subprocess.run(['cupsfilter','-p',str(ppdpath),'-i','application/pdf',
                        '-m','image/pwg-raster','-o','media=iso_a4_210x297mm','-o','Resolution=60x63dpi',
                        str(ROOT/'examples/pdf-test.pdf')],stdout=output,stderr=subprocess.PIPE,timeout=60)
                if filtered.returncode:raise RuntimeError(filtered.stderr.decode())
                template=Path('/usr/share/cups/ipptool/print-job-and-wait.test').read_text()
                # Reject aborted/canceled jobs as well as an indefinitely pending job.
                template=template.replace('EXPECT job-state WITH-VALUE >5 REPEAT-NO-MATCH','EXPECT job-state WITH-VALUE >5 REPEAT-NO-MATCH\n\tEXPECT job-state WITH-VALUE 9')
                test=Path(td)/'print.test';test.write_text(template)
                result=subprocess.run([args.ipptool,'-T','30','-t','-d','filetype=image/pwg-raster','-f',str(pwg),f'ipp://localhost:{port}/ipp/print',str(test)],capture_output=True,text=True,timeout=45)
                print(result.stdout)
                if result.returncode:raise RuntimeError(result.stderr or 'IPP test failed')
                results=list(state.glob('jobs/*/result.json'))
                assert len(results)==1,results
                assert json.loads(results[0].read_text())==dict(result='completed',hardware=False)
                summaries=list(state.glob('jobs/*/transport/*/summary.json'))
                assert len(summaries)==1
                summary=json.loads(summaries[0].read_text())
                assert summary['result']=='mock_pass' and not summary['hardware_verified']
                # Apple Raster round trip is a separate, standard MIME submission.
                from PIL import Image
                import sys
                sys.path.insert(0,str(ROOT/'src'))
                from atari1029pd.raster_input import write_pages
                apple=Path(td)/'example.urf'
                write_pages(apple,[(Image.new('L',(120,120),255),300,300)],apple=True)
                apple_result=subprocess.run([args.ipptool,'-T','30','-t','-d','filetype=image/urf','-f',str(apple),f'ipp://localhost:{port}/ipp/print',str(test)],capture_output=True,text=True,timeout=45)
                if apple_result.returncode:raise RuntimeError(apple_result.stdout+apple_result.stderr)
                # The core CUPS -m everywhere PPD differs from the driverless tool:
                # on the tested desktop it produces 24-bit RGB even in Gray mode.
                core_urf=Path(td)/'cups-core.urf'
                with core_urf.open('wb') as output:
                    core=subprocess.run(['cupsfilter','-p',str(ROOT/'tests/fixtures/cups-everywhere-gray-urf.ppd'),
                        '-i','application/pdf','-m','image/urf','-o','media=iso_a4_210x297mm',
                        str(ROOT/'examples/pdf-test.pdf')],stdout=output,stderr=subprocess.PIPE,timeout=60)
                if core.returncode:raise RuntimeError(core.stderr.decode())
                core_result=subprocess.run([args.ipptool,'-T','30','-t','-d','filetype=image/urf','-f',str(core_urf),f'ipp://localhost:{port}/ipp/print',str(test)],capture_output=True,text=True,timeout=45)
                if core_result.returncode:raise RuntimeError(core_result.stdout+core_result.stderr)
                # Reject invalid copies as an aborted job, without any transmission.
                bad=Path(td)/'bad.test'
                bad.write_text(template.replace('ATTR integer copies 1','ATTR integer copies 2').replace('EXPECT job-state WITH-VALUE 9','EXPECT job-state WITH-VALUE 8'))
                rejected=subprocess.run([args.ipptool,'-T','30','-t','-d','filetype=image/pwg-raster','-f',str(pwg),f'ipp://localhost:{port}/ipp/print',str(bad)],capture_output=True,text=True,timeout=45)
                if rejected.returncode:raise RuntimeError(rejected.stdout+rejected.stderr)
                assert not (state/'failure.json').exists()
                assert len(list(state.glob('jobs/*/transport/*/summary.json')))==3
                print('PASS: native capabilities; desktop driverless PDF/PWG; Apple Raster; bad-copy rejection; simulated SIO only.')

            except BaseException:
                log.flush();log.seek(0);print(log.read());raise
            finally:
                child.terminate()
                try:child.wait(timeout=10)
                except subprocess.TimeoutExpired:child.kill();child.wait()

if __name__=='__main__':main()
