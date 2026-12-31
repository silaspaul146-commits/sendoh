"""Collection payments (MeSomb sandbox or live) shared by Flutter and guest actors.

Persist before dispatch. Dispatch exactly once in this process; after any crash or
uncertain response only GET reconciliation is permitted. No client-set outcome.
"""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import logging
import os
import re
import time
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select, update, func, or_, and_
from sqlalchemy.exc import IntegrityError

from app.core.models import (User, Collection, Participant, PhoneIdentity, Activity,
                     ProviderPayment as Payment, ProviderPaymentEvent, MeSombWebhook)
from app.payments import pricing
from app.payments.mode import LIVE, SANDBOX, active
from app.payments.gateway import ReconciliationRequired, as_gateway, local_phone
from app.payments.providers.mesomb import Credentials

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PaymentConfig:
    credentials: Credentials = field(repr=False)
    webhook_secret: str = field(repr=False)
    test_phones: frozenset[str]
    application_hash: str
    mode: str = SANDBOX
    provider: str = 'MESOMB'

    def allows(self, phone) -> bool:
        """Live: any Cameroon Mobile Money number. Sandbox: only the provider's test numbers."""
        return self.mode == LIVE or phone in self.test_phones


def configuration(settings):
    """The payment setup from the server's settings, or None when payments are off.

    sandbox: test money, never in production, test numbers only.
    live: real money. Needs SENDOH_LIVE_PAYMENTS_CONFIRMED=1, and runs only in
    production, or on staging with SENDOH_ALLOW_LIVE_ON_STAGING=1 for a small
    real-money test. Anything else stops the server from starting.
    """
    mode = os.getenv('SENDOH_MESOMB_MODE', 'disabled').strip().lower()
    if mode == 'disabled':
        return None
    from app.payments.gateway import GATEWAYS
    provider = os.getenv('SENDOH_PAYMENTS_PROVIDER', 'mesomb').strip().upper()
    if provider not in GATEWAYS:
        raise RuntimeError(f'SENDOH_PAYMENTS_PROVIDER must be one of: {", ".join(sorted(GATEWAYS)).lower()}.')
    if mode not in ('sandbox', 'live'):
        raise RuntimeError('SENDOH_MESOMB_MODE must be disabled, sandbox or live.')
    names = ('MESOMB_APPLICATION_KEY', 'MESOMB_ACCESS_KEY', 'MESOMB_SECRET_KEY', 'MESOMB_WEBHOOK_SECRET')
    if any(not os.getenv(n) for n in names):
        raise RuntimeError(f'Missing MeSomb {mode} credentials or webhook secret.')
    creds = Credentials(*(os.environ[n] for n in names[:3]))
    app_hash = hashlib.sha256(creds.application_key.encode()).hexdigest()
    if mode == 'live':
        if os.getenv('SENDOH_LIVE_PAYMENTS_CONFIRMED') != '1':
            raise RuntimeError('Set SENDOH_LIVE_PAYMENTS_CONFIRMED=1 to confirm these are live MeSomb '
                               'credentials and that real money will move.')
        if settings.environment == 'staging' and os.getenv('SENDOH_ALLOW_LIVE_ON_STAGING') != '1':
            raise RuntimeError('Live payments on staging need SENDOH_ALLOW_LIVE_ON_STAGING=1.')
        if settings.environment not in ('production', 'staging'):
            raise RuntimeError('Live payments run only on production or staging.')
        # Real money needs real sign-in. With codes logged, pushed or shown on screen,
        # anyone could sign in as an organizer, add their own payout number (its code
        # is shown too) and take the group's money.
        if settings.otp_provider not in ('camoo', 'infobip'):
            raise RuntimeError('Live payments need sign-in codes sent by SMS: OTP_PROVIDER=camoo or infobip.')
        if os.getenv('SENDOH_SHOW_TEST_CODES') == '1' or os.getenv('SENDOH_STAGING_PUSH_OTP') == '1':
            raise RuntimeError('Live payments never run with test codes: remove SENDOH_SHOW_TEST_CODES '
                               'and SENDOH_STAGING_PUSH_OTP.')
        return PaymentConfig(creds, os.environ[names[3]], frozenset(), app_hash, mode=LIVE, provider=provider)
    if settings.environment == 'production':
        raise RuntimeError('Production never runs on the MeSomb sandbox.')
    if os.getenv('MESOMB_SANDBOX_CONFIRMED') != '1':
        raise RuntimeError('Confirm that these credentials belong to an authorized MeSomb test application.')
    phones = frozenset(local_phone(p.strip()) for p in os.getenv('MESOMB_TEST_PHONES', '').split(',') if p.strip())
    if not phones:
        raise RuntimeError('MESOMB_TEST_PHONES must contain documented MeSomb sandbox numbers.')
    return PaymentConfig(creds, os.environ[names[3]], phones, app_hash, mode=SANDBOX, provider=provider)


