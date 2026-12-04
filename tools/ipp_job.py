#!/usr/bin/python3
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from atari1029pd.ipp_app import job_main
sys.exit(job_main())
