import argparse
from contextlib import ExitStack
import ctypes.util
import importlib.util
import json
import os
from pathlib import Path
import sys
import time
from . import __version__
from .devices import discover, select_adapter, rediscover
from .patterns import text_blocks, diamond
from .protocol import SIOHost,EXPECTED_STATUS
from .report import Report
from .transport import device_lock,switch_mode,SerialWire
from .mock import MockWire

ROOT=Path(__file__).resolve().parents[2]


def parser():
    p=argparse.ArgumentParser(description='Atari1029PD: direkte Linux/SIO-Druckertests. Ohne --execute nur Vorschau.')
    p.add_argument('test',choices=['devices','doctor','switch','status','text','graphics','stress','image','pdf'])
    p.add_argument('source',nargs='?',type=Path,help='Bild- oder PDF-Datei fuer image/pdf')
    p.add_argument('--page',type=int,default=1,help='Einzelne PDF-Seite, beginnend bei 1')
    p.add_argument('--width-mm',type=float,default=180,help='Maximale Bildbreite, 1..203.2 mm')
    p.add_argument('--height-mm',type=float,default=270,help='Maximale Bildhoehe, 1..280 mm')
    p.add_argument('--method',choices=['threshold','dither'],default='threshold')
    p.add_argument('--threshold',type=int,default=160,help='Schwellwert 0..255 fuer Schwarzweiss')
    p.add_argument('--execute',action='store_true',help='Hardwarezugriff bzw. echten Druck ausdruecklich starten')
    p.add_argument('--mock',action='store_true',help='Alle Transaktionen simulieren, kein Hardwarezugriff')
    p.add_argument('--serial',help='USB-Seriennummer; sonst eindeutigen Lotharek automatisch finden')
    p.add_argument('--device',help='Optional /dev/ttyUSB0 oder stabiler /dev/serial/by-id-Pfad')
    p.add_argument('--no-switch',action='store_true',help='Adapter wurde in dieser USB-Sitzung bereits manuell umgeschaltet')
    p.add_argument('--mode',choices=['1050','sio'],default='1050',help='Nur fuer switch')
    p.add_argument('--early-inverted-rts',action='store_true',help='Nur Adapter vor 15.08.2019 mit invertierter RTS-Leitung')
    p.add_argument('--address',type=lambda x:int(x,0),choices=[0x40,0x45],default=0x40)
    p.add_argument('--repeat',type=int,default=None,help='Status 1..100, Grafik/Stresstest 1..10')
    p.add_argument('--text',default='ATARI 1029 - DIREKT AUS LINUX',help='ASCII-Testtext')
    p.add_argument('--text-file',type=Path,help='ASCII/UTF-8-Datei fuer Texttest')
    p.add_argument('--completion-timeout',type=float,default=30,help='SIO-COMPLETE-Frist in Sekunden')
    p.add_argument('--log-dir',type=Path,default=ROOT/'logs',help='Automatische eindeutige Testprotokoll-Unterordner')
    return p


def inspect():
    adapters=discover()
    return dict(version=__version__,adapters=[a.as_dict() for a in adapters],
                pyserial_available=importlib.util.find_spec('serial') is not None,
                libftdi_available=ctypes.util.find_library('ftdi1'),
                libusb_available=ctypes.util.find_library('usb-1.0'),
                switch_binary_exists=(ROOT/'build/lotharek-switch').exists())


def prepare(args):
    repeat=args.repeat if args.repeat is not None else (3 if args.test=='stress' else 1)
    limit=100 if args.test=='status' else 10
    if not 1<=repeat<=limit:raise ValueError(f'--repeat muss zwischen 1 und {limit} liegen')
    if not .1<=args.completion_timeout<=120:raise ValueError('--completion-timeout muss .1..120 sein')
    if args.mock and args.execute:raise ValueError('--mock und --execute schliessen sich aus')
    if args.test=='status':requests=[(83,0x4e,1,b'')]*repeat
    elif args.test=='text':
        text=args.text_file.read_text() if args.text_file else args.text
        requests=[(83,0x4e,1,b'')]+text_blocks(text)
    elif args.test in ('image','pdf'):
        if args.source is None:raise ValueError('Bitte eine Bild-/PDF-Datei angeben')
        if repeat!=1:raise ValueError('Bild/PDF wird genau einmal gedruckt; --repeat nicht unterstuetzt')
        from .raster import load_source,convert,encode
        args.bitmap=convert(load_source(args.source,args.page,pdf=args.test=='pdf'),args.width_mm,args.height_mm,args.method,args.threshold)
        requests=[(83,0x4e,1,b'')]+encode(args.bitmap)
    elif args.test in ('graphics','stress'):
        requests=[(83,0x4e,1,b'')]+diamond(ROOT)*repeat
    else:requests=[]
    return repeat,requests