def check_share(db, c, member, amount):
    """A set share is paid once. In a collection where each person owes a set amount,
    nobody can pay again after their share is covered, or pay more than what's left."""
    if c.mode != 'EXPECTED_TOTAL' or member is None or not member.expected_amount:
        return
    from app.collections.contribution_state import member_position
    left = member_position(db, member, 'ACCEPTED')['remaining_amount']
    if left == 0:
        raise HTTPException(409, 'You’ve already paid your share. There’s nothing more to pay.')
    if amount > left:
        raise HTTPException(422, 'That’s more than what’s left of your share.')


class Intent(BaseModel):
    model_config = ConfigDict(extra='forbid', str_strip_whitespace=True)
    collection_id: str | None = Field(default=None, min_length=36, max_length=36)
    collection_token: str | None = Field(default=None, min_length=1, max_length=80)
    amount: int = Field(strict=True, gt=0, le=1_000_000_000)
    method: str = Field(pattern='^(MTN|ORANGE)$')
    payer_phone: str

    @model_validator(mode='after')
    def target(self):
        if (self.collection_id is None) == (self.collection_token is None):
            raise ValueError('Supply exactly one collection identifier.')
        self.payer_phone = local_phone(self.payer_phone)
        return self


# Shown when someone tries to pay with their own number while payments are in the sandbox.
SANDBOX_PAYER = 'Use the MeSomb sandbox number 600000001 (MTN MoMo) to pay, not your own number.'
APPROVAL_WINDOW = 120
# A payment MeSomb has never acknowledged, still unknown to its lookup a day later
# after repeated checks, never reached the provider: no money was taken. It is
# closed as FAILED so it stops holding the group's totals, settlement and the
# payer's next attempt. It is still rechecked daily: if MeSomb ever reports it,
# the FAILED -> SUCCEEDED conflict is flagged for review, never silently credited.
NO_RECORD_AFTER = 24 * 3600
NO_RECORD_MIN_CHECKS = 6


def phase(p, now=None):
    """What the payer should be told. Only SUCCEEDED is 'CONFIRMED'.

    AWAITING_APPROVAL: just submitted; the payer may still need to approve the
    Mobile Money prompt. CONFIRMING: approval window passed or the provider has
    been asked; the outcome is unknown and must not be treated as failure.
    """
    if p.status == 'SUCCEEDED':
        return 'CONFIRMED'
    if p.status in ('FAILED', 'REFUNDED'):
        return p.status
    now = now or int(time.time())
    if p.provider_status is None and p.attempts == 0 and now - p.created_at < APPROVAL_WINDOW:
        return 'AWAITING_APPROVAL'
    return 'CONFIRMING'


def charged(p):
    """What MeSomb debits for this payment: share + fees, or the amount for older payments."""
    return p.charged_amount if p.charged_amount is not None else p.amount


def charge_for(c, amount):
    """Priced collections: the payer's share + fees. None for collections from before pricing."""
    if c.pricing is None:
        return None
    try:
        return pricing.contribution(amount, pricing.for_collection(c.pricing))
    except ValueError:
        raise HTTPException(422, 'This is above the Mobile Money limit. Try a smaller amount.')


def masked_phone(phone):
    return phone[0] + '•••••' + phone[-3:] if phone and len(phone) >= 4 else None


