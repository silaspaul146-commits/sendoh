"""Batch 3: the audit log, fraud limits and shared rate counters."""
import time

import pytest
from fastapi import HTTPException
from sqlalchemy import select, func, update

from app.core.models import AuditEvent, PersonExecution, User
from app.core.rate import consume
from app.payments import risk
from test_person_execution import flow, start, Provider  # noqa: F401
from test_person_orders import prepared  # noqa: F401
from test_mesomb_lifecycle import client  # noqa: F401


def events(c, action):
    with c.app.state.sessions() as db:
        return db.scalars(select(AuditEvent).where(AuditEvent.action == action)).all()


def user_id(c, name):
    with c.app.state.sessions() as db:
        return db.scalar(select(User.id).where(User.username == name))


def test_a_started_payment_is_audited(flow):
    c, r, o = flow
    assert start(c, o).status_code == 200
    [e] = events(c, 'PERSON_PAYMENT_STARTED')
    assert e.actor_id == user_id(c, 'bob') and e.subject_id == o['id']
    assert e.amount == o['quote']['amounts']['total_debit']
    # Ids and amounts only: no phone numbers anywhere in the record.
    assert '682248238' not in str(e.detail) and '690000001' not in str(e.detail)


def test_daily_limit_refuses_before_any_money_moves(flow, monkeypatch):
    c, r, o = flow
    monkeypatch.setenv('SENDOH_DAILY_LIMIT', '100')
    response = start(c, o)
    assert response.status_code == 429
    assert 'up to 100 FCFA a day' in response.json()['error']['message']
    assert 'No money has moved' in response.json()['error']['message']
    assert c.app.state.mesomb_client.calls == []
    with c.app.state.sessions() as db:
        assert db.scalar(select(func.count()).select_from(PersonExecution)) == 0
    [e] = events(c, 'LIMIT_REACHED')
    assert e.detail['rule'] == 'DAILY' and e.detail['kind'] == 'PERSON_PAYMENT'
    assert events(c, 'PERSON_PAYMENT_STARTED') == []


def test_new_accounts_have_a_lower_limit(flow, monkeypatch):
    c, r, o = flow
    monkeypatch.setenv('SENDOH_NEW_ACCOUNT_DAILY_LIMIT', '100')
    with c.app.state.sessions() as db:
        db.execute(update(User).where(User.username == 'bob').values(created_at=int(time.time()) - 3600))
        db.commit()
    response = start(c, o)
    assert response.status_code == 429 and 'New accounts' in response.json()['error']['message']
    assert events(c, 'LIMIT_REACHED')[0].detail['rule'] == 'NEW_ACCOUNT_DAILY'


def test_established_accounts_keep_the_normal_limit(flow, monkeypatch):
    c, r, o = flow
    monkeypatch.setenv('SENDOH_NEW_ACCOUNT_DAILY_LIMIT', '100')
    with c.app.state.sessions() as db:
        db.execute(update(User).where(User.username == 'bob').values(created_at=int(time.time()) - 30 * 86400))
        db.commit()
    assert start(c, o).status_code == 200


def test_spent_counts_what_was_charged_and_ignores_failures(flow):
    c, r, o = flow
    bob = user_id(c, 'bob')
    assert start(c, o).status_code == 200
    with c.app.state.sessions() as db:
        assert risk.spent(db, bob, 0) == o['quote']['amounts']['total_debit']
        db.execute(update(PersonExecution).values(state='FAILED'))
        db.commit()
        assert risk.spent(db, bob, 0) == 0


def test_many_new_people_in_an_hour_pauses_the_next_one(flow, monkeypatch):
    c, r, o = flow
    monkeypatch.setattr(risk, 'spent', lambda db, uid, since: 0)
    recent = {f'person-{i}' for i in range(5)}
    monkeypatch.setattr(risk, '_recipients',
                        lambda db, uid, since=None, before=None: recent if since else {'old-friend'})
    with c.app.state.sessions() as db:
        bob = db.get(User, user_id(c, 'bob'))
        # Someone already paid before, or one of today's: fine.
        risk.check_outgoing(db, bob, 1000, 'PERSON_PAYMENT', 'old-friend')
        risk.check_outgoing(db, bob, 1000, 'PERSON_PAYMENT', 'person-1')
        with pytest.raises(HTTPException) as refused:
            risk.check_outgoing(db, bob, 1000, 'PERSON_PAYMENT', 'stranger')
        assert refused.value.status_code == 409 and 'paused' in refused.value.detail
    [e] = events(c, 'PAYMENT_PAUSED')
    assert e.detail['rule'] == 'MANY_NEW_PEOPLE' and e.detail['recipient'] == 'stranger'


def test_rate_counter_windows(flow):
    c, r, o = flow
    with c.app.state.sessions() as db:
        assert [consume(db, 'k', 2, 60) for _ in range(3)] == [True, True, False]
        assert consume(db, 'other', 2, 60) is True
        db.execute(update(__import__('app.core.models', fromlist=['RateCounter']).RateCounter)
                   .values(window_start=0))
        assert consume(db, 'k', 2, 60) is True


def test_audit_log_refuses_changes_on_postgres(flow):
    c, r, o = flow
    if c.app.state.engine.dialect.name != 'postgresql':
        pytest.skip('The append-only trigger is PostgreSQL-only.')
    assert start(c, o).status_code == 200
    with c.app.state.sessions() as db, pytest.raises(Exception):
        db.execute(update(AuditEvent).values(amount=0))
        db.commit()


def test_report_reads_the_log(flow):
    from app.core.audit_report import report
    c, r, o = flow
    assert start(c, o).status_code == 200
    with c.app.state.sessions() as db:
        rows = report(db, 0, 'PERSON_PAYMENT_STARTED')
        assert len(rows) == 1 and rows[0]['subject'] == o['id']
        assert report(db, 0, user_id=user_id(c, 'bob'))[0]['actor'] == user_id(c, 'bob')
        assert report(db, 0, 'SIGN_IN') == []
