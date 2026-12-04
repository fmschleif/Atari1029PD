import sys
from pathlib import Path
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from atari1029pd.devices import Adapter,rediscover

class PortReadyTests(unittest.TestCase):
    def test_waits_until_udev_grants_access(self):
        a=Adapter('/dev/ttyUSB0','A','','','','')
        with patch('atari1029pd.devices.discover',return_value=[a]),patch('atari1029pd.devices.os.access',side_effect=[False,False,True]) as access,patch('atari1029pd.devices.time.sleep') as sleep:
            self.assertEqual(rediscover('A'),a)
            self.assertEqual(access.call_count,3)
            self.assertEqual(sleep.call_count,2)
    def test_inaccessible_port_times_out(self):
        a=Adapter('/dev/ttyUSB0','A','','','','')
        with patch('atari1029pd.devices.discover',return_value=[a]),patch('atari1029pd.devices.os.access',return_value=False):
            with self.assertRaises(RuntimeError):rediscover('A',timeout=0)
