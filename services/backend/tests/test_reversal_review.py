"""A contribution reversed after the round's money was sent stays flagged until a person closes it."""
import pytest
from sqlalchemy import select

from app.admin.dashboard import money_waiting
from app.core.models import AuditEvent
from app.payments.review import resolve
from test_mesomb_lifecycle import client, setup, create, due, result  # noqa: F401


def test_reversal_after_payout_is_flagged_and_closed_with_a_note(client, monkeypatch):
    c, _ = setup(client)
    pid = create(client, c).json()['id']
    due(client, pid)
    assert result(client, pid)['status'] == 'SUCCEEDED'
    monkeypatch.setattr('app.payments.mesomb_payments.paid_out', lambda db, p: True)
    client.app.state.mesomb_client.status = 'REFUNDED'
    due(client, pid)
    assert result(client, pid)['status'] == 'REFUNDED'
    assert result(client, pid)['review_reason'] == 'REVERSED_AFTER_PAYOUT'
    # Later checks find nothing new, but the flag stays for a person.
    due(client, pid)
    assert result(client, pid)['review_reason'] == 'REVERSED_AFTER_PAYOUT'
    with client.app.state.sessions() as db:
        assert money_waiting(db)['contributions_flagged'] == 1
        with pytest.raises(ValueError, match='Say what was done'):
            resolve(db, pid, 'ok')
        assert resolve(db, pid, 'Payer repaid the organizer in cash') .startswith('Resolved')
        [event] = db.scalars(select(AuditEvent).where(AuditEvent.action == 'REVIEW_RESOLVED')).all()
        assert event.subject_id == pid and event.detail['previous'] == 'REVERSED_AFTER_PAYOUT'
        assert money_waiting(db)['contributions_flagged'] == 0
        with pytest.raises(ValueError, match='Nothing to resolve'):
            resolve(db, pid, 'again please')
    # The money record itself is untouched.
    assert result(client, pid)['status'] == 'REFUNDED'


def test_reversal_before_any_payout_is_not_flagged(client):
    c, _ = setup(client)
    pid = create(client, c).json()['id']
    due(client, pid)
    client.app.state.mesomb_client.status = 'REFUNDED'
    due(client, pid)
    assert result(client, pid)['status'] == 'REFUNDED' and result(client, pid)['review_reason'] is None
