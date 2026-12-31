"""One payment-state contract for every screen.

Clients read `position` (one member) and `totals` (one collection) and must not
derive payment state from any other field. Rules:

- Membership is not payment: a member who has not joined has no payment state.
- Only provider-confirmed money is `confirmed_amount`. Money awaiting provider
  confirmation is `pending_amount`; it never counts toward progress or remaining.
- An open contribution (no expected amount) has no invented personal target.
- Legacy simulator records are excluded entirely.
- Recurring collections run in rounds: every figure is for the current round.
- `environment` says which money this is: SANDBOX (test) or LIVE (real), from app.payments.mode.
- Cash recorded by the organizer counts toward a share and the amount raised, but is
  always reported as `cash_amount`, never merged into provider-confirmed money.
"""
from app.payments.mode import active
from sqlalchemy import select, func
from app.core.models import ProviderPayment



def current_round(model):
    """Rows of `model` that belong to their collection's current round."""
    from app.core.models import Collection
    return model.round == select(Collection.round).where(
        Collection.id == model.collection_id).scalar_subquery()


def money(amount: int) -> str:
    return f'{amount:,} FCFA'


def _sums(db, collection_id, participant_id=None):
    def total(status):
        q = select(func.coalesce(func.sum(ProviderPayment.amount), 0)).where(
            ProviderPayment.collection_id == collection_id,
            ProviderPayment.mode == active(), ProviderPayment.status == status,
            current_round(ProviderPayment))
        if participant_id is not None:
            q = q.where(ProviderPayment.participant_id == participant_id)
        return int(db.scalar(q))
    return total('SUCCEEDED'), total('PENDING')


def _cash(db, collection_id, participant_id=None):
    from app.core.models import CashRecord
    q = select(func.coalesce(func.sum(CashRecord.amount), 0)).where(
        CashRecord.collection_id == collection_id, current_round(CashRecord))
    if participant_id is not None:
        q = q.where(CashRecord.participant_id == participant_id)
    return int(db.scalar(q))


def member_position(db, participant, membership: str) -> dict:
    """membership is the effective invitation state (EXPIRED already applied)."""
    confirmed, pending = _sums(db, participant.collection_id, participant.id)
    cash = _cash(db, participant.collection_id, participant.id)
    paid = confirmed + cash
    expected = participant.expected_amount
    remaining = max(0, expected - paid) if expected else None
    if membership != 'ACCEPTED' and paid == 0 and pending == 0:
        state = {'PENDING': 'INVITED', 'DECLINED': 'DECLINED', 'CANCELLED': 'CANCELLED',
                 'EXPIRED': 'EXPIRED'}.get(membership, 'NOT_JOINED')
    elif pending > 0:
        state = 'CONFIRMING'
    elif paid == 0:
        state = 'NOT_STARTED'
    elif remaining is None:
        state = 'CONTRIBUTED'
    elif remaining > 0:
        state = 'PARTIAL'
    else:
        state = 'FULFILLED'
    return dict(state=state, membership=membership, environment=active(),
                confirmed_amount=confirmed, pending_amount=pending,
                # Cash is the organizer's declaration, reported separately from MeSomb evidence.
                cash_amount=cash, paid_amount=paid,
                expected_amount=expected, remaining_amount=remaining)


def _contributors(db, collection_id):
    from app.core.models import CashRecord
    paid = set(db.scalars(select(ProviderPayment.participant_id).where(
        ProviderPayment.collection_id == collection_id, ProviderPayment.mode == active(),
        ProviderPayment.status == 'SUCCEEDED', current_round(ProviderPayment))))
    paid |= set(db.scalars(select(CashRecord.participant_id).where(
        CashRecord.collection_id == collection_id, current_round(CashRecord))))
    return len(paid)


def collection_totals(db, collection) -> dict:
    confirmed, pending = _sums(db, collection.id)
    cash = _cash(db, collection.id)
    raised = confirmed + cash
    target = collection.target_amount
    return dict(environment=active(), confirmed_amount=confirmed, pending_amount=pending,
                cash_amount=cash, raised_amount=raised, target_amount=target,
                # People whose payment counted, not people who joined.
                contributors=_contributors(db, collection.id),
                remaining_amount=max(0, target - raised) if target else None,
                target_reached=bool(target) and raised >= target,
                **member_counts(db, collection))


def member_counts(db, collection) -> dict:
    """How many joined, and how many of them have paid their part this round
    (or anything, when there is no set share). Counts only, safe to show anyone.

    Same rule as member_position (paid, nothing awaiting confirmation, share
    covered), in three grouped queries so a big group stays cheap."""
    from app.core.models import CashRecord, Participant
    joined = db.execute(select(Participant.id, Participant.expected_amount).where(
        Participant.collection_id == collection.id, Participant.invitation_state == 'ACCEPTED')).all()
    if not joined:
        return dict(members=0, members_paid=0)

    def by_member(amount, *where):
        return dict(db.execute(select(amount.table.c.participant_id, func.sum(amount)).where(
            amount.table.c.collection_id == collection.id, *where)
            .group_by(amount.table.c.participant_id)).all())
    live = (ProviderPayment.mode == active(), current_round(ProviderPayment))
    confirmed = by_member(ProviderPayment.amount, ProviderPayment.status == 'SUCCEEDED', *live)
    pending = by_member(ProviderPayment.amount, ProviderPayment.status == 'PENDING', *live)
    cash = by_member(CashRecord.amount, current_round(CashRecord))
    paid = 0
    for pid, expected in joined:
        total = int(confirmed.get(pid) or 0) + int(cash.get(pid) or 0)
        if total > 0 and not pending.get(pid) and (not expected or total >= expected):
            paid += 1
    return dict(members=len(joined), members_paid=paid)