def view(p):
    return dict(id=p.id, reference=p.id, mode=p.mode, provider=p.provider or 'MESOMB', phase=phase(p),
                payer_masked=masked_phone(p.payer_phone),
                purpose='COLLECTION_CONTRIBUTION', collection_id=p.collection_id, round=p.round,
                participant_id=p.participant_id, payer_id=p.payer_id,
                beneficiary_id=p.beneficiary_id, amount=p.amount, currency='XAF',
                charged_amount=charged(p),
                fees=None if p.charged_amount is None else dict(
                    mobile_money=p.collection_fee, sendoh=p.sendoh_fee,
                    total=p.charged_amount - p.amount),
                method=p.method, status=p.status, provider_status=p.provider_status,
                reconciliation_required=p.status == 'PENDING' or p.review_reason not in (None, 'PROVIDER_NO_RECORD'),
                review_reason=p.review_reason, created_at=p.created_at, updated_at=p.updated_at,
                receipt_available=p.status == 'SUCCEEDED',
                accounting=dict(verified=p.accounting_verified_at is not None,
                    gross=str(p.confirmed_gross) if p.confirmed_gross is not None else None,
                    provider_fee=str(p.confirmed_provider_fee) if p.confirmed_provider_fee is not None else None,
                    net=str(p.confirmed_net) if p.confirmed_net is not None else None,
                    currency='XAF', verified_at=p.accounting_verified_at,
                    recipient_delivery_confirmed=False),
                notice=('MeSomb sandbox transaction. No real money moved. Not proof of live payment.'
                        if p.mode == SANDBOX else None))


def sandbox_total(db, collection_id, participant_id=None):
    from app.collections.contribution_state import current_round
    q = select(func.coalesce(func.sum(Payment.amount), 0)).where(
        Payment.collection_id == collection_id, Payment.status == 'SUCCEEDED', Payment.mode == active(),
        current_round(Payment))
    if participant_id:
        q = q.where(Payment.participant_id == participant_id)
    return int(db.scalar(q))


def announce(db, p, outcome):
    """Activity and notifications for a provider-verified outcome, in its transaction."""
    from app.collections.contribution_state import money
    from app.notifications.inbox import emit
    payer = db.get(User, p.payer_id).display_name
    collection = db.get(Collection, p.collection_id)
    amount, name = money(p.amount), collection.name
    message = {'SUCCEEDED': f'{payer} contributed {amount} to {name}',
               'FAILED': f"{payer}'s {amount} payment to {name} was unsuccessful",
               'REFUNDED': f"{payer}'s {amount} contribution to {name} was refunded"}[outcome]
    db.add(Activity(organizer_id=p.beneficiary_id, collection_id=p.collection_id,
                    message=(message + ' · Sandbox')[:200]))
    if outcome != 'SUCCEEDED':
        return
    # "Contributed" is only said once MeSomb confirms. Event keys deduplicate retries.
    participant = db.get(Participant, p.participant_id)
    if p.beneficiary_id != p.payer_id:
        emit(db, p.beneficiary_id, participant, 'CONTRIBUTION_CONFIRMED', event_id=p.id, payment_id=p.id)
    emit(db, p.payer_id, participant, 'CONTRIBUTION_RECEIPT', event_id=p.id, payment_id=p.id)


# The provider reversed a contribution after the round's money was sent: Sendoh
# paid out more than it holds for that round. A person must look.
REVERSED_AFTER_PAYOUT = 'REVERSED_AFTER_PAYOUT'


def paid_out(db, p) -> bool:
    from app.core.models import Settlement
    return db.scalar(select(Settlement.id).where(Settlement.collection_id == p.collection_id,
        Settlement.round == p.round).limit(1)) is not None


def unverified_reason(check: str) -> str:
    """Allowlisted, secret-free category for a failed provider check.

    A refusal (e.g. HTTP 403) says nothing about whether money moved, so the
    payment stays PENDING; the category only tells support which check failed.
    """
    if check.startswith('HTTP_STATUS:') and check[12:].isdigit() and len(check) == 15:
        return 'PROVIDER_LOOKUP_HTTP_' + check[12:]
    if check == 'TRANSPORT_OR_JSON_ERROR':
        return 'PROVIDER_UNREACHABLE'
    if check == 'LOOKUP_SHAPE_INVALID':
        return 'PROVIDER_RESPONSE_INVALID'
    return 'PROVIDER_UNVERIFIED'


