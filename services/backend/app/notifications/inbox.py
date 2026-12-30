"""Private notifications. Creation shares the business transaction."""
import hashlib
import time
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update, func, or_, and_
from sqlalchemy.exc import IntegrityError
from app.payments.mode import active
from app.core.models import (Notification, PushDevice, PushDelivery, Participant, Collection,
                     PhoneIdentity, AuthSession, RefreshSession, User, MoneyRequest, PersonOrder, PersonQuote)

KINDS = {
    'SETTLEMENT_DELIVERED': 'Settlement delivered',
    'SETTLEMENT_RECEIVED': 'You received a payout',
    'SETTLEMENT_REVIEW': 'Settlement needs attention',
    'COLLECTION_SETTLED': 'Collection settled',
    'CASH_RECORDED': 'Cash recorded',
    'RECEIVING_SETUP_NEEDED': 'Someone wants to pay you',
    'RECEIVING_CHANGED': 'Your receiving number changed',
    'NEW_SIGN_IN': 'New sign-in on another phone',
    'ROUND_STARTED': 'A new round is open',
    'CASH_FLAGGED': 'Cash record flagged',
    'CONTRIBUTION_CONFIRMED': 'Contribution confirmed',
    'CONTRIBUTION_RECEIPT': 'Your contribution is confirmed',
    'CONTRIBUTION_REMINDER': 'Contribution reminder',
    'PERSON_RECEIVED': 'Payment received',
    'PERSON_DELIVERED': 'Payment delivered',
    'PERSON_FAILED': 'Payment failed',
    'PERSON_REVIEW': 'Payment needs review',
    'REQUEST_RECEIVED': 'You received a money request',
    'REQUEST_DECLINED': 'Your money request was declined',
    'REQUEST_CANCELLED': 'A money request was cancelled',
    'TEST_PAYMENT': 'A test contribution was recorded',
    'INVITED': 'You have a collection invitation',
    'ACCEPTED': 'Someone joined your collection',
    'DECLINED': 'Someone declined your invitation',
    'CANCELLED': 'A collection invitation was cancelled',
}

def emit(db, recipient, participant, kind, deliver=True, event_id=None, payment_id=None):
    if not recipient:
        return
    event = f'{participant.id}:{participant.invitation_version}:{kind}:{recipient}' if event_id is None else f'{kind}:{event_id}:{recipient}'
    if db.scalar(select(Notification.id).where(Notification.event_key == event)):
        return
    now = int(time.time())
    # Savepoint handles overlapping phone-invitation materialization safely.
    try:
        with db.begin_nested():
            n = Notification(user_id=recipient, collection_id=participant.collection_id,
                participant_id=participant.id, invitation_version=participant.invitation_version,
                kind=kind, event_key=event, created_at=now, payment_id=payment_id)
            db.add(n)
            db.flush()
            devices = db.scalars(select(PushDevice).where(PushDevice.user_id == recipient,
                PushDevice.active == 1, PushDevice.expires_at > now)).all() if deliver else []
            for device in devices:
                db.add(PushDelivery(notification_id=n.id, device_id=device.id,
                    token_hash=device.token_hash, family_id=device.family_id, due_at=now))
            db.flush()
    except IntegrityError:
        if not db.scalar(select(Notification.id).where(Notification.event_key == event)):
            raise

def notify(db, recipient, kind, event_key, **fields):
    """Create one deduplicated notification (and its push jobs) not tied to an invitation."""
    if not recipient or db.scalar(select(Notification.id).where(Notification.event_key == event_key)):
        return
    now = int(time.time())
    try:
        with db.begin_nested():
            n = Notification(user_id=recipient, kind=kind, event_key=event_key, created_at=now, **fields)
            db.add(n)
            db.flush()
            for device in db.scalars(select(PushDevice).where(PushDevice.user_id == recipient,
                    PushDevice.active == 1, PushDevice.expires_at > now)).all():
                db.add(PushDelivery(notification_id=n.id, device_id=device.id,
                    token_hash=device.token_hash, family_id=device.family_id, due_at=now))
            db.flush()
    except IntegrityError:
        if not db.scalar(select(Notification.id).where(Notification.event_key == event_key)):
            raise

