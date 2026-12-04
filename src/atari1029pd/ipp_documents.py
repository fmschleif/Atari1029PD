"""IPP option validation and raster jobs, before opening hardware."""
import re
from .raster import XDPI,YDPI,MAX_WIDTH,encode,artifacts
from .raster_input import pages
from PIL import Image,ImageOps


def page_selection(value,count):
    if not value:return list(range(1,count+1))
    selected=set()
    for token in value.split(','):
        match=re.fullmatch(r'([1-9][0-9]*)(?:-([1-9][0-9]*))?',token)
        if not match:raise ValueError('Invalid page-ranges')
        start=int(match[1]);end=int(match[2] or start)
        if start>end or end>count:raise ValueError('Page range outside document')
        selected.update(range(start,end+1))
    return sorted(selected)


def collection(value):
    tokens=re.findall(r'[{}=]|[^\s{},=]+',value)
    def read(index):
        result={}
        if index>=len(tokens) or tokens[index]!='{':raise ValueError('Invalid media-col')
        index+=1
        while index<len(tokens) and tokens[index]!='}':
            key=tokens[index];index+=1
            if key in result or index>=len(tokens) or tokens[index]!='=':raise ValueError('Invalid media-col member')
            index+=1
            if index>=len(tokens):raise ValueError('Invalid media-col value')
            if tokens[index]=='{':item,index=read(index)
            else:item=tokens[index];index+=1
            result[key]=item
        if index>=len(tokens):raise ValueError('Unterminated media-col')
        return result,index+1
    result,index=read(0)
    if index!=len(tokens):raise ValueError('Trailing media-col data')
    return result


def validate_options(env):
    supported={
        'IPP_COPIES':{'1'},'IPP_SIDES':{'one-sided'},'IPP_NUMBER_UP':{'1'},
        'IPP_ORIENTATION_REQUESTED':{'portrait','3'},'IPP_PRINT_COLOR_MODE':{'monochrome','auto'},
        'IPP_PRINT_QUALITY':{'normal','4'},'IPP_PRINT_SCALING':{'none'},
        'IPP_MEDIA':{'iso_a4_210x297mm','A4'},'IPP_PRINTER_RESOLUTION':{'60x63dpi'},
        'IPP_JOB_SHEETS':{'none'},'IPP_FINISHINGS':{'none','3'},
    }
    for name,values in supported.items():
        if name in env and env[name] not in values:raise ValueError('Unsupported '+name+': '+env[name])
    if env.get('IPP_DOCUMENT_PASSWORD'):raise ValueError('Encrypted documents not supported')
    if env.get('IPP_MEDIA_COL'):
        col=collection(env['IPP_MEDIA_COL'])
        allowed={'media-size','media-size-name','media-left-margin','media-right-margin','media-top-margin','media-bottom-margin'}
        if set(col)-allowed:raise ValueError('Unsupported media-col member')
        if 'media-size-name' in col and col['media-size-name']!='iso_a4_210x297mm':raise ValueError('Only A4 supported')
        if 'media-size' in col and col['media-size']!={'x-dimension':'21000','y-dimension':'29700'}:raise ValueError('Only A4 supported')
        for name,minimum in [('left',340),('right',340),('top',0),('bottom',67)]:
            value=col.get('media-'+name+'-margin',str(minimum))
            if not isinstance(value,str) or not value.isdigit() or not minimum<=int(value)<=10000:raise ValueError('Unsupported media margin')


def raster_job(source,method,directory,selection=None,layout="Compact"):
    # Fully decode every page before ANY SIO command, including unselected pages.
    decoded=list(pages(source))
    chosen=page_selection(selection,len(decoded))
    requests=[(83,0x4e,1,b'')];metadata=[]
    for number in chosen:
        image,xdpi,ydpi=decoded[number-1]
        width=round(image.width/xdpi*XDPI);height=round(image.height/ydpi*YDPI)
        image=image.resize((width,height),Image.Resampling.LANCZOS)
        left=max(0,(image.width-MAX_WIDTH)//2)
        image=image.crop((left,0,min(image.width,left+MAX_WIDTH),min(image.height,735)))
        bitmap=image.convert('1',dither=Image.Dither.FLOYDSTEINBERG) if method=='Dither' else image.point(lambda v:255 if v>=160 else 0,mode='1')
        if layout=='Compact':
            ink=ImageOps.invert(bitmap.convert('L')).getbbox()
            if ink is None:
                metadata.append(dict(page=number,blank=True,paper_advance_mm=0))
                continue
            # Preserve top/left placement and physical type size, trim only
            # the unused tail. Do not feed the rest of the A4 canvas.
            bitmap=bitmap.crop((0,0,bitmap.width,ink[3]))
        rows=encode(bitmap)
        folder=directory/f'page-{number:03d}';folder.mkdir()
        meta=artifacts(bitmap,rows,folder,source)
        bands=(bitmap.height+6)//7
        if layout=='Page':
            rows.append((87,0x4e,1,b'\x1b9'.ljust(40,b'\0')))
            rows.extend([(87,0x4e,1,b'\x9b'.ljust(40,b'\0'))]*(105-bands))
            rows.append((87,0x4e,1,b'\x1b6'.ljust(40,b'\0')))
        requests.extend(rows);metadata.append(dict(page=number,**meta))
    return dict(format='atari1029pd-cups-v1',pages=metadata,page_size='A4',content_layout=layout,page_advance_mm=105*25.4/9 if layout=='Page' else None,
                requests=[dict(command=c,aux1=a,aux2=b,payload_hex=d.hex()) for c,a,b,d in requests])
