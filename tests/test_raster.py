import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from atari1029pd.raster import encode,band_bytes,convert,load_source
from atari1029pd.cli import main,ROOT

# Independent small printer parser: preserves state across SIO writes, discards
# the rest of a WRITE on EOL, and wraps at 480 columns like the 1029.
def decode(requests):
    lines=[];line=[];state='text';length=0;high=0
    for command,a1,a2,frame in requests:
        assert command==87 and len(frame)==40
        for byte in frame:
            if state=='data':
                line.append(byte&127);length-=1
                if len(line)==480:lines.append(line);line=[];state='text'
                elif length==0:state='text'
            elif state=='high':high=byte;state='low'
            elif state=='low':
                length=high*256+byte;state='data' if length else 'text'
            elif state=='escape':
                if byte==65:state='high'
                elif byte in (54,57):state='text'
                else:raise AssertionError(f'Unexpected escape {byte}')
            elif byte==27:state='escape'
            elif byte==155:lines.append(line);line=[];break
            elif byte!=0:raise AssertionError(f'Unexpected text {byte}')
    assert state=='text' and not line
    return lines

class RasterTests(unittest.TestCase):
    def test_pin_orientation(self):
        im=Image.new('1',(7,7),1)
        for i in range(7):im.putpixel((i,i),0)
        self.assertEqual(band_bytes(im,0),bytes([64,32,16,8,4,2,1]))
    def test_frame_boundaries_and_full_width(self):
        for width in [1,33,34,35,36,37,38,39,40,41,256,425,479,480]:
            with self.subTest(width=width):
                im=Image.new('1',(width,17),1)
                for y in range(17):
                    for x in range(width):
                        if (x+y*3)%11<4:im.putpixel((x,y),0)
                rows=decode(encode(im));self.assertEqual(len(rows),3)
                for band,row in enumerate(rows):
                    self.assertEqual(len(row),width)
                    for x,b in enumerate(row):
                        for k in range(7):
                            y=band*7+k
                            self.assertEqual(bool(b&(64>>k)),y<17 and im.getpixel((x,y))==0)
    def test_white_bands_use_feed_without_changing_dot_positions(self):
        for width in (40,480):
            image=Image.new('1',(width,21),1)
            image.putpixel((width-1,8),0)
            requests=encode(image)
            rows=decode(requests)
            self.assertEqual(len(rows),3)
            self.assertEqual(rows[0],[])
            self.assertEqual(rows[2],[])
            self.assertEqual(rows[1],list(band_bytes(image,7)))
            # Two white bands use one frame each, independent of page width.
            self.assertEqual(requests[0][3][:3],b'\x1b9\x9b')
            self.assertEqual(requests[-2][3][0],155)
        self.assertEqual(len(encode(Image.new('1',(480,735),1))),106)

    def test_graphics_esc_byte_is_not_control(self):
        im=Image.new('1',(40,7),1)
        for row in [2,3,5,6]:
            for x in range(40):im.putpixel((x,row),0)
        self.assertEqual(decode(encode(im)),[[27]*40])
    def test_aspect_and_limits(self):
        im=convert(Image.new('RGB',(100,100),'white'),width_mm=100,height_mm=100)
        self.assertLess(abs(im.width/60-im.height/63),.02)
        self.assertEqual(im.mode,'1')
        self.assertLessEqual(convert(Image.new('RGB',(1000,1)),203.2).width,480)
        for width in [0,float('nan'),204]:
            with self.assertRaises(ValueError):convert(im,width_mm=width)
    def test_transparency_white(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'clear.png';Image.new('RGBA',(10,10),(0,0,0,0)).save(p)
            self.assertEqual(load_source(p).getpixel((0,0)),(255,255,255))
    def test_pdf_page_selection(self):
        one=load_source(ROOT/'examples/pdf-test.pdf',1,True)
        two=load_source(ROOT/'examples/pdf-test.pdf',2,True)
        self.assertNotEqual(one.tobytes(),two.tobytes())
        with self.assertRaises(ValueError):load_source(ROOT/'examples/pdf-test.pdf',3,True)
    def test_cli_preview_and_mock_pdf(self):
        with tempfile.TemporaryDirectory() as td,patch('atari1029pd.cli.SerialWire',side_effect=AssertionError('Hardware')),patch('atari1029pd.cli.switch_mode',side_effect=AssertionError('USB')),contextlib.redirect_stdout(io.StringIO()):
            for args in [['image',str(ROOT/'examples/bildtest.png')],['pdf',str(ROOT/'examples/pdf-test.pdf'),'--mock','--page','2']]:
                self.assertEqual(main(args+['--width-mm','90','--log-dir',td]),0)
            for p in Path(td).glob('*/summary.json'):
                s=json.loads(p.read_text());self.assertFalse(s['hardware_verified'])
                for name in ['preview.png','raster.png','printer-data.bin']:self.assertTrue((p.parent/name).exists())
                rows=json.loads((p.parent/'plan.json').read_text())
                self.assertEqual([x['command'] for x in rows].count(83),1)