def main(argv=None):
    args=parser().parse_args(argv)
    if args.test in ('devices','doctor'):
        details=inspect();print(json.dumps(details,indent=2,ensure_ascii=False))
        if args.test=='doctor':
            report=Report(args.log_dir,args.test,'read-only')
            report.summary['environment']=details
            report.finish('inventory_complete',hardware_verified=False)
            print('Protokoll:',report.directory)
        return 0
    repeat,requests=prepare(args)
    mode='mock' if args.mock else 'hardware' if args.execute else 'dry-run'
    report=Report(args.log_dir,args.test,mode)
    report.summary['configuration']=dict(address=args.address,repeat=repeat,no_switch=args.no_switch,
                                        early_inverted_rts=args.early_inverted_rts,completion_timeout=args.completion_timeout)
    report.plan(requests)
    if hasattr(args,'bitmap'):
        from .raster import artifacts
        report.summary['raster']=artifacts(args.bitmap,requests,report.directory,args.source)
        report.summary['raster'].update(page=args.page if args.test=='pdf' else None,method=args.method,threshold=args.threshold)
        print('Raster:',report.summary['raster'])
        print('Vorschau:',report.directory/'preview.png')
    print(f'Test {args.test}: {len(requests)} SIO-Anfragen, {sum(len(r[3]) for r in requests)} Druckdatenbytes. Modus: {mode}')
    print('Protokoll:',report.directory,flush=True)
    try:
        if mode=='dry-run':
            print('Keine Hardware geoeffnet. --mock simuliert, --execute greift auf den Adapter zu.')
            report.finish('planned_only');return 0
        with ExitStack() as stack:
            if args.mock:
                wire=MockWire(report)
                if args.test=='switch':
                    report(event='mock_switch',mode=args.mode)
                    report.finish('mock_pass');return 0
            else:
                adapter=select_adapter(discover(),args.device,args.serial)
                report.summary['adapter']=adapter.as_dict()
                stack.enter_context(device_lock(adapter.serial))
                if args.test=='switch' or not args.no_switch:
                    switch_mode(ROOT,adapter,args.mode if args.test=='switch' else '1050',report)
                    if args.test=='switch':
                        report.finish('mode_switch_completed',hardware_verified=True);return 0
                    adapter=rediscover(adapter.serial)
                wire=SerialWire(adapter,report,early=args.early_inverted_rts)
                stack.callback(wire.close)
            host=SIOHost(wire,report,args.completion_timeout,sleep=(lambda _:None) if args.mock else time.sleep)
            statuses=[]
            for index,(command,a1,a2,data) in enumerate(requests,1):
                result=host.transact(command,a1,a2,data,address=args.address)
                if command==83:
                    statuses.append(result.hex())
                    print(f'{index}/{len(requests)} STATUS: {result.hex()}'+(' (1029-Referenz)' if result==EXPECTED_STATUS else ' (abweichend)'),flush=True)
                    if args.test!='status' and result!=EXPECTED_STATUS:
                        raise RuntimeError('Abweichende Statusantwort: Drucktest gestoppt. Erst Status/Verkabelung klaeren.')
                else:print(f'{index}/{len(requests)} WRITE: 40 Bytes bestaetigt',flush=True)
                if args.test=='status' and index<len(requests):time.sleep(.2 if args.execute else 0)
            report.summary['status_frames']=statuses
            report.summary['confirmed_transactions']=host.number
        report.finish('hardware_pass' if args.execute else 'mock_pass',hardware_verified=args.execute)
        print('Protokoll vollstaendig. Bei Drucktests jetzt das Papierbild im protocol.txt beurteilen.')
        return 0
    except BaseException as exc:
        report.finish('interrupted' if isinstance(exc,KeyboardInterrupt) else 'failed',error=exc,
                      hardware_verified=False,print_outcome_uncertain=getattr(exc,'ambiguous',False))
        print('FEHLER:',str(exc) or type(exc).__name__,file=sys.stderr)
        print('Keine automatische Wiederholung. Bei Druckdaten erst Papier pruefen.',file=sys.stderr)
        return 130 if isinstance(exc,KeyboardInterrupt) else 1
