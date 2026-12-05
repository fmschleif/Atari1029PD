import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from atari1029pd.ipp_app import job_main
from atari1029pd.cups_driver import ROOT

class IppTests(unittest.TestCase):
    def run_case(self,extra=None,result=0,latched=False):
        with tempfile.TemporaryDirectory() as td:
            state=Path(td)
            (state/'config.json').write_text(json.dumps(dict(execute=False,serial='SIMULATED',raster='Threshold')))
            if latched:(state/'failure.json').write_text('{}')
            env=dict(ATARI1029PD_IPP_STATE=td,CONTENT_TYPE='application/pdf');env.update(extra or {})
            with patch.dict(os.environ,env,clear=True),patch('atari1029pd.ipp_app.make_job',return_value={}),patch('atari1029pd.ipp_app.run_job',return_value=result) as send:
                code=job_main([str(ROOT/'examples/pdf-test.pdf')])
                if send.called:self.assertTrue(send.call_args.kwargs['mock'])
            return code,send.call_count,(state/'failure.json').exists()
    def test_mock_success(self):self.assertEqual(self.run_case(),(0,1,False))
    def test_bad_options_never_transmit(self):
        for extra in ({'IPP_COPIES':'2'},{'IPP_MEDIA':'na_letter_8.5x11in'},{'CONTENT_TYPE':'image/png'},{'IPP_SIDES':'two-sided-long-edge'}):
            self.assertEqual(self.run_case(extra),(1,0,False))
    def test_failure_latches_and_blocks_next_job(self):
        self.assertEqual(self.run_case(result=4),(1,1,True))
        self.assertEqual(self.run_case(latched=True),(1,0,True))

    def test_killed_worker_leaves_persistent_gate(self):
        import subprocess,time
        for kill in (False,True):
            with tempfile.TemporaryDirectory() as td:
                state=Path(td)
                (state/'config.json').write_text(json.dumps(dict(execute=False,serial='SIMULATED',raster='Threshold')))
                code='''import sys,time
from pathlib import Path
from unittest.mock import patch
from atari1029pd.ipp_app import job_main

def sending(*a,**kw):
    Path(sys.argv[2]).write_text('ready')
    time.sleep(60)
with patch('atari1029pd.ipp_app.make_job',return_value={}),patch('atari1029pd.ipp_app.run_job',side_effect=sending):
    sys.exit(job_main([sys.argv[1]]))
'''
                ready=state/'ready'
                env=dict(os.environ,PYTHONPATH=str(ROOT/'src'),ATARI1029PD_IPP_STATE=td,CONTENT_TYPE='application/pdf')
                child=subprocess.Popen(['/usr/bin/python3','-c',code,str(ROOT/'examples/pdf-test.pdf'),str(ready)],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                try:
                    for _ in range(100):
                        if ready.exists():break
                        if child.poll() is not None:self.fail('Worker exited before transmission')
                        time.sleep(.02)
                    self.assertTrue(ready.exists())
                    if kill:child.kill()
                    else:child.terminate()
                    child.wait(timeout=5)
                    self.assertTrue((state/'failure.json').exists())
                    with patch.dict(os.environ,env,clear=True),patch('atari1029pd.ipp_app.run_job') as send:
                        self.assertEqual(job_main([str(ROOT/'examples/pdf-test.pdf')]),1)
                        send.assert_not_called()
                finally:
                    if child.poll() is None:child.kill();child.wait()

    def test_pinned_adapter_can_be_absent_at_service_start(self):
        from atari1029pd.ipp_app import main
        with tempfile.TemporaryDirectory() as td:
            with patch('atari1029pd.ipp_app.shutil.which',return_value='/usr/bin/ippeveprinter'),patch('atari1029pd.ipp_app.discover',side_effect=AssertionError('USB must not be required at startup')),patch('atari1029pd.ipp_app.subprocess.Popen') as popen:
                popen.return_value.wait.return_value=0
                popen.return_value.poll.return_value=0
                self.assertEqual(main(['--execute','--serial','TEST123','--state-dir',td]),0)
                self.assertEqual(json.loads((Path(td)/'config.json').read_text())['serial'],'TEST123')
