"""CUPS PDF filter and backend. Failures STOP the queue, never retry print data."""
from contextlib import ExitStack,redirect_stdout
import io
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tempfile
from urllib.parse import urlparse
from .raster import load_source,convert,encode,artifacts,document_bitmap
from PIL import ImageOps
from .protocol import SIOHost,EXPECTED_STATUS
from .transport import device_lock,switch_mode,SerialWire
from .devices import discover,select_adapter,rediscover
from .mock import MockWire
from .report import Report

ROOT=Path(__file__).resolve().parents[2]
MAX_BYTES=64*1024*1024


def options(text):
    return dict(token.split('=',1) for token in shlex.split(text) if '=' in token)


def interrupted(signum,frame):
    raise KeyboardInterrupt('CUPS-Auftrag abgebrochen; Papier vor Neustart pruefen')


def make_job(pdf,opts,directory,page_ranges=None):
    info=subprocess.run(['pdfinfo',str(pdf)],capture_output=True,text=True,timeout=30)
    match=re.search(r'^Pages:\s+(\d+)',info.stdout,re.M)
    if info.returncode or not match:raise ValueError('PDF-Seitenzahl nicht lesbar: '+info.stderr.strip())
    count=int(match[1])
    if not 1<=count<=50:raise ValueError('CUPS: 1..50 Seiten pro Auftrag erlaubt')
    size=opts.get('PageSize',opts.get('media','A4')).split(',')[0]
    if size not in ('A4','Letter'):raise ValueError('Nur A4 und Letter unterstuetzt')
    pitch=297 if size=='A4' else 279.4
    total_bands=round(pitch/25.4*9)
    method='threshold' if opts.get('RasterMode','Dither')=='Threshold' else 'dither'
    compact=opts.get('ContentLayout','Compact')!='Page'
    requests=[(83,0x4e,1,b'')];pages=[]
    from .ipp_documents import page_selection
    for page in page_selection(page_ranges,count):
        if opts.get('DocumentScale','Actual')=='Fit':
            bitmap=convert(load_source(pdf,page,True),180,min(270,pitch-20),method)
        else:
            bitmap=document_bitmap(pdf,page,total_bands*7,method)
        # CUPS can center a tiny source on an A4 canvas. Compact output
        # removes that surrounding whitespace at the final dot resolution.
        if compact:
            box=ImageOps.invert(bitmap.convert('L')).getbbox()
            if box is None:
                pages.append(dict(page=page,blank=True));continue
            bitmap=bitmap.crop(box)
        rows=encode(bitmap)
        if directory is not None:
            folder=Path(directory)/f'page-{page:03d}';folder.mkdir()
            meta=artifacts(bitmap,rows,folder,pdf)
        else:meta=dict(width_dots=bitmap.width,height_dots=bitmap.height)
        bands=(bitmap.height+6)//7
        if bands>total_bands:raise ValueError('Seitenraster groesser als Papierlaenge')
        # encode restores 6 LPI; select 9 LPI again before blank-band page advance.
        if not compact:
            rows.append((87,0x4e,1,b'\x1b9'.ljust(40,b'\0')))
            rows.extend([(87,0x4e,1,b'\x9b'.ljust(40,b'\0'))]*(total_bands-bands))
            rows.append((87,0x4e,1,b'\x1b6'.ljust(40,b'\0')))
        requests.extend(rows);pages.append(dict(page=page,**meta))
    return dict(format='atari1029pd-cups-v1',pages=pages,page_size=size,
                content_layout='Compact' if compact else 'Page',
                page_advance_mm=None if compact else total_bands*25.4/9,
                requests=[dict(command=c,aux1=a,aux2=b,payload_hex=d.hex()) for c,a,b,d in requests])


def validate_job(document):
    if document.get('format')!='atari1029pd-cups-v1':raise ValueError('Unbekanntes Spoolformat')
    rows=document.get('requests')
    if not isinstance(rows,list) or not 1<=len(rows)<=100000:raise ValueError('Ungueltige Spoolgroesse')
    result=[]
    for n,row in enumerate(rows):
        c,a,b=row['command'],row['aux1'],row['aux2'];data=bytes.fromhex(row['payload_hex'])
        if not all(type(v) is int and 0<=v<=255 for v in (c,a,b)):raise ValueError('Ungueltiger Befehl')
        if n==0:
            if (c,a,b,data)!=(83,0x4e,1,b''):raise ValueError('Status muss zuerst stehen')
        elif c!=87 or a!=0x4e or b!=1 or len(data)!=40:raise ValueError('Nur 40-Byte-WRITE erlaubt')
        result.append((c,a,b,data))
    return result


