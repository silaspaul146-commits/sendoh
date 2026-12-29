"""Which money Sendoh moves: test money (SANDBOX) or real money (LIVE).

One switch, SENDOH_MESOMB_MODE on the server: `disabled`, `sandbox` or `live`.
Startup refuses any setting that doesn't add up (see mesomb_payments.configuration),
so the process never runs half live. Every record says which money it is, and
totals only ever count the money the server currently moves: test payments made
before going live never count toward a live collection.
"""
import os

SANDBOX = 'SANDBOX'
LIVE = 'LIVE'


def active() -> str:
    return LIVE if os.getenv('SENDOH_MESOMB_MODE', '').strip().lower() == 'live' else SANDBOX


def is_live() -> bool:
    return active() == LIVE