def reconcile(sessions, config, api, payment_id):
    """Lease work across processes, query outside a transaction, apply atomically."""
    now = int(time.time())
    owner = str(uuid.uuid4())
    with sessions() as db:
        claim = db.execute(update(Payment).where(Payment.id == payment_id,
            Payment.application_hash == config.application_hash, Payment.lease_until <= now,
            Payment.next_check_at <= now).values(lease_owner=owner, lease_until=now + 90))
        db.commit()
        if claim.rowcount != 1:
            return
        p = db.get(Payment, payment_id)
        expected = dict(amount=charged(p), service=p.method, payer=p.payer_phone, provider_id=p.provider_id)
    transaction = None
    reason = None
    desired = None
    amounts = None
    gateway = as_gateway(api)
    try:
        rows = gateway.lookup(payment_id)
        if len(rows) != 1:
            reason = 'NO_MATCH_YET' if not rows else 'MULTIPLE_PROVIDER_MATCHES'
        else:
            transaction = rows[0]
            desired = gateway.verify_collection(transaction, **expected)
            if desired == 'SUCCEEDED':
                amounts = gateway.collection_amounts(transaction, amount=expected['amount'])
    except ReconciliationRequired as exc:
        reason = unverified_reason(str(exc))
        logger.warning('PROVIDER_DIAGNOSTIC provider=%s attempt=%s check=%s amounts=%s',
                       gateway.name, payment_id, str(exc), gateway.evidence(transaction))
    except Exception:
        # Unexpected SDK/transport behaviour must not result in a new debit.
        reason = 'RECONCILIATION_ERROR'
        logger.warning('MeSomb reconciliation failed for attempt %s', payment_id)
    with sessions() as db:
        p = db.scalar(select(Payment).where(Payment.id == payment_id,
            Payment.lease_owner == owner).with_for_update())
        if p is None:
            return
        p.attempts += 1
        p.updated_at = int(time.time())
        # A reversal after payout stays flagged until a person resolves it
        # (python -m app.payments.review); everything else is re-judged each check.
        if p.review_reason != REVERSED_AFTER_PAYOUT:
            p.review_reason = reason
        if amounts is not None and p.accounting_verified_at is not None:
            saved = (p.confirmed_gross, p.confirmed_provider_fee, p.confirmed_net)
            if saved != amounts:
                reason = 'CONFLICTING_PROVIDER_ACCOUNTING'
                p.review_reason = reason
        if desired is not None and reason is None:
            from app.payments.provider_claims import claim
            if not claim(db, config.application_hash, gateway.reference(transaction), p.id):
                reason = 'DUPLICATE_PROVIDER_TRANSACTION'
                p.review_reason = reason
        if desired is not None and reason is None:
            transitions = {'PENDING': {'PENDING','SUCCEEDED','FAILED','REFUNDED'},
                           'SUCCEEDED': {'SUCCEEDED','REFUNDED'}, 'FAILED': {'FAILED'},
                           'REFUNDED': {'REFUNDED'}}
            if desired not in transitions[p.status]:
                p.review_reason = 'CONFLICTING_PROVIDER_OUTCOME'
            else:
                if desired == 'SUCCEEDED' and amounts is not None and p.accounting_verified_at is None:
                    p.confirmed_gross, p.confirmed_provider_fee, p.confirmed_net = amounts
                    p.accounting_verified_at = p.updated_at
                p.provider_id = gateway.reference(transaction)
                p.provider_status = gateway.status(transaction)
                if desired == 'REFUNDED' and p.status == 'SUCCEEDED' and paid_out(db, p):
                    p.review_reason = REVERSED_AFTER_PAYOUT
                if desired != p.status:
                    p.status = desired
                    db.add(ProviderPaymentEvent(payment_id=p.id, status=desired, created_at=p.updated_at))
                    announce(db, p, desired)
        if reason == 'NO_MATCH_YET' and p.provider_id is None and p.provider_status is None:
            if (p.status == 'PENDING' and p.attempts >= NO_RECORD_MIN_CHECKS
                    and p.updated_at - p.created_at >= NO_RECORD_AFTER):
                p.status = 'FAILED'
                db.add(ProviderPaymentEvent(payment_id=p.id, status='FAILED', created_at=p.updated_at))
                announce(db, p, 'FAILED')
            if p.status == 'FAILED':
                p.review_reason = 'PROVIDER_NO_RECORD'
        delay =min(3600, 15 * 2 ** min(p.attempts, 8)) if p.status == 'PENDING' else 86400
        p.next_check_at = p.updated_at + delay
        p.lease_until = 0
        p.lease_owner = None
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            # A provider ID already belonging to another payment cannot be credited.
            db.execute(update(Payment).where(Payment.id == payment_id, Payment.lease_owner == owner)
                .values(review_reason='DUPLICATE_PROVIDER_TRANSACTION', lease_until=0,
                        lease_owner=None, next_check_at=int(time.time()) + 3600))
            db.commit()


