from datetime import datetime
import json
import os
from pathlib import Path
import platform
import sys
import time
import uuid


class Report:
    def __init__(self, base, test, mode):
        stamp=datetime.now().astimezone().strftime('%Y%m%d-%H%M%S')
        self.directory=Path(base)/(stamp+'-'+test+'-'+uuid.uuid4().hex[:6])
        self.directory.mkdir(parents=True,exist_ok=False)
        self.file=(self.directory/'events.jsonl').open('w',encoding='utf-8')
        self.summary=dict(schema_version=1,test=test,mode=mode,start=datetime.now().astimezone().isoformat(),
                          python=sys.version.split()[0],kernel=platform.release(),result='running',
                          hardware_verified=False,visual_result='not_assessed')
        self(event='test_start',**self.summary)

    def __call__(self, **event):
        event.update(time=datetime.now().astimezone().isoformat(),monotonic_ns=time.monotonic_ns())
        self.file.write(json.dumps(event,ensure_ascii=False)+'\n');self.file.flush()

    def plan(self,requests):
        rows=[dict(command=cmd,aux1=a1,aux2=a2,payload_hex=data.hex()) for cmd,a1,a2,data in requests]
        (self.directory/'plan.json').write_text(json.dumps(rows,indent=2)+'\n')
        self.summary.update(planned_requests=len(rows),print_payload_bytes=sum(len(r[3]) for r in requests))

    def finish(self, result, error=None, **extra):
        self.summary.update(result=result,end=datetime.now().astimezone().isoformat(),**extra)
        if error is not None:self.summary['error']=str(error)
        self(event='test_end',**self.summary)
        self.file.flush();os.fsync(self.file.fileno());self.file.close()
        (self.directory/'summary.json').write_text(json.dumps(self.summary,indent=2,ensure_ascii=False)+'\n')
        text=['ATARI1029PD TESTPROTOKOLL',f'Test: {self.summary["test"]}',f'Modus: {self.summary["mode"]}',
              f'Ergebnis: {result}',f'Beginn: {self.summary["start"]}',f'Ende: {self.summary["end"]}',
              f'Hardwarezugriff bestaetigt: {self.summary["hardware_verified"]}',
              f'Sichtpruefung: {self.summary["visual_result"]}']
        if error is not None:text.append('Fehler: '+str(error))
        if self.summary.get('test') in ('text','graphics','stress','image','pdf'):
            text += ['', 'Vom Benutzer nach dem Druck ergaenzen:', 'Papierbild korrekt: JA / NEIN',
                     'Fehlerstelle / Foto / Bemerkungen: __________________________']
        (self.directory/'protocol.txt').write_text('\n'.join(text)+'\n')
