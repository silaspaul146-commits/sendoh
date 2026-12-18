"""How code delivery went, for the SMS test run. Prints counts and timings, never numbers.

On Render (Shell): python -m app.identity.sms_report 24   (the last 24 hours)
"""
import json
import sys
import time

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.identity.sms import summary

if __name__ == '__main__':
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 24
    engine = create_engine(load_settings().database_url)
    with Session(engine) as db:
        print(json.dumps(summary(db, int(time.time() - hours * 3600)), indent=2))
