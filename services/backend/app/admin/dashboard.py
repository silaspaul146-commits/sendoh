"""The operator dashboard: money through Sendoh, and what Sendoh earns.

Two ways in; everyone else gets 404, as if it did not exist:
- the private admin key (SENDOH_ADMIN_KEY, at least 32 characters) in the
  X-Sendoh-Admin-Key header. The website keeps it in an http-only cookie.
  After 10 wrong keys in an hour, every key is refused until the hour ends.
- a signed-in account named in SENDOH_ADMIN_USERNAMES (comma-separated). Every view is written
to the audit log. The numbers carry no phone numbers or names: amounts, counts,
states, short references.

What counts:
- Collections: provider payments that SUCCEEDED. `amount` is the share that
  reaches the pot; Sendoh's fee and the Mobile Money fee were charged on top.
  Where MeSomb confirmed what it kept (`confirmed_provider_fee`), that is shown
  next to what was charged, so the real collection rate can be checked.
- Person payments: executions that SUCCEEDED, with the quote's amounts.
- Payouts: settlements DELIVERED. Older collections paid a payout fee there,
  and the first pricing took Sendoh's settlement fee there.
- Refunded payments count as neither volume nor revenue.
- Every period is compared with the one just before it, of the same length.

`mode` says which money: SANDBOX (test) or LIVE (real).
"""
import hmac
import os
import time
from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select

from app.core.audit import audit
from app.core.models import RateCounter
from app.core.rate import consume
from app.payments.mode import active
from app.core.models import (AuditEvent, Collection, PersonExecution, PersonOrder, PersonQuote,
                             ProviderPayment, Settlement, User)

DAY = 86_400
STUCK_AFTER = 3_600  # a payment still pending after an hour needs a look


def admin_usernames() -> set[str]:
    raw = os.getenv('SENDOH_ADMIN_USERNAMES', '')
    return {name.strip().lower().lstrip('@') for name in raw.split(',') if name.strip()}


KEY_FAILURES, KEY_WINDOW = 10, 3_600


def admin_key() -> str | None:
    key = os.getenv('SENDOH_ADMIN_KEY', '').strip()
    return key if len(key) >= 32 else None


def _key_locked(db, now) -> bool:
    row = db.get(RateCounter, 'admin-key-failures')
    return bool(row and row.window_start > now - KEY_WINDOW and row.count >= KEY_FAILURES)


def check_key(db, given: str) -> bool:
    """True for the right key. Wrong keys are counted; too many lock all keys for the hour."""
    now = int(time.time())
    if _key_locked(db, now):
        raise HTTPException(429, 'Too many attempts. Try again in an hour.')
    expected = admin_key()
    if expected and hmac.compare_digest(given.encode(), expected.encode()):
        return True
    consume(db, 'admin-key-failures', KEY_FAILURES, KEY_WINDOW)
    db.commit()
    return False


def is_admin(user) -> bool:
    return bool(user.username) and user.username.lower() in admin_usernames()


def _day(ts: int) -> str:
    return time.strftime('%Y-%m-%d', time.gmtime(ts))


def _ref(value: str) -> str:
    return value.replace('-', '')[:8].upper()


def _count(db, model, *where):
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


