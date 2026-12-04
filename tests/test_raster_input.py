import ctypes
from pathlib import Path
import sys
import tempfile
import unittest
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from atari1029pd.raster_input import Header,pages,write_pages
from atari1029pd.ipp_documents import page_selection,validate_options,raster_job

class RasterInputTests(unittest.TestCase):
    def test_pwg_and_apple_roundtrip(self):
        image=Image.new('L',(120,126),255)
        for i in range(90):image.putpixel((i,i),0)
        with tempfile.TemporaryDirectory() as td:
            for apple in (False,True):
                path=Path(td)/'raster'
                write_pages(path,[(image,60,63 if not apple else 60)],apple)
                decoded=list(pages(path))
                self.assertEqual(len(decoded),1)
                self.assertEqual(decoded[0][0].tobytes(),image.tobytes())
                self.assertEqual(decoded[0][1:],(60,63 if not apple else 60))
                path.write_bytes(path.read_bytes()[:100])
                with self.assertRaises(ValueError):list(pages(path))
    def test_one_bit_pwg(self):
        image=Image.new('1',(123,126),1)
        image.putpixel((0,0),0);image.putpixel((122,125),0)
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'mono.pwg';write_pages(path,[(image,60,63)],bits=1)
            result=list(pages(path))
            self.assertEqual(result[0][0].tobytes(),image.convert('L').tobytes())
    def test_ranges(self):
        self.assertEqual(page_selection('1-2,2,4',4),[1,2,4])
        for value in ('0','3-1','1-9','x'):
            with self.assertRaises(ValueError):page_selection(value,4)
    def test_media_collection(self):
        validate_options({'IPP_MEDIA_COL':'{media-size={x-dimension=21000 y-dimension=29700} media-left-margin=340}'})
        for value in ('{} junk','{media-size={x-dimension=1 y-dimension=2}}','{media-left-margin=0}','{media-type=photographic}'):
            with self.assertRaises(ValueError):validate_options({'IPP_MEDIA_COL':value})
    def test_job_native_size_and_full_page_advance(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'input';write_pages(path,[(Image.new('L',(496,737),255),60,63)])
            job=raster_job(path,'Threshold',Path(td),layout='Page')
            self.assertEqual(job['pages'][0]['width_dots'],480)
            self.assertEqual(job['pages'][0]['height_dots'],735)
            self.assertAlmostEqual(job['page_advance_mm'],296.333333,places=5)

    def test_compact_stops_after_last_ink_and_skips_blank_pages(self):
        image=Image.new('L',(496,737),255)
        image.putpixel((200,20),0)
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'input'
            write_pages(path,[(image,60,63),(Image.new('L',(496,737),255),60,63)])
            job=raster_job(path,'Threshold',Path(td))
            self.assertEqual(job['content_layout'],'Compact')
            self.assertIsNone(job['page_advance_mm'])
            self.assertEqual(job['pages'][0]['height_dots'],21)
            self.assertTrue(job['pages'][1]['blank'])
            self.assertEqual(job['pages'][1]['paper_advance_mm'],0)
            self.assertLess(len(job['requests']),20)

    def test_rgb_raster_is_converted_to_monochrome_luminance(self):
        image=Image.new('RGB',(120,126),'white')
        image.putpixel((0,0),(255,0,0));image.putpixel((1,0),(0,255,0));image.putpixel((2,0),(0,0,255))
        with tempfile.TemporaryDirectory() as td:
            for apple in (False,True):
                path=Path(td)/'rgb';write_pages(path,[(image,300,300)],apple=apple,rgb=True)
                gray=list(pages(path))[0][0]
                self.assertEqual(gray.tobytes(),image.convert('L').tobytes())