def materialize_invitations(db, user):
    phone = db.scalar(select(PhoneIdentity.phone).where(PhoneIdentity.user_id == user.id))
    target = Participant.invited_user_id == user.id
    if phone:
        target = or_(target, and_(Participant.invited_user_id.is_(None), Participant.invited_phone == phone))
    for p in db.scalars(select(Participant).join(Collection).where(target,
        Participant.invitation_state == 'PENDING', Participant.expires_at > int(time.time()),
        Collection.status == 'ACTIVE').limit(200)):
        # Backfill the inbox without a burst of historical push alerts.
        emit(db, user.id, p, 'INVITED', deliver=False)

def serialize(db, n):
    if n.order_id:
        o = db.get(PersonOrder, n.order_id)
        q = db.get(PersonQuote, o.quote_id)
        sender = db.get(User, o.payer_id).display_name
        recipient = db.get(User, o.beneficiary_id).display_name
        amount = q.amounts['recipient_amount']
        title = {
            'PERSON_RECEIVED': f'{sender} sent you {amount} FCFA',
            'PERSON_DELIVERED': f'{amount} FCFA delivered to {recipient}',
            'PERSON_FAILED': f'Payment of {amount} FCFA to {recipient} failed',
            'PERSON_REVIEW': f'Payment of {amount} FCFA to {recipient} needs review',
        }[n.kind]
        return dict(id=n.id, kind=n.kind, title=title, order_id=o.id, request_id=o.request_id,
            collection_name='Payment update', created_at=n.created_at, read_at=n.read_at,
            invitation_available=False)
    if n.settlement_id:
        return settlement_notification(db, n)
    if n.payment_id:
        return contribution_view(db, n)
    if n.request_id:
        r = db.get(MoneyRequest, n.request_id)
        return dict(id=n.id, kind=n.kind, title=KINDS[n.kind], request_id=n.request_id,
            collection_name=r.reason if r else 'Money request', created_at=n.created_at,
            read_at=n.read_at, invitation_available=False)
    if n.kind == 'RECEIVING_CHANGED':
        from app.payments.payout_guard import changed_title
        return dict(id=n.id, kind=n.kind, collection_name='Security',
            title=changed_title(db, n.user_id, n.event_key),
            created_at=n.created_at, read_at=n.read_at, invitation_available=False)
    if n.kind == 'NEW_SIGN_IN':
        from app.identity.devices import sign_in_title
        return dict(id=n.id, kind=n.kind, collection_name='Security',
            title=sign_in_title(db, n.event_key),
            created_at=n.created_at, read_at=n.read_at, invitation_available=False)
    if n.kind == 'ADMIN_ALERT':
        from app.admin.alerts import title as alert_title
        return dict(id=n.id, kind=n.kind, collection_name='Sendoh admin',
            title=alert_title(db, n.event_key),
            created_at=n.created_at, read_at=n.read_at, invitation_available=False)
    if n.kind == 'RECEIVING_SETUP_NEEDED':
        payer = db.get(User, n.event_key.split(':')[1])
        return dict(id=n.id, kind=n.kind, collection_name='Receiving details',
            title=f"{payer.display_name if payer else 'Someone'} wants to pay you. Set where you receive money.",
            created_at=n.created_at, read_at=n.read_at, invitation_available=False)
    c = db.get(Collection, n.collection_id)
    p = db.get(Participant, n.participant_id)
    available = bool(p and c and c.status == 'ACTIVE' and
        p.invitation_version == n.invitation_version and p.invitation_state == 'PENDING' and
        (p.expires_at or 0) > int(time.time()))
    title = KINDS[n.kind]
    if n.kind == 'CONTRIBUTION_REMINDER':
        title = f'Contribution reminder for {c.name}' if c else 'Collection reminder'
    if n.kind == 'ROUND_STARTED' and c:
        # The round this notification announced, not whichever round is current now.
        title = f"Round {n.event_key.split(':')[2]} of {c.name} is open"
    if n.kind in ('CASH_RECORDED', 'CASH_FLAGGED'):
        from app.core.models import CashRecord
        from app.collections.contribution_state import money
        record = db.scalar(select(CashRecord).where(CashRecord.participant_id == n.participant_id))
        name = c.name if c else 'a collection'
        if n.kind == 'CASH_RECORDED':
            organizer = db.get(User, c.organizer_id).display_name if c else 'The organizer'
            title = (f'{organizer} recorded {money(record.amount)} cash from you for {name}'
                     if record else f'Your cash record for {name} changed')
        else:
            member = db.get(User, p.user_id).display_name if p and p.user_id else 'A member'
            title = f'{member} flagged their cash record for {name}'
    return dict(id=n.id, kind=n.kind, title=title, collection_id=n.collection_id,
        collection_name=c.name if c else 'Collection', participant_id=n.participant_id,
        created_at=n.created_at, read_at=n.read_at,
        invitation_version=n.invitation_version,
        invitation_available=available if n.kind == 'INVITED' else False)

