import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from atari1029pd.cups_driver import make_job,validate_job,run_job,backend_main,filter_main,ROOT
from atari1029pd.protocol import SIOError

class CupsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.job=make_job(ROOT/'examples/pdf-test.pdf',{'PageSize':'A4','ContentLayout':'Page'},None)
    def test_multiple_pages_have_only_initial_status(self):
        rows=validate_job(self.job)
        self.assertEqual(len(self.job['pages']),2)
        self.assertEqual(sum(r[0]==83 for r in rows),1)
        self.assertAlmostEqual(self.job['page_advance_mm'],296.333333,places=5)
    def test_compact_removes_centered_whitespace_and_page_advance(self):
        from PIL import Image
        # Like the observed CUPS output: first ink far down the page.
        canvas=Image.new('1',(425,631),1)
        for y in range(203,217):
            for x in range(100,120):canvas.putpixel((x,y),0)
        with patch('atari1029pd.cups_driver.load_source',return_value=canvas),patch('atari1029pd.cups_driver.convert',side_effect=lambda image,*a:image):
            job=make_job(ROOT/'examples/pdf-test.pdf',{'DocumentScale':'Fit'},None)
        self.assertIsNone(job['page_advance_mm'])
        self.assertEqual(job['pages'][0]['width_dots'],20)
        self.assertEqual(job['pages'][0]['height_dots'],14)
        from test_raster import decode
        rows=decode(validate_job(job)[1:])
        self.assertEqual(len(rows),4)  # two source pages, two actual bands each
        self.assertTrue(all(any(row) for row in rows))
    def test_actual_size_page_has_native_dot_dimensions(self):
        page=self.job['pages'][0]
        # Fixture is 360 x 180 pt = 5 x 2.5 inches, not A4.
        self.assertEqual(page['width_dots'],300)
        self.assertEqual(page['height_dots'],158)
    def test_invalid_spool_rejected_before_hardware(self):
        for row in [dict(command=49,aux1=0,aux2=0,payload_hex=''),dict(command=87,aux1=78,aux2=1,payload_hex='00')]:
            job=json.loads(json.dumps(self.job));job['requests'][1]=row
            with self.assertRaises(ValueError):validate_job(job)
    def test_mock_backend(self):
        with tempfile.TemporaryDirectory() as td,patch('atari1029pd.cups_driver.SerialWire',side_effect=AssertionError('Hardware')):
            self.assertEqual(run_job(self.job,'SIMULATED',td,mock=True),0)
            result=json.loads(next(Path(td).glob('*/summary.json')).read_text())
            self.assertEqual(result['result'],'mock_pass');self.assertFalse(result['hardware_verified'])
    def test_backend_failure_stops_without_retry(self):
        with tempfile.TemporaryDirectory() as td,patch('atari1029pd.cups_driver.SIOHost.transact',side_effect=SIOError('data_ack','timeout',True)) as tx,contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(run_job(self.job,'SIMULATED',td,mock=True),4)
            self.assertEqual(tx.call_count,1)
    def test_rejects_multiple_copies(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(filter_main(['filter','1','testuser','test','2','',str(ROOT/'examples/pdf-test.pdf')]),1)
            self.assertEqual(backend_main(['backend','1','testuser','test','2','']),4)
    def test_ppd(self):
        result=subprocess.run(['cupstestppd','-I','filters',str(ROOT/'cups/Atari1029.ppd')],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