def run_due(sessions, config, api):
    with sessions() as db:
        ids = list(db.scalars(select(Payment.id).where(Payment.application_hash == config.application_hash,
            Payment.next_check_at <= int(time.time()), Payment.lease_until <= int(time.time()))
            .order_by(Payment.next_check_at).limit(20)))
    for payment_id in ids:
        reconcile(sessions, config, api, payment_id)
    from app.payments.person_execution import run_due as run_person_due
    run_person_due(sessions, config, api)
    from app.collections.settlement import run_due as run_settlement_due
    run_settlement_due(sessions, config, api)


def lifespan_with_payments(base_lifespan, sessions, config):
    @asynccontextmanager
    async def lifespan(app):
        async with base_lifespan(app):
            stop = asyncio.Event()
            async def worker():
                while not stop.is_set():
                    try:
                        await asyncio.to_thread(run_due, sessions, config, app.state.mesomb_client)
                    except Exception:
                        logger.warning('MeSomb reconciliation sweep failed; retrying on next sweep.')
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=15)
                    except asyncio.TimeoutError:
                        pass
            task = asyncio.create_task(worker()) if config else None
            try:
                yield
            finally:
                stop.set()
                if task:
                    await task
    return lifespan


def verify_webhook(raw, headers, secret):
    try:
        parts = dict(item.strip().split('=', 1) for item in headers.get('x-mesomb-webhook-signature', '').split(','))
        stamp = parts['t']
        if not re.fullmatch(r'[0-9]{10}', stamp) or abs(int(time.time()) - int(stamp)) > 300:
            raise ValueError()
        if headers.get('x-mesomb-webhook-request-timestamp') != stamp:
            raise ValueError()
        expected = hmac.new(secret.encode(), stamp.encode() + b'.' + raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, parts['v1']):
            raise ValueError()
        payload = json.loads(raw)
        event_id = payload['id']
        if not isinstance(event_id, str) or not 1 <= len(event_id) <= 160:
            raise ValueError()
        if headers.get('x-mesomb-webhook-event-id') != event_id:
            raise ValueError()
        if not isinstance(payload.get('type'), str) or len(payload['type']) > 120:
            raise ValueError()
        return payload
    except (ValueError, KeyError, TypeError):
        raise HTTPException(400, 'Invalid webhook signature or envelope.')


