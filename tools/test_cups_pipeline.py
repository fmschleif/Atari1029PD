#!/usr/bin/python3
"""Exercise the local CUPS filter chain and simulated SIO. Never opens hardware."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from atari1029pd.cups_driver import ROOT,validate_job,run_job

with tempfile.TemporaryDirectory(prefix='atari1029-cups-check-') as td:
    base=Path(td);filters=base/'serverbin/filter';filters.mkdir(parents=True)
    for item in Path('/usr/lib/cups/filter').iterdir():
        if item.name!='atari1029pd-filter':(filters/item.name).symlink_to(item)
    driver=filters/'atari1029pd-filter'
    driver.write_text('#!/usr/bin/python3\nimport sys\nsys.path.insert(0,'+repr(str(ROOT/'src'))+')\nfrom atari1029pd.cups_driver import filter_main\nsys.exit(filter_main())\n')
    driver.chmod(0o755)
    config=base/'cups-files.conf';config.write_text('ServerBin '+str(base/'serverbin')+'\n')
    result=subprocess.run(['cupsfilter','-c',str(config),'-p',str(ROOT/'cups/Atari1029.ppd'),
                           '-e','-m','printer/Atari1029','-o','page-ranges=1',
                           '-o','pdftopdfAutoRotate=false','-o','orientation-requested=3',str(ROOT/'examples/pdf-test.pdf')],
                          capture_output=True,timeout=90)
    if result.returncode:
        print(result.stderr.decode(errors='replace'),file=sys.stderr);sys.exit(1)
    job=json.loads(result.stdout);validate_job(job)
    if len(job['pages'])!=1:raise RuntimeError('CUPS-Seitenauswahl nicht angewendet')
    if job['pages'][0]['width_dots']<=job['pages'][0]['height_dots']:
        raise RuntimeError('Testgrafik wurde unerwartet gedreht')
    print('CUPS-Filterkette, Ausrichtung und Seitenauswahl erfolgreich. SIO wird nur simuliert.')
    code=run_job(job,'SIMULATED',ROOT/'logs',mock=True)
    print('Simulation:', 'OK' if code==0 else 'FEHLER')
    sys.exit(code)
