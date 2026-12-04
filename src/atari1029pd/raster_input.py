"""Read PWG/Apple raster using the system libcups public raster API.

Header layout: OpenPrinting cups/raster.h, version-2 raster page header.
Supports CUPS 2 cups_page_header2_t and CUPS 3 cups_page_header_t APIs.
The service speaks IPP to clients; it does not depend on a local CUPS scheduler.
"""
import ctypes as C
import ctypes.util
import os
from PIL import Image, ImageOps

class Header(C.Structure):
    _fields_=[(n,C.c_char*64) for n in ('MediaClass','MediaColor','MediaType','OutputType')]
    _fields_ += [(n,C.c_uint*count if count>1 else C.c_uint) for n,count in (
        ('AdvanceDistance',1),('AdvanceMedia',1),('Collate',1),('CutMedia',1),('Duplex',1),
        ('HWResolution',2),('ImagingBoundingBox',4),('InsertSheet',1),('Jog',1),('LeadingEdge',1),
        ('Margins',2),('ManualFeed',1),('MediaPosition',1),('MediaWeight',1),('MirrorPrint',1),
        ('NegativePrint',1),('NumCopies',1),('Orientation',1),('OutputFaceUp',1),('PageSize',2),
        ('Separations',1),('TraySwitch',1),('Tumble',1),('cupsWidth',1),('cupsHeight',1),
        ('cupsMediaType',1),('cupsBitsPerColor',1),('cupsBitsPerPixel',1),('cupsBytesPerLine',1),
        ('cupsColorOrder',1),('cupsColorSpace',1),('cupsCompression',1),('cupsRowCount',1),
        ('cupsRowFeed',1),('cupsRowStep',1),('cupsNumColors',1))]
    _fields_ += [('cupsBorderlessScalingFactor',C.c_float),('cupsPageSize',C.c_float*2),
                 ('cupsImagingBBox',C.c_float*4),('cupsInteger',C.c_uint*16),
                 ('cupsReal',C.c_float*16),('cupsString',(C.c_char*64)*16)]
    _fields_ += [(n,C.c_char*64) for n in ('cupsMarkerType','cupsRenderingIntent','cupsPageSizeName')]


def library():
    name=os.environ.get('ATARI1029PD_CUPS_LIBRARY') or C.util.find_library('cups3') or C.util.find_library('cups')
    if not name:raise RuntimeError('System libcups raster API is required')
    lib=C.CDLL(name)
    modern=not hasattr(lib,'cupsRasterReadHeader2')
    if modern:
        lib.cupsRasterReadHeader2=lib.cupsRasterReadHeader
        lib.cupsRasterWriteHeader2=lib.cupsRasterWriteHeader
        lib.cupsRasterErrorString=lib.cupsRasterGetErrorString
    for function,args,result in (
        ('cupsRasterOpen',[C.c_int,C.c_int],C.c_void_p),
        ('cupsRasterClose',[C.c_void_p],None),
        ('cupsRasterReadHeader2',[C.c_void_p,C.POINTER(Header)],C.c_bool if modern else C.c_uint),
        ('cupsRasterWriteHeader2',[C.c_void_p,C.POINTER(Header)],C.c_bool if modern else C.c_uint),
        ('cupsRasterReadPixels',[C.c_void_p,C.c_void_p,C.c_uint],C.c_uint),
        ('cupsRasterWritePixels',[C.c_void_p,C.c_void_p,C.c_uint],C.c_uint),
        ('cupsRasterErrorString',[],C.c_char_p)):
        method=getattr(lib,function);method.argtypes=args;method.restype=result
    return lib


