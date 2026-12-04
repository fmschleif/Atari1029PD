#!/usr/bin/python3
"""Render a PDF and submit standard PWG Raster to the local IPP service."""
import argparse
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from atari1029pd.raster import document_bitmap
from atari1029pd.raster_input import write_pages
from atari1029pd.ipp_documents import page_selection
import re

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('pdf',type=Path);p.add_argument('--uri',default='ipp://localhost:8631/ipp/print')
    p.add_argument('--pages',help='For example 1 or 1-3,5')
    p.add_argument('--raster-only',type=Path,help='Save PWG without submitting anything')
    a=p.parse_args()
    info=subprocess.run(['pdfinfo',str(a.pdf)],capture_output=True,text=True,timeout=30)
    found=re.search(r'^Pages:\s+(\d+)',info.stdout,re.M)
    if info.returncode or not found:raise ValueError('Cannot read PDF page count')
    count=int(found[1])
    if not 1<=count<=50:raise ValueError('1..50 PDF pages allowed')
    def images():
        from PIL import Image
        for number in page_selection(a.pages,count):
            bitmap=document_bitmap(a.pdf,number,735,'gray')
            canvas=Image.new('L',(496,737),255)
            canvas.paste(bitmap.convert('L'),((canvas.width-bitmap.width)//2,0))
            yield canvas,60,63
    with tempfile.TemporaryDirectory(prefix='atari1029-submit-') as td:
        path=a.raster_only or Path(td)/'document.pwg'
        write_pages(path,images())
        if a.raster_only:return 0
        test=Path(td)/'submit.test'
        test.write_text('''{
NAME "Submit PWG Raster (one attempt)"
OPERATION Print-Job
GROUP operation-attributes-tag
ATTR charset attributes-charset utf-8
ATTR language attributes-natural-language en
ATTR uri printer-uri $uri
ATTR mimeMediaType document-format image/pwg-raster
GROUP job-attributes-tag
ATTR integer copies 1
ATTR keyword media iso_a4_210x297mm
FILE $filename
STATUS successful-ok
EXPECT job-id
DISPLAY job-id
}
''')
        result=subprocess.run(['ipptool','-T','60','-t','-f',str(path),a.uri,str(test)])
        if result.returncode:print('Submission failed or uncertain. Do not retry automatically; inspect service logs and paper.',file=sys.stderr)
        return result.returncode
if __name__=='__main__':
    try:sys.exit(main())
    except (ValueError,OSError) as exc:print(str(exc),file=sys.stderr);sys.exit(1)
