"""Account-bound invitations. Public collection tokens never grant membership."""
import hashlib
import json
import time
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import select, update, or_, and_, func
from sqlalchemy.exc import IntegrityError
from app.core.models import User, PhoneIdentity, Participant, Collection, Activity, Idempotency, InvitationRate
from app.core.schemas import Money
from app.collections.service import participant_state, participant_summary, serialize
from app.collections.contribution_state import member_position
from app.notifications.inbox import emit

class InviteInput(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    username: str | None = Field(default=None, pattern=r'^[a-z][a-z0-9_]{2,23}$')
    phone: str | None = Field(default=None, pattern=r'^\+237[26][0-9]{8}$')
    name: str = Field(default='Invited participant', min_length=1, max_length=120)
    participant_id: str | None = Field(default=None, min_length=36, max_length=36)
    expected_amount: Money | None = None

    @field_validator('username', mode='before')
    @classmethod
    def normalize(cls, value):
        return value.strip().removeprefix('@').lower() if isinstance(value, str) else value

    @model_validator(mode='after')
    def one_identity(self):
        if (self.username is None) == (self.phone is None):
            raise ValueError('Supply exactly one username or phone.')
        return self

class DecisionInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    decision: Literal['accept', 'decline']
    version: int | None = Field(default=None, ge=1)

def recipient_filter(db, user):
    phone = db.scalar(select(PhoneIdentity.phone).where(PhoneIdentity.user_id == user.id))
    # A phone is only a fallback for an invite created before account registration.
    return or_(Participant.invited_user_id == user.id,
               and_(Participant.invited_user_id.is_(None), Participant.invited_phone == phone)) if phone else Participant.invited_user_id == user.id

def consume_rate(db, user):
    now = int(time.time())
    row = db.get(InvitationRate, user.id)
    if row is None:
        try:
            db.add(InvitationRate(user_id=user.id, window_start=now, count=1))
            db.commit()
            return
        except IntegrityError:
            db.rollback()
    # Database updates make the limit shared across server workers.
    reset = db.execute(update(InvitationRate).where(InvitationRate.user_id == user.id,
        InvitationRate.window_start <= now - 60).values(window_start=now, count=1))
    if reset.rowcount != 1:
        increment = db.execute(update(InvitationRate).where(InvitationRate.user_id == user.id,
            InvitationRate.count < 20).values(count=InvitationRate.count + 1))
        if increment.rowcount != 1:
            db.rollback()
            raise HTTPException(429, 'Please wait a minute before sending more invitations.')
    db.commit()

class VisibilityInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    enabled: bool


def invitation_view(db, p, c, web_url):
    # Recipient view contains only their own participant row, never the roster.
    info = serialize(db, c, web_url, public=True)
    personal = participant_summary(db, p)
    from app.core.models import Settlement
    earlier = db.scalar(select(Settlement).where(Settlement.collection_id == c.id,
        Settlement.round < c.round).order_by(Settlement.round.desc()).limit(1))
    snap = next((m for m in (earlier.amounts.get('members') or []) if m['participant_id'] == p.id),
                None) if earlier else None
    previous_round = dict(round=earlier.round, state=snap['state'], confirmed=snap['confirmed'],
                          cash=snap['cash'], expected=snap['expected'],
                          delivered=earlier.state == 'DELIVERED') if snap else None
    return dict(previous_round=previous_round,
                contribution_summary=dict(live_available=False, confirmed_amount=None,
                    test_paid_amount=personal['test_paid_amount'],
                    sandbox_paid_amount=personal['sandbox_paid_amount'],
                    sandbox_payment_pending=personal['sandbox_payment_pending'],
                    sandbox_pending_amount=personal['sandbox_pending_amount'],
                    position=personal['position']),
                id=p.id, invitation_version=p.invitation_version, collection_id=c.id, collection=info,
                participant_name=p.name, expected_amount=p.expected_amount,
                invitation_state=participant_state(p), expires_at=p.expires_at,
                share_url=f'{web_url}/c/{c.public_token}' if c.status == 'ACTIVE' else None)

def router(database, actor, web_url):
    routes = APIRouter(prefix='/api/v1')

    @routes.post('/collections/{collection_id}/invitations', status_code=201)
    def invite(collection_id: str, data: InviteInput,
               idempotency_key: str = Header(min_length=8, max_length=120),
               user=Depends(actor), db=Depends(database)):
        if not user.username:
            raise HTTPException(409, 'Complete your profile first.')
        owned = db.scalar(select(Collection).where(Collection.id == collection_id, Collection.organizer_id == user.id))
        if not owned:
            raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        consume_rate(db, user)
        fingerprint = hashlib.sha256(json.dumps({'operation':'invite', 'collection':collection_id,
            'body':data.model_dump()}, sort_keys=True).encode()).hexdigest()
        existing = db.scalar(select(Idempotency).where(Idempotency.actor_id == user.id, Idempotency.key == idempotency_key))
        if existing:
            if existing.fingerprint != fingerprint:
                raise HTTPException(409, 'Something changed while you were paying. Please start again.')
            return existing.response
        record = Idempotency(actor_id=user.id, key=idempotency_key, fingerprint=fingerprint)
        try:
            db.add(record)
            db.flush()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(select(Idempotency).where(Idempotency.actor_id == user.id, Idempotency.key == idempotency_key))
            if existing and existing.fingerprint == fingerprint:
                return existing.response
            raise HTTPException(409, 'Something changed while you were paying. Please start again.')
        # Serializes roster mutation/count checks with other invitation operations.
        c = db.scalar(select(Collection).where(Collection.id == collection_id).with_for_update())
        if c.status != 'ACTIVE':
            raise HTTPException(409, 'Publish this collection before inviting people.')
        if c.mode == 'ANY_AMOUNT' and data.expected_amount is not None:
            raise HTTPException(422, 'In this collection, people give what they choose.')
        target = None
        phone = data.phone
        if data.username:
            target = db.scalar(select(User).where(User.username == data.username))
            if not target:
                raise HTTPException(404, 'Username not found. Check it or invite by phone.')
            phone = db.scalar(select(PhoneIdentity.phone).where(PhoneIdentity.user_id == target.id))
        else:
            identity = db.get(PhoneIdentity, phone)
            if identity:
                target = db.get(User, identity.user_id)
        if target and target.id == user.id:
            raise HTTPException(409, 'You already organize this collection.')
        conditions = []
        if target:
            conditions += [Participant.invited_user_id == target.id, Participant.user_id == target.id]
        if phone:
            conditions.append(Participant.invited_phone == phone)
        duplicate = db.scalar(select(Participant).where(Participant.collection_id == c.id, or_(*conditions)))
        p = db.scalar(select(Participant).where(Participant.id == data.participant_id,
            Participant.collection_id == c.id)) if data.participant_id else None
        if data.participant_id and not p:
            raise HTTPException(404, 'This person isn’t in the collection anymore.')
        if duplicate and p and duplicate.id != p.id:
            raise HTTPException(409, 'This person is already in the collection.')
        p = p or duplicate
        if p and p.invitation_state == 'DECLINED':
            raise HTTPException(409, 'This person said no to the invitation.')
        if p and participant_state(p) in ('PENDING', 'ACCEPTED'):
            # A bound row cannot be silently reassigned to another identity.
            if p != duplicate:
                raise HTTPException(409, 'Cancel the pending invitation before choosing another person.')
            record.response = participant_summary(db, p)
            db.commit()
            return record.response
        if p is None:
            count = db.scalar(select(func.count()).select_from(Participant).where(Participant.collection_id == c.id))
            if count >= 200:
                raise HTTPException(409, 'This collection has reached 200 participants.')
            p = Participant(collection_id=c.id, name=data.name,
                            expected_amount=data.expected_amount or c.expected_amount)
            db.add(p)
        elif data.expected_amount is not None:
            p.expected_amount = data.expected_amount
        p.name = target.display_name if target and target.display_name else p.name
        p.invited_user_id = target.id if target else None
        p.invited_phone = phone
        p.invitation_state = 'PENDING'
        p.invitation_version = (p.invitation_version or 0) + 1
        p.invited_at = int(time.time())
        p.expires_at = p.invited_at + 14 * 86400
        try:
            db.flush()
            emit(db, p.invited_user_id, p, 'INVITED')
            record.response = participant_summary(db, p)
            db.add(Activity(organizer_id=user.id, collection_id=c.id, message='Sent a participant invitation'))
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, 'This person is already in the collection.')
        return record.response

    @routes.get('/me/invitations')
    def inbox(user=Depends(actor), db=Depends(database)):
        rows = db.execute(select(Participant, Collection).join(Collection, Participant.collection_id == Collection.id)
            .where(recipient_filter(db, user), Participant.invitation_state == 'PENDING',
                   Participant.expires_at > int(time.time()), Collection.status == 'ACTIVE')
            .order_by(Participant.invited_at.desc()).limit(200)).all()
        return [invitation_view(db, p, c, web_url) for p, c in rows]

    @routes.post('/me/invitations/{invitation_id}/respond')
    def respond(invitation_id: str, data: DecisionInput, user=Depends(actor), db=Depends(database)):
        if not user.display_name:
            raise HTTPException(409, 'Add your name first.')
        probe = db.scalar(select(Participant).where(Participant.id == invitation_id, recipient_filter(db, user)))
        if not probe:
            raise HTTPException(404, 'This invitation is no longer available.')
        c = db.scalar(select(Collection).where(Collection.id == probe.collection_id).with_for_update())
        p = db.scalar(select(Participant).where(Participant.id == invitation_id,
            recipient_filter(db, user)).execution_options(populate_existing=True).with_for_update())
        if not p:
            raise HTTPException(404, 'This invitation is no longer available.')
        if data.version is not None and p.invitation_version != data.version:
            raise HTTPException(409, 'This invitation has changed. Open the latest link.')
        desired = 'ACCEPTED' if data.decision == 'accept' else 'DECLINED'
        if p.invitation_state == desired:
            return invitation_view(db, p, c, web_url)
        if participant_state(p) != 'PENDING' or c.status != 'ACTIVE':
            raise HTTPException(409, 'This invitation is no longer available.')
        try:
            values = dict(invitation_state=desired, invited_user_id=user.id)
            if desired == 'ACCEPTED':
                values.update(user_id=user.id, name=user.display_name)
            claimed = db.execute(update(Participant).where(Participant.id == p.id,
                Participant.invitation_state == 'PENDING', Participant.expires_at > int(time.time()),
                recipient_filter(db, user)).values(**values))
            if claimed.rowcount != 1:
                db.rollback()
                raise HTTPException(409, 'This invitation has already changed. Refresh your invitations.')
            db.add(Activity(organizer_id=c.organizer_id, collection_id=c.id,
                message=f'{user.display_name[:120]} {"joined the collection" if desired == "ACCEPTED" else "declined an invitation"}'))
            emit(db, c.organizer_id, p, desired)
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, 'You already have a participant entry. Ask the organizer to review it.')
        return invitation_view(db, p, c, web_url)

    @routes.get('/me/joined-collections')
    def joined(user=Depends(actor), db=Depends(database)):
        rows = db.execute(select(Participant, Collection).join(Collection, Participant.collection_id == Collection.id)
            .where(Participant.user_id == user.id, Participant.invitation_state == 'ACCEPTED')
            .order_by(Participant.invited_at.desc()).limit(200)).all()
        return [invitation_view(db, p, c, web_url) for p, c in rows]

    @routes.get('/me/joined-collections/{collection_id}/members')
    def members(collection_id: str, user=Depends(actor), db=Depends(database)):
        """Who has paid, for people in the collection. Names and status only:
        never amounts, phone numbers or people who haven't joined."""
        me = db.scalar(select(Participant).where(Participant.collection_id == collection_id,
            Participant.user_id == user.id, Participant.invitation_state == 'ACCEPTED'))
        c = db.get(Collection, collection_id) if me else None
        if not c:
            raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        if not c.members_see_status:
            raise HTTPException(403, 'The organizer keeps this list private.')
        rows = db.scalars(select(Participant).where(Participant.collection_id == c.id,
            Participant.invitation_state == 'ACCEPTED').order_by(Participant.invited_at)).all()
        out = []
        for p in rows:
            state = member_position(db, p, 'ACCEPTED')['state']
            member = db.get(User, p.user_id) if p.user_id else None
            out.append(dict(
                name=(member.display_name if member else None) or p.name,
                status={'FULFILLED': 'PAID', 'CONTRIBUTED': 'PAID', 'PARTIAL': 'PARTIAL',
                        'CONFIRMING': 'CONFIRMING'}.get(state, 'NOT_YET'),
                you=p.id == me.id))
        return dict(collection=c.name, members=out)

    @routes.post('/collections/{collection_id}/members-see-status')
    def set_members_see_status(collection_id: str, data: VisibilityInput,
                               user=Depends(actor), db=Depends(database)):
        c = db.scalar(select(Collection).where(Collection.id == collection_id,
            Collection.organizer_id == user.id).with_for_update())
        if not c:
            raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        if bool(c.members_see_status) != data.enabled:
            c.members_see_status = data.enabled
            db.add(Activity(organizer_id=user.id, collection_id=c.id,
                message='Members can now see who has paid' if data.enabled
                else 'Who has paid is now visible only to you'))
            db.commit()
        return dict(members_see_status=bool(c.members_see_status))

    @routes.post('/collections/{collection_id}/invitations/{invitation_id}/cancel')
    def cancel(collection_id: str, invitation_id: str, user=Depends(actor), db=Depends(database)):
        c = db.scalar(select(Collection).where(Collection.id == collection_id,
            Collection.organizer_id == user.id).with_for_update())
        if not c:
            raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        p = db.scalar(select(Participant).where(Participant.id == invitation_id,
            Participant.collection_id == c.id).with_for_update())
        if not p:
            raise HTTPException(404, 'This invitation is no longer available.')
        if p.invitation_state == 'CANCELLED':
            return participant_summary(db, p)
        if p.invitation_state != 'PENDING':
            raise HTTPException(409, 'Only pending invitations can be cancelled.')
        changed = db.execute(update(Participant).where(Participant.id == p.id,
            Participant.invitation_state == 'PENDING').values(invitation_state='CANCELLED'))
        if changed.rowcount != 1:
            db.rollback()
            raise HTTPException(409, 'This invitation has already changed. Refresh the collection.')
        db.add(Activity(organizer_id=user.id, collection_id=c.id, message='Cancelled a participant invitation'))
        recipient = p.invited_user_id
        if not recipient and p.invited_phone:
            recipient = db.scalar(select(PhoneIdentity.user_id).where(PhoneIdentity.phone == p.invited_phone))
        emit(db, recipient, p, 'CANCELLED')
        db.commit()
        return participant_summary(db, p)


    @routes.get('/collections/{collection_id}/invitations/{invitation_id}/link')
    def personal_link(collection_id: str, invitation_id: str, user=Depends(actor), db=Depends(database)):
        c = db.scalar(select(Collection).where(Collection.id == collection_id, Collection.organizer_id == user.id))
        p = db.get(Participant, invitation_id)
        if not c or not p or p.collection_id != c.id or participant_state(p) != 'PENDING':
            raise HTTPException(404, 'This invitation is no longer available.')
        return {'url': f'{web_url}/i/{p.id}?v={p.invitation_version}'}

    @routes.get('/me/invitations/{invitation_id}')
    def detail(invitation_id: str, version: int | None = None, user=Depends(actor), db=Depends(database)):
        # Members who joined by link have no invitation addressed to them; they are the member.
        p = db.scalar(select(Participant).where(Participant.id == invitation_id,
            or_(Participant.user_id == user.id, recipient_filter(db, user))))
        if not p or (version is not None and p.invitation_version != version):
            raise HTTPException(404, 'This invitation is no longer available.')
        return invitation_view(db, p, db.get(Collection, p.collection_id), web_url)

    @routes.get('/me/guest-collections/{token}')
    def guest_context(token: str, user=Depends(actor), db=Depends(database)):
        phone = db.scalar(select(PhoneIdentity.phone).where(PhoneIdentity.user_id == user.id))
        if not phone:
            raise HTTPException(403, 'Confirm your number first.')
        c = db.scalar(select(Collection).where(Collection.public_token == token,
            Collection.status.in_(('ACTIVE', 'CLOSED', 'SETTLED'))))
        if not c:
            raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        p = db.scalar(select(Participant).where(Participant.collection_id == c.id,
            or_(Participant.user_id == user.id, recipient_filter(db, user))))
        return dict(name=user.display_name, phone=phone, user_id=user.id,
            participant=invitation_view(db, p, c, web_url) if p else None,
            attribution='self', payments_enabled=False)

    @routes.post('/me/guest-collections/{token}/join')
    def join_link(token: str, user=Depends(actor), db=Depends(database)):
        phone = db.scalar(select(PhoneIdentity.phone).where(PhoneIdentity.user_id == user.id))
        if not phone or not user.display_name:
            raise HTTPException(403, 'Confirm your number and add your name first.')
        c = db.scalar(select(Collection).where(Collection.public_token == token,
            Collection.status == 'ACTIVE').with_for_update())
        if not c:
            raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        if c.organizer_id == user.id:
            raise HTTPException(409, 'You already organize this collection.')
        p = db.scalar(select(Participant).where(Participant.collection_id == c.id,
            or_(Participant.user_id == user.id, recipient_filter(db, user))))
        if p and participant_state(p) == 'ACCEPTED':
            return invitation_view(db, p, c, web_url)
        if p and participant_state(p) != 'PENDING':
            raise HTTPException(409, 'Ask the organizer to review your existing invitation.')
        if not p:
            count = db.scalar(select(func.count()).select_from(Participant).where(Participant.collection_id == c.id))
            if count >= 200:
                raise HTTPException(409, 'This collection has reached 200 participants.')
            p = Participant(collection_id=c.id, name=user.display_name,
                expected_amount=c.expected_amount, invitation_version=1,
                invited_at=int(time.time()))
            db.add(p)
        p.user_id = user.id
        p.invited_user_id = user.id
        p.invited_phone = phone
        p.name = user.display_name
        p.invitation_state = 'ACCEPTED'
        try:
            db.flush()
            emit(db, c.organizer_id, p, 'ACCEPTED')
            db.add(Activity(organizer_id=c.organizer_id, collection_id=c.id,
                message=f'{user.display_name[:120]} joined through the collection link'))
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, 'This was just updated. Refresh and try again.')
        return invitation_view(db, p, c, web_url)

    @routes.post('/collections/{collection_id}/participants/{placeholder_id}/link/{member_id}')
    def link_placeholder(collection_id: str, placeholder_id: str, member_id: str,
                         user=Depends(actor), db=Depends(database)):
        c = db.scalar(select(Collection).where(Collection.id == collection_id,
            Collection.organizer_id == user.id).with_for_update())
        if not c:
            raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        old, member = db.get(Participant, placeholder_id), db.get(Participant, member_id)
        if not old or not member or old.collection_id != c.id or member.collection_id != c.id:
            raise HTTPException(404, 'This person isn’t in the collection anymore.')
        if old.invitation_state != 'UNVERIFIED' or old.user_id or old.invited_user_id or old.invited_phone:
            raise HTTPException(409, 'Only names you typed yourself can be replaced.')
        if member.invitation_state != 'ACCEPTED' or not member.user_id:
            raise HTTPException(409, 'Choose a joined member.')
        # Keep the authenticated membership and its notification history intact.
        member.expected_amount = old.expected_amount
        db.delete(old)
        db.add(Activity(organizer_id=user.id, collection_id=c.id,
            message='Organizer linked a manual participant to a joined profile'))
        db.commit()
        return participant_summary(db, member)

    return routes