def _window(db, start: int, end: int, series: dict | None = None, recent: list | None = None) -> dict:
    """Everything that happened in [start, end)."""
    col = dict(count=0, shares=0, charged=0, mobile_money_charged=0, sendoh=0,
               confirmed_count=0, confirmed_charged=0, confirmed_kept=Decimal(0))
    per = dict(count=0, sent=0, charged=0, mobile_money=0, sendoh=0)
    out = dict(count=0, sent=0, fees=0, sendoh=0)
    networks = {'MTN': 0, 'ORANGE': 0}
    payers = set()

    def mark(ts, volume, revenue, count):
        bucket = series.get(_day(ts)) if series is not None else None
        if bucket:
            bucket['volume'] += volume
            bucket['revenue'] += revenue
            bucket['count'] += count

    for p in db.scalars(select(ProviderPayment).where(
            ProviderPayment.status == 'SUCCEEDED', ProviderPayment.updated_at >= start,
            ProviderPayment.updated_at < end)):
        charged, sendoh, mm = p.charged_amount or p.amount, p.sendoh_fee or 0, p.collection_fee or 0
        col['count'] += 1
        col['shares'] += p.amount
        col['charged'] += charged
        col['mobile_money_charged'] += mm
        col['sendoh'] += sendoh
        if p.confirmed_provider_fee is not None:
            col['confirmed_count'] += 1
            col['confirmed_charged'] += charged
            col['confirmed_kept'] += p.confirmed_provider_fee
        networks[p.method] = networks.get(p.method, 0) + p.amount
        payers.add(p.payer_id)
        mark(p.updated_at, p.amount, sendoh, 1)
        if recent is not None:
            recent.append(dict(at=p.updated_at, kind='CONTRIBUTION', ref=_ref(p.id), amount=p.amount,
                               paid=charged, mobile_money=charged - p.amount - sendoh,
                               fees=charged - p.amount, sendoh=sendoh, method=p.method))

    rows = db.execute(select(PersonExecution, PersonQuote, PersonOrder)
                      .join(PersonOrder, PersonOrder.id == PersonExecution.order_id)
                      .join(PersonQuote, PersonQuote.id == PersonOrder.quote_id)
                      .where(PersonExecution.state == 'SUCCEEDED',
                             PersonExecution.updated_at >= start,
                             PersonExecution.updated_at < end)).all()
    for ex, q, order in rows:
        a = q.amounts or {}
        sent, sendoh = int(a.get('recipient_amount', 0)), int(a.get('sendoh_fee', 0))
        charged = int(a.get('total_debit', sent))
        per['count'] += 1
        per['sent'] += sent
        per['charged'] += charged
        per['mobile_money'] += int(a.get('collection_fee', 0)) + int(a.get('delivery_fee', 0))
        per['sendoh'] += sendoh
        networks[q.payer_method] = networks.get(q.payer_method, 0) + sent
        payers.add(order.payer_id)
        mark(ex.updated_at, sent, sendoh, 1)
        if recent is not None:
            recent.append(dict(at=ex.updated_at, kind='PERSON_PAYMENT', ref=_ref(order.id), amount=sent,
                               paid=charged, mobile_money=charged - sent - sendoh,
                               fees=charged - sent, sendoh=sendoh, method=q.payer_method))

    for s in db.scalars(select(Settlement).where(Settlement.state == 'DELIVERED',
                                                 Settlement.updated_at >= start,
                                                 Settlement.updated_at < end)):
        a = s.amounts or {}
        sendoh, fees = int(a.get('sendoh_fee') or a.get('payout_sendoh_fee') or 0), int(a.get('fees_total') or 0)
        out['count'] += 1
        out['sent'] += s.payout_amount
        out['fees'] += fees
        out['sendoh'] += sendoh
        mark(s.updated_at, 0, sendoh, 0)
        if recent is not None:
            recent.append(dict(at=s.updated_at, kind='PAYOUT', ref=_ref(s.id), amount=s.payout_amount,
                               paid=0, mobile_money=fees - sendoh,
                               fees=fees, sendoh=sendoh, method=s.method))

    failed = (_count(db, ProviderPayment, ProviderPayment.status == 'FAILED',
                     ProviderPayment.updated_at >= start, ProviderPayment.updated_at < end)
              + _count(db, PersonExecution, PersonExecution.state == 'FAILED',
                       PersonExecution.updated_at >= start, PersonExecution.updated_at < end))
    succeeded = col['count'] + per['count']
    revenue = col['sendoh'] + per['sendoh'] + out['sendoh']
    volume = col['shares'] + per['sent']
    as_dt = lambda ts: datetime.fromtimestamp(ts, timezone.utc)  # noqa: E731
    return dict(
        col=col, per=per, out=out, networks=networks,
        totals=dict(
            volume=volume, revenue=revenue, transactions=succeeded, paying=len(payers),
            new_users=_count(db, User, User.created_at >= start, User.created_at < end),
            collections_created=_count(db, Collection, Collection.created_at >= as_dt(start),
                                       Collection.created_at < as_dt(end)),
            success_rate=round(succeeded / (succeeded + failed) * 100, 1) if succeeded + failed else None,
            failed=failed,
            take_rate=round(revenue / volume * 100, 2) if volume else None,
            average_payment=round(volume / succeeded) if succeeded else None,
            revenue_per_payment=round(revenue / succeeded) if succeeded else None,
        ),
    )


