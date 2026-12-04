"""Image/PDF to native 1029 seven-pin bands. No hardware access."""
import hashlib
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
from PIL import Image, ImageOps

XDPI, YDPI, MAX_WIDTH = 60, 63, 480


def load_source(path, page=1, pdf=False):
    path=Path(path).resolve()
    if pdf:
        if page < 1:raise ValueError('--page muss mindestens 1 sein')
        if not shutil.which('pdftoppm'):raise ValueError('PDF benoetigt pdftoppm (Ubuntu: poppler-utils)')
        with tempfile.TemporaryDirectory(prefix='atari1029pd-pdf-') as td:
            prefix=str(Path(td)/'page')
            completed=subprocess.run(['pdftoppm','-f',str(page),'-l',str(page),'-singlefile',
                                      '-scale-to','2200','-png',str(path),prefix],
                                     capture_output=True,text=True,timeout=60)
            if completed.returncode or not Path(prefix+'.png').exists():
                raise ValueError('PDF-Seite konnte nicht gerendert werden: '+completed.stderr.strip())
            with Image.open(prefix+'.png') as im:return im.convert('RGB')
    with Image.open(path) as im:
        im=ImageOps.exif_transpose(im)
        rgba=im.convert('RGBA');white=Image.new('RGBA',rgba.size,'white')
        white.alpha_composite(rgba)
        return white.convert('RGB')


def convert(image,width_mm=180,height_mm=270,method='threshold',threshold=160):
    if not math.isfinite(width_mm) or not 1<=width_mm<=203.2:
        raise ValueError('--width-mm muss 1..203.2 sein')
    if not math.isfinite(height_mm) or not 1<=height_mm<=280:
        raise ValueError('--height-mm muss 1..280 sein')
    if not 0<=threshold<=255:raise ValueError('--threshold muss 0..255 sein')
    width,height=image.size
    if width<1 or height<1:raise ValueError('Leeres Bild')
    scale=min(width_mm/25.4*XDPI/width,height_mm/25.4*XDPI/height)
    target=(max(1,min(MAX_WIDTH,round(width*scale))),max(1,round(height*scale*YDPI/XDPI)))
    gray=image.convert('L').resize(target,Image.Resampling.LANCZOS)
    if method=='dither':return gray.convert('1',dither=Image.Dither.FLOYDSTEINBERG)
    if method!='threshold':raise ValueError('Unbekannte Rastermethode')
    return gray.point(lambda v:255 if v>=threshold else 0,mode='1')


def document_bitmap(path,page,max_height,method):
    """Render PDF at physical printer resolution without shrinking its page."""
    with tempfile.TemporaryDirectory(prefix='atari1029pd-native-') as td:
        prefix=str(Path(td)/'page')
        result=subprocess.run(['pdftoppm','-f',str(page),'-l',str(page),
            '-singlefile','-rx',str(XDPI),'-ry',str(YDPI),'-png',str(path),prefix],
            capture_output=True,text=True,timeout=60)
        if result.returncode or not Path(prefix+'.png').exists():
            raise ValueError('PDF-Seite konnte nicht gerendert werden: '+result.stderr.strip())
        with Image.open(prefix+'.png') as image:
            gray=image.convert('L')
        # Center the printable 8-inch window; preserve physical character size.
        left=max(0,(gray.width-MAX_WIDTH)//2)
        gray=gray.crop((left,0,min(gray.width,left+MAX_WIDTH),min(gray.height,max_height)))
        if method=='gray':return gray
        if method=='dither':return gray.convert('1',dither=Image.Dither.FLOYDSTEINBERG)
        return gray.point(lambda v:255 if v>=160 else 0,mode='1')


def band_bytes(bitmap,y):
    w,h=bitmap.size
    return bytes(sum((1<<(6-row)) for row in range(7)
                     if y+row<h and bitmap.getpixel((x,y+row))==0) for x in range(w))


def encode(bitmap):
    w,h=bitmap.size
    if bitmap.mode!='1' or not 1<=w<=MAX_WIDTH or h<1:raise ValueError('Ungueltiges 1029-Raster')
    requests=[]
    for y in range(0,h,7):
        # ESC A (0x41) selects seven-pin graphics.
        prefix=b'\x1b9' if y==0 else b''
        data=band_bytes(bitmap,y)
        if not any(data):
            # At 9 LPI an empty line advances the same seven-dot band. Avoid
            # transferring 480 zero columns for white page margins.
            stream=prefix+b'\x9b'
        else:
            stream=prefix+b'\x1bA'+w.to_bytes(2,'big')+data
            # At 480 columns the printer wraps itself. EOL adds a blank band.
            if w<MAX_WIDTH:stream+=b'\x9b'
        # EOL discards the REST OF ITS SIO FRAME. Start next band in a new frame.
        for start in range(0,len(stream),40):
            requests.append((0x57,0x4e,1,stream[start:start+40].ljust(40,b'\0')))
    requests.append((0x57,0x4e,1,b'\x1b6'.ljust(40,b'\0')))
    return requests


def artifacts(bitmap,requests,directory,source):
    directory=Path(directory)
    bitmap.save(directory/'raster.png')
    preview=bitmap.resize((bitmap.width*3,max(1,round(bitmap.height*3*XDPI/YDPI))),Image.Resampling.NEAREST)
    preview.save(directory/'preview.png')
    data=b''.join(r[3] for r in requests if r[0]==0x57)
    (directory/'printer-data.bin').write_bytes(data)
    return dict(source=str(source),width_dots=bitmap.width,height_dots=bitmap.height,
                bands=math.ceil(bitmap.height/7),width_mm=round(bitmap.width/XDPI*25.4,2),
                paper_advance_mm=round(math.ceil(bitmap.height/7)/9*25.4,2),
                payload_sha256=hashlib.sha256(data).hexdigest(),
                preview='preview.png',exact_raster='raster.png')
