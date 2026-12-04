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
                self.assertIn('PrivateTmp=yes',unit)
                self.assertIn('--layout Compact',unit)
                self.assertTrue((Path(td)/'opt/Atari1029PD-IPP/config/ipp-printer.conf').exists())
                self.assertFalse((Path(td)/'usr/lib/cups').exists())
    def test_invalid_serial_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(ValueError):module.stage(td,True,'bad serial')

    def test_pending_desktop_jobs_block_install_before_writes(self):
        import subprocess,sys
        def run(argv,**kwargs):
            if argv[:2]==['systemctl','is-active']:return subprocess.CompletedProcess(argv,3)
            if argv[:2]==['lpstat','-o']:return subprocess.CompletedProcess(argv,0,stdout='Atari1029-IPP-123 queued')
            return subprocess.CompletedProcess(argv,0)
        with patch.object(sys,'argv',['install_ipp.py','--install']),patch.object(module.os,'geteuid',return_value=0),patch.object(module.shutil,'which',return_value='/usr/bin/tool'),patch.object(module.subprocess,'run',side_effect=run),patch.object(module,'stage') as stage:
            with self.assertRaisesRegex(ValueError,'pending jobs'):module.main()
            stage.assert_not_called()