def _change(now, before):
    if now is None or before is None:
        return None
    if before == 0:
        return None if now == 0 else 'new'
    return round((now - before) / before * 100, 1)


# A contribution held because the provider's record disagrees with ours: a
# different amount, payer or network, a changed outcome, or one provider
# transaction claimed twice. Money may have moved; a person must look.
# Passing reasons (provider slow or unreachable, no record yet) are left out.
FLAGGED = ('CONFLICTING_PROVIDER_OUTCOME', 'CONFLICTING_PROVIDER_ACCOUNTING',
           'DUPLICATE_PROVIDER_TRANSACTION', 'MULTIPLE_PROVIDER_MATCHES', 'PROVIDER_UNVERIFIED',
           'REVERSED_AFTER_PAYOUT')


def money_waiting(db, now: int | None = None) -> dict:
    """Money that may be stuck and needs a person to look. Also drives admin alerts."""
    stuck = (now or int(time.time())) - STUCK_AFTER
    return dict(
        contributions_flagged=_count(db, ProviderPayment, ProviderPayment.review_reason.in_(FLAGGED)),
        pending_contributions=_count(db, ProviderPayment, ProviderPayment.status == 'PENDING',
                                     ProviderPayment.created_at < stuck),
        payouts_in_review=_count(db, Settlement, Settlement.state == 'REVIEW'),
        payouts_sending=_count(db, Settlement, Settlement.state == 'SENDING', Settlement.created_at < stuck),
        person_payments_in_review=_count(db, PersonExecution, PersonExecution.state == 'REVIEW'),
    )