def settlement_notification(db, n):
    from app.core.models import Settlement
    from app.collections.contribution_state import money
    s = db.get(Settlement, n.settlement_id)
    c = db.get(Collection, n.collection_id)
    name = c.name if c else 'your collection'
    wallet = 'MTN MoMo' if s and s.method == 'MTN' else 'Orange Money'
    receiver_id = (s.beneficiary_id or s.organizer_id) if s else None
    receiver = db.get(User, receiver_id).display_name if receiver_id else 'the organizer'
    to_organizer = s is not None and receiver_id == s.organizer_id
    if s is None:
        delivered = 'Settlement delivered'
    elif to_organizer:
        delivered = f'{money(s.payout_amount)} from {name} delivered to your {wallet}'
    else:
        delivered = f"{money(s.payout_amount)} from {name} delivered to {receiver}'s {wallet}"
    title = {
        'SETTLEMENT_DELIVERED': delivered,
        'SETTLEMENT_RECEIVED': (f'You received {money(s.payout_amount)} from {name} on your {wallet}'
                                if s else 'You received a payout'),
        'SETTLEMENT_REVIEW': f'Payout for {name} needs attention. Nobody is charged again.',
        'COLLECTION_SETTLED': f'{name} is settled. Settlement delivered to {receiver}.',
    }[n.kind]
    return dict(id=n.id, kind=n.kind, title=title, collection_id=n.collection_id,
        collection_name=name, participant_id=n.participant_id, settlement_id=n.settlement_id,
        environment=active(), created_at=n.created_at, read_at=n.read_at,
        invitation_available=False)

def contribution_view(db, n):
    from app.core.models import ProviderPayment
    from app.collections.contribution_state import money
    pay = db.get(ProviderPayment, n.payment_id)
    c = db.get(Collection, n.collection_id)
    name = c.name if c else 'a collection'
    payer = db.get(User, pay.payer_id).display_name if pay else 'A member'
    amount = money(pay.amount) if pay else 'A contribution'
    if n.kind == 'CONTRIBUTION_CONFIRMED':
        title = f'{payer} contributed {amount} to {name}'
    else:
        title = f'Your {amount} contribution to {name} is confirmed'
    # Sandbox money is labelled at the record, never passed off as real funds.
    return dict(id=n.id, kind=n.kind, title=title, collection_id=n.collection_id,
        collection_name=name, participant_id=n.participant_id, payment_id=n.payment_id,
        environment=active(), created_at=n.created_at, read_at=n.read_at,
        invitation_available=False)

class RegisterDevice(BaseModel):
    model_config = ConfigDict(extra='forbid')
    token: str = Field(min_length=20, max_length=4096, pattern=r'^\S+$')
    platform: Literal['android', 'ios']

def family_for(db, user, credentials, environment):
    session = db.get(AuthSession, hashlib.sha256(credentials.credentials.encode()).hexdigest())
    if session and session.family_id:
        refresh = db.scalar(select(RefreshSession).where(RefreshSession.family_id == session.family_id,
            RefreshSession.consumed == 0, RefreshSession.expires_at > int(time.time())))
        if refresh:
            return session.family_id, refresh.expires_at
        raise HTTPException(401, 'Sign in again to enable notifications.')
    if environment == 'development':
        return 'dev:' + user.id, int(time.time()) + 86400
    raise HTTPException(401, 'Sign in again to enable notifications.')

