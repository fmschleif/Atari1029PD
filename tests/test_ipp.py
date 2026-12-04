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
        for extra in ({'IPP_COPIES':'2'},{'IPP_PAGE_RANGES':'1'},{'CONTENT_TYPE':'image/png'},{'IPP_SIDES':'two-sided-long-edge'}):
            self.assertEqual(self.run_case(extra),(1,0,False))
    def test_failure_latches_and_blocks_next_job(self):
        self.assertEqual(self.run_case(result=4),(1,1,True))
        self.assertEqual(self.run_case(latched=True),(1,0,True))