def overview(db, days: int = 30, now: int | None = None) -> dict:
    now = now or int(time.time())
    since = now - days * DAY
    series = {_day(since + DAY * (i + 1)): dict(volume=0, revenue=0, count=0) for i in range(days)}
    recent: list = []
    cur = _window(db, since, now + 1, series, recent)
    prev = _window(db, since - days * DAY, since)
    col, per, out = cur['col'], cur['per'], cur['out']

    attention = dict(money_waiting(db, now), failed=cur['totals']['failed'])
    refusals = dict(db.execute(select(AuditEvent.action, func.count()).where(
        AuditEvent.at >= since, AuditEvent.action.in_(('LIMIT_REACHED', 'PAYMENT_PAUSED')))
        .group_by(AuditEvent.action)).all())
    attention['limit_reached'] = refusals.get('LIMIT_REACHED', 0)
    attention['payments_paused'] = refusals.get('PAYMENT_PAUSED', 0)

    # Money in Sendoh's care for organisers (all time): shares in, minus payouts.
    shares_in = db.scalar(select(func.coalesce(func.sum(ProviderPayment.amount), 0)).where(
        ProviderPayment.status == 'SUCCEEDED')) or 0
    paid_out = sum(s.payout_amount + int((s.amounts or {}).get('fees_total') or 0)
                   for s in db.scalars(select(Settlement).where(Settlement.state != 'REVIEW')))

    # All-time running totals, for the growth line.
    all_time = dict(
        volume=(shares_in + sum(int((q.amounts or {}).get('recipient_amount', 0)) for q in db.scalars(
            select(PersonQuote).join(PersonOrder, PersonOrder.quote_id == PersonQuote.id)
            .join(PersonExecution, PersonExecution.order_id == PersonOrder.id)
            .where(PersonExecution.state == 'SUCCEEDED')))),
        users=_count(db, User),
        collections=_count(db, Collection),
        active_collections=_count(db, Collection, Collection.status == 'ACTIVE'),
    )

    confirmed_rate = None
    if col['confirmed_charged']:
        confirmed_rate = round(float(col['confirmed_kept'] / col['confirmed_charged'] * 100), 2)

    totals = cur['totals']
    change = {k: _change(totals[k], prev['totals'][k]) for k in
              ('volume', 'revenue', 'transactions', 'paying', 'new_users', 'collections_created',
               'average_payment')}
    if totals['success_rate'] is not None and prev['totals']['success_rate'] is not None:
        change['success_rate'] = round(totals['success_rate'] - prev['totals']['success_rate'], 1)

    recent.sort(key=lambda r: r['at'], reverse=True)
    return dict(
        mode=active(), days=days, since=since, until=now, currency='XAF',
        totals=totals, previous=prev['totals'], change=change,
        collections=dict(count=col['count'], shares=col['shares'], charged=col['charged'],
                         mobile_money_charged=col['mobile_money_charged'], sendoh=col['sendoh'],
                         mobile_money_confirmed=dict(payments=col['confirmed_count'],
                                                     kept=int(col['confirmed_kept']),
                                                     rate=confirmed_rate)),
        person_payments=per,
        payouts=out,
        networks=cur['networks'],
        held=dict(in_collections=max(0, shares_in - paid_out)),
        all_time=all_time,
        attention=attention,
        daily=[dict(day=d, **v) for d, v in series.items()],
        recent=recent[:50],
    )


def router(database, actor, bearer, status=None):
    """`status` returns the build and configuration facts /health shows."""
    routes = APIRouter(prefix='/api/v1')

    def access(request: Request, credentials=Depends(bearer), db=Depends(database)):
        """Who is looking: (actor id or None, how). 404 for anyone else."""
        given = request.headers.get('x-sendoh-admin-key')
        if given is not None:
            if check_key(db, given):
                return None, 'key'
            raise HTTPException(404, 'Not found.')
        user = actor(credentials, db)
        if not is_admin(user):
            raise HTTPException(404, 'Not found.')
        return user.id, 'account'

    @routes.get('/admin/overview')
    def admin_overview(days: int = Query(30, ge=1, le=365), who=Depends(access),
                       db=Depends(database)):
        audit(db, who[0], 'DASHBOARD_VIEWED', days=days, via=who[1])
        db.commit()
        return overview(db, days)

    @routes.get('/admin/system')
    def admin_system(days: int = Query(30, ge=1, le=365), who=Depends(access),
                     db=Depends(database)):
        audit(db, who[0], 'DASHBOARD_VIEWED', days=days, view='system', via=who[1])
        db.commit()
        return system(db, days, status=status() if status else None)

    return routes


# ---- System: people, collections, activity, health ---------------------------

def _grouped(db, column, *where):
    return {str(k): v for k, v in db.execute(select(column, func.count()).where(*where).group_by(column)).all()}