def router(database, actor, sessions, config):
    routes = APIRouter(prefix='/api/v1')

    def require_enabled():
        if config is None:
            raise HTTPException(403, 'Test payments are turned off right now.')

    def owned(db, payment_id, user):
        p = db.get(Payment, payment_id)
        if p is None or user.id not in (p.payer_id, p.beneficiary_id):
            raise HTTPException(404, 'We couldn’t find this payment. Check Activity.')
        return p

    @routes.post('/provider-payments/quote')
    def quote(data: Intent, user=Depends(actor), db=Depends(database)):
        """The review before approval: who is credited, method, masked number,
        contribution, payer fees and total. Creates nothing and charges nothing."""
        require_enabled()
        if not config.allows(data.payer_phone):
            raise HTTPException(422, SANDBOX_PAYER)
        target = Collection.id == data.collection_id if data.collection_id else Collection.public_token == data.collection_token
        c = db.scalar(select(Collection).where(target))
        if c is None or c.status != 'ACTIVE':
            raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        member = db.scalar(select(Participant).where(Participant.collection_id == c.id,
                                                     Participant.user_id == user.id))
        if c.organizer_id != user.id and (member is None or member.invitation_state != 'ACCEPTED'):
            raise HTTPException(403, 'Join this collection first, then you can pay.')
        check_share(db, c, member, data.amount)
        organizer = db.get(User, c.organizer_id).display_name
        base = dict(credited_to=dict(name=user.display_name, collection=c.name, organizer=organizer),
                    method=data.method, payer_masked=masked_phone(data.payer_phone),
                    contribution=data.amount, currency='XAF', environment=config.mode)
        charge = charge_for(c, data.amount)
        if charge is None:
            # Collections from before pricing: the payer approves exactly the
            # contribution; MeSomb's fee is deducted from the collection's proceeds.
            return dict(base, payer_fees=0, total=data.amount, fees_from='COLLECTION_PROCEEDS')
        return dict(base, payer_fees=charge['fees'], total=charge['total'], fees_from='PAYER',
                    fees=dict(mobile_money=charge['collection_fee'], sendoh=charge['sendoh_fee']),
                    pricing_version=charge['pricing_version'])

    @routes.post('/provider-payments', status_code=201)
    def create(data: Intent, request: Request,
               idempotency_key: str = Header(min_length=8, max_length=120),
               user=Depends(actor), db=Depends(database)):
        require_enabled()
        if not config.allows(data.payer_phone):
            raise HTTPException(422, SANDBOX_PAYER)
        db.scalar(select(User).where(User.id == user.id).with_for_update())
        digest = hashlib.sha256(json.dumps(data.model_dump(), sort_keys=True).encode()).hexdigest()
        existing = db.scalar(select(Payment).where(Payment.payer_id == user.id, Payment.request_key == idempotency_key))
        if existing:
            if existing.fingerprint != digest:
                raise HTTPException(409, 'Something changed while you were paying. Please start again.')
            return view(existing)
        if not user.display_name or not db.scalar(select(PhoneIdentity.phone).where(PhoneIdentity.user_id == user.id)):
            raise HTTPException(403, 'Confirm your number and add your name first.')
        recent = db.scalar(select(func.count()).select_from(Payment).where(Payment.payer_id == user.id,
            Payment.created_at > int(time.time()) - 3600))
        if recent >= 20:
            raise HTTPException(429, 'You’ve tried a few times. Wait a few minutes, then try again.')
        target = Collection.id == data.collection_id if data.collection_id else Collection.public_token == data.collection_token
        c = db.scalar(select(Collection).where(target).with_for_update())
        if c is None or c.status != 'ACTIVE':
            raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        member = db.scalar(select(Participant).where(Participant.collection_id == c.id, Participant.user_id == user.id))
        if member is None and c.organizer_id == user.id:
            member = Participant(collection_id=c.id, user_id=user.id, name=user.display_name,
                                 expected_amount=c.expected_amount, invitation_state='ACCEPTED')
            db.add(member)
            db.flush()
        if member is None or member.invitation_state != 'ACCEPTED':
            raise HTTPException(403, 'Join this collection first, then you can pay.')
        pending = db.scalar(select(Payment.id).where(Payment.payer_id == user.id,
            Payment.collection_id == c.id, Payment.status == 'PENDING'))
        if pending:
            raise HTTPException(409, 'An earlier payment is unresolved. Check its status before starting another.')
        check_share(db, c, member, data.amount)
        if c.mode == 'MINIMUM_TOTAL' and sandbox_total(db, c.id, member.id) + data.amount < (member.expected_amount or c.expected_amount or 0):
            raise HTTPException(422, 'This is below the minimum for this collection.')
        now = int(time.time())
        charge = charge_for(c, data.amount)
        from app.payments.risk import check_outgoing
        check_outgoing(db, user, charge['total'] if charge else data.amount, 'CONTRIBUTION')
        p = Payment(collection_id=c.id, round=c.round, participant_id=member.id, payer_id=user.id,
                    beneficiary_id=c.organizer_id, request_key=idempotency_key, fingerprint=digest,
                    application_hash=config.application_hash, mode=config.mode, provider=config.provider,
                    amount=data.amount, method=data.method,
                    payer_phone=data.payer_phone, created_at=now, updated_at=now, next_check_at=now+30,
                    **({} if charge is None else dict(charged_amount=charge['total'],
                        collection_fee=charge['collection_fee'], sendoh_fee=charge['sendoh_fee'],
                        pricing_version=charge['pricing_version'])))
        db.add(p)
        db.flush()
        from app.core.audit import audit
        audit(db, user.id, 'CONTRIBUTION_STARTED', p.id, charged(p), collection=c.id, method=p.method)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.scalar(select(Payment).where(Payment.payer_id == user.id, Payment.request_key == idempotency_key))
            if existing and existing.fingerprint == digest:
                return view(existing)
            raise HTTPException(409, 'This was just updated. Refresh and try again.')
        # The record is durable before dispatch. Even a process crash now does not
        # permit a retrying request to issue a second provider call.
        try:
            as_gateway(request.app.state.mesomb_client).collect(external_id=p.id, amount=charged(p),
                payer=p.payer_phone, service=p.method, fees_included=True)
        except Exception:
            p.review_reason = 'INITIATION_UNCERTAIN'
            db.commit()
        # Initiation alone cannot credit an obligation, even if it says SUCCESS.
        return view(p)

    @routes.get('/provider-payments/{payment_id}')
    def detail(payment_id: str, user=Depends(actor), db=Depends(database)):
        return view(owned(db, payment_id, user))

    @routes.get('/me/provider-payments')
    def history(collection_token: str | None = None, collection_id: str | None = None,
                before: str | None = None, payer_only: bool = False,
                user=Depends(actor), db=Depends(database)):
        access = (Payment.payer_id == user.id if payer_only else
                  or_(Payment.payer_id == user.id, Payment.beneficiary_id == user.id))
        query = select(Payment).where(access)
        if collection_token is not None:
            collection_id = db.scalar(select(Collection.id).where(
                Collection.public_token == collection_token))
            if collection_id is None:
                raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
            query = query.where(Payment.collection_id == collection_id)
        elif collection_id is not None:
            # Access is already limited to payer or beneficiary (the organizer).
            query = query.where(Payment.collection_id == collection_id)
        if before is not None:
            cursor = db.scalar(query.where(Payment.id == before))
            if cursor is None:
                raise HTTPException(404, 'We couldn’t find this payment. Check Activity.')
            query = query.where(or_(Payment.created_at < cursor.created_at,
                and_(Payment.created_at == cursor.created_at, Payment.id < cursor.id)))
        rows = list(db.scalars(query.order_by(
            Payment.created_at.desc(), Payment.id.desc()).limit(101)))
        page = rows[:100]
        names = dict(db.execute(select(User.id, User.display_name).where(
            User.id.in_({p.payer_id for p in page}))).all()) if page else {}
        return dict(items=[{**view(p), 'payer_name': names.get(p.payer_id)} for p in page], limit=100,
                    next_cursor=page[-1].id if len(rows) > 100 else None)

    @routes.post('/provider-payments/{payment_id}/refresh')
    def refresh(payment_id: str, request: Request, user=Depends(actor), db=Depends(database)):
        require_enabled()
        p = owned(db, payment_id, user)
        db.commit()
        reconcile(sessions, config, request.app.state.mesomb_client, p.id)
        db.expire_all()
        return view(owned(db, payment_id, user))

    @routes.post('/webhooks/mesomb')
    async def webhook(request: Request, db=Depends(database)):
        require_enabled()
        raw = await request.body()
        if len(raw) > 65536:
            raise HTTPException(413, 'Webhook too large.')
        payload = verify_webhook(raw, request.headers, config.webhook_secret)
        digest = hashlib.sha256(raw).hexdigest()
        existing = db.get(MeSombWebhook, payload['id'])
        if existing:
            if existing.body_hash != digest:
                raise HTTPException(409, 'Webhook ID reused with a different payload.')
            return {'received': True}
        db.add(MeSombWebhook(event_id=payload['id'], body_hash=digest,
                             event_type=payload['type'], received_at=int(time.time())))
        # Callback is a wake-up signal, not an accounting authority. Re-read from
        # the configured application by each persisted external reference.
        data = payload.get('data')
        obj = data.get('object') if isinstance(data, dict) else None
        provider_id = obj.get('pk') if isinstance(obj, dict) else None
        condition = Payment.status == 'PENDING'
        if isinstance(provider_id, str):
            condition = or_(condition, Payment.provider_id == provider_id)
        try:
            db.execute(update(Payment).where(Payment.application_hash == config.application_hash,
                condition).values(next_check_at=int(time.time())))
            db.commit()
        except IntegrityError:
            db.rollback()
            existing = db.get(MeSombWebhook, payload['id'])
            if not existing or existing.body_hash != digest:
                raise HTTPException(409, 'Conflicting webhook event.')
        return {'received': True}
    return routes