def router(database, actor, bearer, settings, push_enabled):
    routes = APIRouter(prefix='/api/v1/me')

    @routes.get('/notifications')
    def inbox(before: str | None = Query(default=None, max_length=36),
              user=Depends(actor), db=Depends(database)):
        materialize_invitations(db, user)
        db.commit()
        query = select(Notification).where(Notification.user_id == user.id,
                                           Notification.cleared_at.is_(None))
        if before:
            cursor = db.scalar(select(Notification).where(Notification.id == before, Notification.user_id == user.id))
            if not cursor:
                raise HTTPException(404, 'Notification not found.')
            query = query.where(or_(Notification.created_at < cursor.created_at,
                and_(Notification.created_at == cursor.created_at, Notification.id < cursor.id)))
        rows = db.scalars(query.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(51)).all()
        unread = db.scalar(select(func.count()).select_from(Notification).where(
            Notification.user_id == user.id, Notification.read_at.is_(None),
            Notification.cleared_at.is_(None)))
        return dict(items=[serialize(db, n) for n in rows[:50]], unread_count=unread,
                    next_cursor=rows[49].id if len(rows) > 50 else None, push_available=push_enabled)

    @routes.post('/notifications/{notification_id}/read')
    def read(notification_id: str, user=Depends(actor), db=Depends(database)):
        n = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id))
        if not n:
            raise HTTPException(404, 'Notification not found.')
        db.execute(update(Notification).where(Notification.id == n.id, Notification.read_at.is_(None))
                   .values(read_at=int(time.time())))
        db.commit()
        return {'ok': True}

    @routes.post('/notifications/{notification_id}/clear')
    def clear(notification_id: str, user=Depends(actor), db=Depends(database)):
        now = int(time.time())
        result = db.execute(update(Notification).where(
            Notification.id == notification_id, Notification.user_id == user.id)
            .values(cleared_at=now, read_at=func.coalesce(Notification.read_at, now)))
        if result.rowcount != 1:
            db.rollback()
            raise HTTPException(404, 'Notification not found.')
        db.commit()
        return {'ok': True}

    @routes.post('/notifications/clear-all')
    def clear_all(user=Depends(actor), db=Depends(database)):
        now = int(time.time())
        result = db.execute(update(Notification).where(
            Notification.user_id == user.id, Notification.cleared_at.is_(None))
            .values(cleared_at=now, read_at=func.coalesce(Notification.read_at, now)))
        db.commit()
        return {'cleared': result.rowcount}

    @routes.post('/push-devices/register')
    def register(data: RegisterDevice, user=Depends(actor), credentials=Depends(bearer), db=Depends(database)):
        if not push_enabled:
            raise HTTPException(409, 'Push alerts are not configured yet. Your inbox still works.')
        family, expiry = family_for(db, user, credentials, settings.environment)
        hashed = hashlib.sha256(data.token.encode()).hexdigest()
        # Lock the account to serialize its device-limit check on PostgreSQL.
        db.scalar(select(User).where(User.id == user.id).with_for_update())
        device = db.scalar(select(PushDevice).where(PushDevice.token_hash == hashed).with_for_update())
        now = int(time.time())
        # A refresh-token family belongs to one app installation/login. Token
        # rotation must replace that family's old registration, not consume a
        # new device slot. Old queued jobs are safely skipped by the worker.
        db.execute(update(PushDevice).where(PushDevice.user_id == user.id,
            PushDevice.family_id == family, PushDevice.token_hash != hashed).values(active=0))
        count = db.scalar(select(func.count()).select_from(PushDevice).where(PushDevice.user_id == user.id,
            PushDevice.active == 1, PushDevice.expires_at > now, PushDevice.token_hash != hashed))
        if count >= 5:
            raise HTTPException(409, 'Push alerts are enabled on five devices. Disable one first.')
        if device is None:
            device = PushDevice(token_hash=hashed)
            db.add(device)
        device.user_id, device.family_id = user.id, family
        device.token, device.platform, device.active = data.token, data.platform, 1
        device.updated_at, device.expires_at = now, expiry
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, 'Something changed on this phone. Please try again.')
        return {'id': device.id, 'enabled': True}

    @routes.post('/push-devices/disable')
    def disable(user=Depends(actor), credentials=Depends(bearer), db=Depends(database)):
        family, _ = family_for(db, user, credentials, settings.environment)
        db.execute(update(PushDevice).where(PushDevice.user_id == user.id, PushDevice.family_id == family)
                   .values(active=0))
        db.commit()
        return {'ok': True}

    @routes.get('/notifications/{notification_id}')
    def notification_detail(notification_id: str, user=Depends(actor), db=Depends(database)):
        n = db.get(Notification, notification_id)
        if not n or n.user_id != user.id:
            raise HTTPException(404, 'Notification not found.')
        return serialize(db, n)

    return routes
