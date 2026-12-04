import importlib.util
from pathlib import Path
import pwd
import os
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('install_cups',ROOT/'tools/install_cups.py')
installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)


class InstallTests(unittest.TestCase):
    def test_explicit_serial_and_invalid_values(self):
        self.assertEqual(installer.adapter_serial('TEST123'),'TEST123')
        for value in ['', 'a/b','a"bad','a\nbad']:
            with self.assertRaises(ValueError):installer.adapter_serial(value)
    def test_auto_detection_requires_exactly_one_adapter(self):
        from atari1029pd.devices import Adapter
        a=Adapter('/dev/ttyUSB0','TEST123','','','','')
        with patch.object(installer,'discover',return_value=[a]):
            self.assertEqual(installer.adapter_serial(None),'TEST123')
        with patch.object(installer,'discover',return_value=[]):
            with self.assertRaises(RuntimeError):installer.adapter_serial(None)
        with patch.object(installer,'discover',return_value=[a,a]):
            with self.assertRaises(RuntimeError):installer.adapter_serial(None)
    def test_staged_installation_has_no_system_side_effects(self):
        with tempfile.TemporaryDirectory() as td,patch.object(installer,'run',side_effect=AssertionError('System command')):
            installer.stage_files(td,'TEST123','sampleuser')
            root=Path(td)
            rule=(root/'etc/udev/rules.d/70-atari1029pd.rules').read_text()
            self.assertIn('TEST123',rule);self.assertNotIn('@SERIAL@',rule)
            self.assertTrue((root/'opt/Atari1029PD/src/atari1029pd/cups_driver.py').is_file())
            for name in ['usr/lib/cups/backend/atari1029','usr/lib/cups/filter/atari1029pd-filter','opt/Atari1029PD/build/lotharek-switch']:
                self.assertEqual((root/name).stat().st_mode&0o777,0o755)
            self.assertIn('sampleuser',(root/'etc/tmpfiles.d/atari1029pd.conf').read_text())
            with self.assertRaises(ValueError):installer.stage_files(td,'TEST123','sampleuser')
    def test_update_refuses_pending_jobs_before_writing_files(self):
        import subprocess
        jobs=subprocess.CompletedProcess([],0,'Atari1029-123 user 100 bytes','')
        with patch.object(installer,'check_requirements'),patch.object(installer.subprocess,'run',return_value=jobs),patch.object(installer,'stage_files',side_effect=AssertionError('Must not stage')):
            with self.assertRaises(RuntimeError):installer.install('TEST123','sampleuser')
