"""The phones an account is signed in on.

Each sign-in is a session family (one access token and its refresh chain).
The list shows every family that can still refresh, with the phone's name
as the app reported it at sign-in. Signing a phone out revokes its family:
its tokens stop working and its push notifications stop.

A sign-in on a new phone while another phone is already signed in sends a
notification to the phones already signed in, so a stranger signing in with
a stolen code does not go unnoticed.
"""
import hashlib
import re
import time

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.core.audit import audit
from app.core.models import AuthSession, RefreshSession, SignInDevice

PLATFORMS = {'android', 'ios', 'web'}


def clean_name(value) -> str:
    text = re.sub(r'[\x00-\x1f\x7f<>]', '', value or '').strip()
    return ' '.join(text.split())[:60] or 'Phone'


def clean_platform(value) -> str:
    value = (value or '').strip().lower()
    return value if value in PLATFORMS else 'other'


def live_families(db, user_id, now=None) -> set[str]:
    now = now or int(time.time())
    return set(db.scalars(select(RefreshSession.family_id).where(
        RefreshSession.user_id == user_id, RefreshSession.consumed == 0,
        RefreshSession.expires_at > now)).all())


def record_sign_in(db, user_id, family_id, name, platform, alert_others):
    """Remember the phone and tell the account's other phones about it."""
    now = int(time.time())
    device = SignInDevice(family_id=family_id, user_id=user_id, name=clean_name(name),
                          platform=clean_platform(platform), signed_in_at=now, last_active_at=now)
    db.add(device)
    db.flush()
    if alert_others:
        from app.notifications.inbox import notify
        notify(db, user_id, 'NEW_SIGN_IN', f'new-sign-in:{family_id}')
    return device


def touch(db, family_id):
    device = db.get(SignInDevice, family_id)
    if device:
        device.last_active_at = int(time.time())


def sign_in_title(db, event_key) -> str:
    device = db.get(SignInDevice, event_key.split(':', 1)[1])
    name = device.name if device else 'another phone'
    return (f'Your account was just signed in on {name}. Not you? Sign that phone out '
            'in Profile, Signed-in phones, then contact Sendoh.')


def _current_family(db, credentials):
    if not credentials:
        return None
    session = db.get(AuthSession, hashlib.sha256(credentials.credentials.encode()).hexdigest())
    return session.family_id if session else None


def router(database, actor, bearer):
    from app.identity.auth import revoke_family
    routes = APIRouter(prefix='/api/v1')

    @routes.get('/me/devices')
    def devices(user=Depends(actor), credentials=Depends(bearer), db=Depends(database)):
        current = _current_family(db, credentials)
        families = live_families(db, user.id)
        known = {d.family_id: d for d in db.scalars(select(SignInDevice).where(
            SignInDevice.family_id.in_(families))).all()} if families else {}
        rows = []
        for family in families:
            d = known.get(family)
            rows.append(dict(id=family, name=d.name if d else 'Phone',
                             platform=d.platform if d else 'other',
                             signed_in_at=d.signed_in_at if d else None,
                             last_active_at=d.last_active_at if d else None,
                             current=family == current))
        rows.sort(key=lambda r: (not r['current'], -(r['last_active_at'] or 0)))
        return dict(devices=rows)

    @routes.post('/me/devices/{family_id}/sign-out')
    def sign_out_one(family_id: str, user=Depends(actor), credentials=Depends(bearer),
                     db=Depends(database)):
        if family_id not in live_families(db, user.id):
            raise HTTPException(404, 'That phone is already signed out.')
        if family_id == _current_family(db, credentials):
            raise HTTPException(409, 'This is the phone you are using. Use Sign out instead.')
        revoke_family(db, family_id)
        audit(db, user.id, 'SIGNED_OUT_PHONE', family_id)
        db.commit()
        return dict(signed_out=1)

    @routes.post('/me/devices/sign-out-others')
    def sign_out_others(user=Depends(actor), credentials=Depends(bearer), db=Depends(database)):
        current = _current_family(db, credentials)
        others = live_families(db, user.id) - {current}
        for family in others:
            revoke_family(db, family)
        audit(db, user.id, 'SIGNED_OUT_OTHER_PHONES', count=len(others))
        db.commit()
        return dict(signed_out=len(others))

    return routes