def filter_main(argv=None):
    argv=sys.argv if argv is None else argv
    signal.signal(signal.SIGTERM,interrupted)
    try:
        if len(argv) not in (6,7):raise ValueError('CUPS-Filterargumente fehlen')
        if argv[4]!='1':raise ValueError('Bitte genau eine Kopie pro Auftrag waehlen')
        with tempfile.TemporaryDirectory(prefix='atari1029-filter-') as td:
            if len(argv)==7:pdf=Path(argv[6])
            else:
                pdf=Path(td)/'input.pdf'
                data=sys.stdin.buffer.read(MAX_BYTES+1)
                if len(data)>MAX_BYTES:raise ValueError('PDF groesser als 64 MiB')
                pdf.write_bytes(data)
            if pdf.stat().st_size>MAX_BYTES:raise ValueError('PDF groesser als 64 MiB')
            job=make_job(pdf,options(argv[5]),None)
            json.dump(job,sys.stdout);sys.stdout.flush()
        return 0
    except BaseException as exc:
        print('ERROR: Atari1029PD Filter: '+(str(exc) or type(exc).__name__),file=sys.stderr)
        return 1


def run_job(document,serial,log_dir,mock=False,before_request=None):
    requests=validate_job(document)
    report=Report(log_dir,'cups','mock' if mock else 'hardware')
    report.plan(requests);report.summary['pages']=document['pages']
    report.summary['page_advance_mm']=document['page_advance_mm']
    try:
        with ExitStack() as stack:
            if mock:wire=MockWire(report)
            else:
                adapter=select_adapter(discover(),serial=serial)
                report.summary['adapter']=adapter.as_dict()
                stack.enter_context(device_lock(serial))
                switch_mode(ROOT,adapter,'1050',report)
                wire=SerialWire(rediscover(serial),report);stack.callback(wire.close)
            host=SIOHost(wire,report,sleep=(lambda _:None) if mock else __import__('time').sleep)
            for i,(c,a,b,data) in enumerate(requests):
                if before_request:before_request()
                result=host.transact(c,a,b,data)
                if i==0 and result!=EXPECTED_STATUS:raise RuntimeError('Abweichender 1029-Status')
            report.summary['confirmed_transactions']=host.number
        report.finish('mock_pass' if mock else 'hardware_pass',hardware_verified=not mock)
        return 0
    except BaseException as exc:
        report.finish('failed',error=exc,print_outcome_uncertain=getattr(exc,'ambiguous',False))
        print('ERROR: Atari1029PD: '+(str(exc) or type(exc).__name__),file=sys.stderr)
        print('ERROR: Warteschlange angehalten. Keine automatische Wiederholung; Papier pruefen. Log: '+str(report.directory),file=sys.stderr)
        return 4  # CUPS_BACKEND_STOP


def backend_main(argv=None):
    argv=sys.argv if argv is None else argv
    signal.signal(signal.SIGTERM,interrupted)
    if len(argv)==1:
        for a in discover():print(f'direct atari1029:/{a.serial} "Atari 1029" "Atari 1029 via Lotharek ({a.serial})"')
        return 0
    try:
        if len(argv) not in (6,7) or argv[4]!='1':raise ValueError('Genau eine Kopie pro Auftrag erlaubt')
        uri=urlparse(os.environ.get('DEVICE_URI',''))
        serial=uri.path.lstrip('/')
        if uri.scheme!='atari1029' or uri.netloc or not re.fullmatch(r'[A-Za-z0-9_-]+',serial):raise ValueError('Ungueltige Geraete-URI')
        if len(argv)==7:
            with open(argv[6],'rb') as f:data=f.read(MAX_BYTES+1)
        else:data=sys.stdin.buffer.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES:raise ValueError('Spooldatei zu gross')
        document=json.loads(data)
        return run_job(document,serial,Path('/var/log/atari1029pd'))
    except BaseException as exc:
        print('ERROR: Atari1029PD Backend: '+(str(exc) or type(exc).__name__),file=sys.stderr)
        return 4
