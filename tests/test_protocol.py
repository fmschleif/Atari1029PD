import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from atari1029pd.protocol import checksum,SIOHost,SIOError,EXPECTED_STATUS
from atari1029pd.mock import MockWire
from atari1029pd.patterns import diamond,text_blocks
from atari1029pd.devices import Adapter,select_adapter,discover
from atari1029pd.cli import main,ROOT

class Wire(MockWire):
    def __init__(self,fail=None):
        super().__init__(lambda **e:None);self.fail=fail;self.lines=[];self.sent=[]
    def command(self,value):self.lines.append(value)
    def write_all(self,data,phase):
        self.sent.append((phase,data))
        if self.fail=='partial' and phase=='data':raise OSError('partial USB write')
        super().write_all(data,phase)
    def read_exact(self,n,timeout,phase):
        if self.fail==phase:raise SIOError(phase,'timeout')
        data=super().read_exact(n,timeout,phase)
        if self.fail=='nak' and phase=='command_ack':return b'N'
        if self.fail=='checksum' and phase=='status_data':return data[:-1]+bytes([data[-1]^1])
        return data

class ProtocolTests(unittest.TestCase):
    def host(self,w):return SIOHost(w,lambda **e:None,sleep=lambda _:None)
    def test_checksum_carry(self):
        for data,expected in [(b'',0),(b'\xff\x01',1),(b'\xff\xff',255),(bytes(range(256)),255)]:
            self.assertEqual(checksum(data),expected)
    def test_status_exact_frame(self):
        w=Wire();self.assertEqual(self.host(w).transact(83,0x4e,1),EXPECTED_STATUS)
        self.assertEqual(w.sent,[('command',bytes.fromhex('40534e01e2'))]);self.assertFalse(w.lines[-1])
    def test_all_binary_values_preserved(self):
        w=Wire();h=self.host(w)
        for offset in range(0,256,40):
            data=bytes((offset+i)%256 for i in range(40));h.transact(87,payload=data)
            self.assertEqual(w.sent[-1][1],data+bytes([checksum(data)]))
    def test_faults_stop_without_retry(self):
        for fault in ['command_ack','nak','complete','status_data','checksum']:
            with self.subTest(fault=fault):
                w=Wire(fault);h=self.host(w)
                with self.assertRaises(SIOError):h.transact(83)
                with self.assertRaises(SIOError):h.transact(83)
                self.assertEqual(len(w.sent),1);self.assertFalse(w.lines[-1])
    def test_print_outcome_uncertain_after_data(self):
        for fault in ['partial','data_ack','complete']:
            w=Wire(fault);h=self.host(w)
            with self.assertRaises((OSError,SIOError)) as caught:h.transact(87,payload=bytes(40))
            self.assertTrue(caught.exception.ambiguous);self.assertFalse(w.lines[-1])
    def test_invalid_requests_never_touch_wire(self):
        w=Wire();h=self.host(w)
        for command,payload,address in [(87,b'x',64),(1,b'',64),(83,b'',49)]:
            with self.assertRaises(ValueError):h.transact(command,payload=payload,address=address)
        self.assertEqual(w.sent,[])
    def test_graphics_fixture(self):
        rows=diamond(ROOT);self.assertEqual(len(rows),11)
        self.assertEqual(sum(len(x[3]) for x in rows),400)
        for cmd,a1,a2,data in rows:self.host(Wire()).transact(cmd,a1,a2,data)
    def test_text_validation_and_wrap(self):
        self.assertEqual(len(text_blocks('a'*80)),3)
        self.assertTrue(all(len(r[3])==40 for r in text_blocks('a'*80)))
        self.assertEqual(text_blocks('ABC')[0][3][:4],b'ABC\x9b')
        for text in ['ä','\x1b','\x00']:
            with self.assertRaises(ValueError):text_blocks(text)
    def test_selection_rejects_ambiguity(self):
        a=Adapter('/dev/ttyUSB0','A','10502PC/SIO2PC-USB','0403','6001','x')
        b=Adapter('/dev/ttyUSB1','B',a.product,a.vid,a.pid,'y')
        with self.assertRaises(RuntimeError):select_adapter([a,b])
        self.assertEqual(select_adapter([a,b],serial='B'),b)
    def test_discovery_ignores_generic_ftdi(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);usb=base/'usb';usb.mkdir();tty=base/'tty';tty.mkdir()
            for k,v in dict(idVendor='0403',idProduct='6001',product='generic',serial='X').items():(usb/k).write_text(v)
            node=tty/'ttyUSB0';node.mkdir();(node/'device').symlink_to(usb)
            self.assertEqual(discover(tty),[])
            (usb/'product').write_text('10502PC/SIO2PC-USB')
            self.assertEqual(discover(tty)[0].serial,'X')
    def test_cli_mock_and_dryrun_never_open_hardware(self):
        with tempfile.TemporaryDirectory() as td,patch('atari1029pd.cli.SerialWire',side_effect=AssertionError('hardware')),patch('atari1029pd.cli.switch_mode',side_effect=AssertionError('USB')),contextlib.redirect_stdout(io.StringIO()):
            for argv in [['graphics'],['graphics','--mock'],['stress','--mock','--repeat','3'],['status','--mock','--repeat','10']]:
                self.assertEqual(main(argv+['--log-dir',td]),0)
            summaries=[json.loads(p.read_text()) for p in Path(td).glob('*/summary.json')]
            self.assertEqual(len(summaries),4)
            self.assertTrue(all(not s['hardware_verified'] for s in summaries))
            self.assertIn('planned_only',[s['result'] for s in summaries])

if __name__=='__main__':unittest.main()