def pages(path):
    """Yield (gray image, xdpi, ydpi); reject unsupported/truncated input first."""
    lib=library();total=0;number=0
    with open(path,'rb') as source:
        raster=lib.cupsRasterOpen(source.fileno(),0)
        if not raster:raise ValueError('Invalid raster stream')
        try:
            header=Header()
            while lib.cupsRasterReadHeader2(raster,C.byref(header)):
                number+=1
                if number>50:raise ValueError('At most 50 raster pages')
                w,h=header.cupsWidth,header.cupsHeight
                xdpi,ydpi=header.HWResolution
                bpp=header.cupsBitsPerPixel
                if not (1<=w<=10000 and 1<=h<=15000 and w*h<=40000000):raise ValueError('Raster page too large')
                if not (30<=xdpi<=1200 and 30<=ydpi<=1200):raise ValueError('Invalid raster resolution')
                if w/xdpi>8.5 or h/ydpi>12:raise ValueError('Raster page exceeds A4 envelope')
                if header.Duplex or header.NumCopies>1 or header.Orientation:raise ValueError('Unsupported raster copies/duplex/orientation')
                if header.cupsColorOrder!=0:raise ValueError('Raster must use chunky color order')
                # Some CUPS desktop filters encode monochrome jobs as RGB.
                gray=header.cupsColorSpace in (0,3,18) and bpp in (1,8) and header.cupsBitsPerColor==bpp
                rgb=header.cupsColorSpace in (1,19) and bpp==24 and header.cupsBitsPerColor==8
                if not (gray or rgb):
                    raise ValueError('Unsupported raster depth/color space: '+str((header.cupsColorSpace,header.cupsBitsPerColor,bpp)))
                stride=header.cupsBytesPerLine
                if stride<(w*bpp+7)//8 or stride>(w*bpp+7)//8+64:raise ValueError('Invalid raster stride')
                total+=w*h
                if total>128*1024*1024:raise ValueError('Decoded raster exceeds 128 million pixels')
                buf=C.create_string_buffer(stride*h)
                if lib.cupsRasterReadPixels(raster,buf,len(buf))!=len(buf):raise ValueError('Truncated raster pixels')
                mode='RGB' if rgb else '1' if bpp==1 else 'L'
                image=Image.frombytes(mode,(w,h),buf.raw,'raw',mode,stride,1).convert('L')
                if header.cupsColorSpace==3:image=ImageOps.invert(image)
                yield image,xdpi,ydpi
                header=Header()
            error=lib.cupsRasterErrorString()
            if error:raise ValueError('Raster read failed: '+error.decode(errors='replace'))
            if not number:raise ValueError('Raster stream contains no pages')
        finally:lib.cupsRasterClose(raster)


def write_pages(path,images,apple=False,bits=8,rgb=False):
    """Write standard grayscale raster. images yields (image, xdpi, ydpi)."""
    if bits not in (1,8) or (apple or rgb) and bits!=8:raise ValueError('Unsupported output raster depth')
    lib=library()
    with open(path,'wb') as output:
        raster=lib.cupsRasterOpen(output.fileno(),4 if apple else 3)
        if not raster:raise ValueError('Cannot create raster')
        try:
            for image,xdpi,ydpi in images:
                image=image.convert('RGB' if rgb else '1' if bits==1 else 'L')
                h=Header();h.MediaClass=b'PwgRaster';h.HWResolution[:]=xdpi,ydpi
                h.NumCopies=1;h.PageSize[:]=round(image.width/xdpi*72),round(image.height/ydpi*72)
                h.cupsPageSize[:]=image.width/xdpi*72,image.height/ydpi*72
                h.cupsWidth=image.width;h.cupsHeight=image.height
                h.cupsBitsPerColor=bits;h.cupsBitsPerPixel=24 if rgb else bits;h.cupsBytesPerLine=(image.width*h.cupsBitsPerPixel+7)//8
                h.cupsColorSpace=19 if rgb else 18;h.cupsNumColors=3 if rgb else 1;h.cupsPageSizeName=b'iso_a4_210x297mm'
                h.cupsInteger[0]=1;h.cupsInteger[1]=1;h.cupsInteger[2]=1
                if not lib.cupsRasterWriteHeader2(raster,C.byref(h)):raise ValueError('Cannot write raster header')
                data=image.tobytes();buf=C.create_string_buffer(data)
                if lib.cupsRasterWritePixels(raster,buf,len(data))!=len(data):raise ValueError('Cannot write raster pixels')
        finally:lib.cupsRasterClose(raster)
