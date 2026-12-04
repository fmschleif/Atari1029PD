import json
from pathlib import Path
import textwrap
from .protocol import checksum


def text_blocks(text):
    text=text.replace('\r\n','\n').replace('\r','\n').expandtabs(4)
    if any(ord(c)<32 or ord(c)>126 for c in text if c!='\n'):
        raise ValueError('Texttest akzeptiert druckbares ASCII, Tab und Zeilenumbruch; keine Steuerzeichen/Umlaute')
    blocks=[]
    for line in text.splitlines() or ['']:
        lines=textwrap.wrap(line,width=39,replace_whitespace=False,drop_whitespace=False) or ['']
        for part in lines:blocks.append((0x57,0x4e,0,(part.encode('ascii')+b'\x9b').ljust(40,b' ')))
    return blocks


def diamond(root):
    document=json.loads((root/'fixtures/diamond-capture.json').read_text())
    if document.get('warnings'):raise ValueError('Grafikreferenz hat Capture-Warnungen')
    requests=[]
    for record in document['records']:
        frame=bytes.fromhex(record['command_wire_hex']); data=bytes.fromhex(record['data_wire_hex'])
        if len(frame)!=5 or checksum(frame[:4])!=frame[4] or frame[0]!=64:
            raise ValueError('Grafikreferenz: ungueltiger Befehlsrahmen')
        if (frame[1],frame[2],frame[3])!=(record['command'],record['aux1'],record['aux2']):
            raise ValueError('Grafikreferenz: widerspruechliche Metadaten')
        if frame[1]==87:
            if len(data)!=41 or checksum(data[:-1])!=data[-1]:raise ValueError('Grafikreferenz: Datenpruefsumme ungueltig')
            payload=data[:-1]
        elif frame[1]==83 and not data:payload=b''
        else:raise ValueError('Grafikreferenz: unbekannter Befehl')
        requests.append((frame[1],frame[2],frame[3],payload))
    return requests
