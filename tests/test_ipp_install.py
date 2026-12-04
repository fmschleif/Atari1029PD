from pathlib import Path
import importlib.util
import tempfile
import unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('install_ipp',ROOT/'tools/install_ipp.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class IppInstallTests(unittest.TestCase):
    def test_stage_mock_and_hardware(self):
        for execute in (False,True):
            with tempfile.TemporaryDirectory() as td,patch.object(module.subprocess,'run',side_effect=AssertionError('System operation')):
                module.stage(td,execute,'TEST123')
                unit=(Path(td)/'etc/systemd/system/atari1029pd-ipp.service').read_text()
                self.assertEqual('--execute' in unit,execute)
                self.assertIn('User=lp',unit)
                self.assertIn('Restart=no',unit)
                self.assertTrue((Path(td)/'opt/Atari1029PD-IPP/config/ipp-printer.conf').exists())
                self.assertFalse((Path(td)/'usr/lib/cups').exists())
    def test_invalid_serial_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):module.stage(td,True,'bad serial')