def system(db, days: int = 30, now: int | None = None, status: dict | None = None) -> dict:
    from app.core.models import (MeSombWebhook, MoneyRequest, NearCode, Notification, Participant,
                                 PushDelivery, PushDevice, SignInDevice, SmsSend)
    now = now or int(time.time())
    since, before = now - days * DAY, now - 2 * days * DAY
    as_dt = lambda ts: datetime.fromtimestamp(ts, timezone.utc)  # noqa: E731

    def active(seconds):
        return db.scalar(select(func.count(func.distinct(SignInDevice.user_id))).where(
            SignInDevice.last_active_at >= now - seconds)) or 0

    series = {_day(since + DAY * (i + 1)): dict(signups=0, collections=0) for i in range(days)}
    for ts in db.scalars(select(User.created_at).where(User.created_at >= since)):
        if _day(ts) in series:
            series[_day(ts)]['signups'] += 1
    for created in db.scalars(select(Collection.created_at).where(Collection.created_at >= as_dt(since))):
        ts = int(created.replace(tzinfo=created.tzinfo or timezone.utc).timestamp())
        if _day(ts) in series:
            series[_day(ts)]['collections'] += 1

    new_users = _count(db, User, User.created_at >= since)
    new_before = _count(db, User, User.created_at >= before, User.created_at < since)
    created = _count(db, Collection, Collection.created_at >= as_dt(since))
    created_before = _count(db, Collection, Collection.created_at >= as_dt(before),
                            Collection.created_at < as_dt(since))
    by_status = _grouped(db, Collection.status)
    members = _count(db, Participant, Participant.user_id.is_not(None))
    total_collections = sum(by_status.values())
    invitations = _grouped(db, Participant.invitation_state, Participant.invited_at >= since)
    sent_invites = sum(invitations.values())

    last_webhook = db.scalar(select(func.max(MeSombWebhook.received_at)))
    stuck = now - STUCK_AFTER
    return dict(
        days=days, until=now,
        people=dict(
            total=_count(db, User),
            new=new_users, new_change=_change(new_users, new_before),
            with_username=_count(db, User, User.username.is_not(None)),
            active_day=active(DAY), active_week=active(7 * DAY), active_month=active(30 * DAY),
            push_enabled=db.scalar(select(func.count(func.distinct(PushDevice.user_id))).where(
                PushDevice.active == 1, PushDevice.expires_at > now)) or 0,
            platforms=_grouped(db, SignInDevice.platform, SignInDevice.last_active_at >= now - 30 * DAY),
        ),
        collections=dict(
            total=total_collections, created=created, created_change=_change(created, created_before),
            active=by_status.get('ACTIVE', 0), closed=by_status.get('CLOSED', 0),
            settled=by_status.get('SETTLED', 0), draft=by_status.get('DRAFT', 0),
            njangi=_count(db, Collection, Collection.recurring.is_(True)),
            members=members,
            members_per_collection=round(members / total_collections, 1) if total_collections else None,
            invitations_sent=sent_invites,
            invitations_accepted=invitations.get('ACCEPTED', 0),
            acceptance_rate=round(invitations.get('ACCEPTED', 0) / sent_invites * 100, 1) if sent_invites else None,
        ),
        activity=dict(
            money_requests=_count(db, MoneyRequest, MoneyRequest.created_at >= since),
            near_codes=_count(db, NearCode, NearCode.created_at >= since),
            notifications=_count(db, Notification, Notification.created_at >= since),
            sms=_grouped(db, SmsSend.status, SmsSend.created_at >= since),
            push=_grouped(db, PushDelivery.state, PushDelivery.due_at >= since),
        ),
        health=dict(
            **(status or {}),
            last_mesomb_message=last_webhook,
            queues=dict(
                push_waiting=_count(db, PushDelivery, PushDelivery.state.in_(('PENDING', 'SENDING')),
                                    PushDelivery.due_at < stuck),
                payments_pending=_count(db, ProviderPayment, ProviderPayment.status == 'PENDING',
                                        ProviderPayment.created_at < stuck),
                payouts_sending=_count(db, Settlement, Settlement.state == 'SENDING',
                                       Settlement.created_at < stuck),
                in_review=_count(db, Settlement, Settlement.state == 'REVIEW')
                + _count(db, PersonExecution, PersonExecution.state == 'REVIEW'),
            ),
        ),
        daily=[dict(day=d, **v) for d, v in series.items()],
    )
