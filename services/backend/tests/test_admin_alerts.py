"""Admin alerts: money that may be stuck reaches the admin's phone, without flooding it."""
import time

from sqlalchemy import select

from app.admin.alerts import check, still_waiting, REPEAT_AFTER
from app.core.models import Notification, ProviderPayment
from test_collections import headers
from test_mesomb_lifecycle import client, setup, create  # noqa: F401
from test_person_execution import Provider


def stuck_contribution(client):
    client.app.state.mesomb_client = Provider()
    c, _ = setup(client)
    pid = create(client, c).json()['id']
    with client.app.state.sessions() as db:
        p = db.get(ProviderPayment, pid)
        p.status, p.created_at = 'PENDING', int(time.time()) - 2 * 3600
        db.commit()
    return pid


def alerts(db):
    return db.scalars(select(Notification).where(Notification.kind == 'ADMIN_ALERT')).all()


def test_a_stuck_contribution_alerts_the_admin_once_per_six_hours(client, monkeypatch):
    monkeypatch.setenv('SENDOH_ADMIN_USERNAMES', 'alice')
    pid = stuck_contribution(client)
    now = int(time.time())
    with client.app.state.sessions() as db:
        assert check(db, now) == 1
        assert check(db, now + 60) == 1
        [n] = alerts(db)
        assert n.user_id and still_waiting(db, n)
    inbox = client.get('/api/v1/me/notifications', headers=headers('alice')).json()
    [item] = [i for i in inbox['items'] if i['kind'] == 'ADMIN_ALERT']
    assert item['title'] == 'A contribution has been pending for over an hour'
    assert item['collection_name'] == 'Sendoh admin'
    assert '670000000' not in str(inbox)
    # Bob is not an admin: nothing for him.
    bob = client.get('/api/v1/me/notifications', headers=headers('bob')).json()
    assert not [i for i in bob['items'] if i['kind'] == 'ADMIN_ALERT']

    with client.app.state.sessions() as db:
        check(db, now + REPEAT_AFTER)
        assert len(alerts(db)) == 2
        db.get(ProviderPayment, pid).status = 'SUCCEEDED'
        db.commit()
        # Cleared: the wording says so and no late push goes out.
        assert not still_waiting(db, alerts(db)[0])
    inbox = client.get('/api/v1/me/notifications', headers=headers('alice')).json()
    assert {i['title'] for i in inbox['items'] if i['kind'] == 'ADMIN_ALERT'} == {
        'Pending contributions have cleared'}


def test_no_admins_no_alerts(client, monkeypatch):
    monkeypatch.delenv('SENDOH_ADMIN_USERNAMES', raising=False)
    stuck_contribution(client)
    with client.app.state.sessions() as db:
        assert check(db) == 1
        assert alerts(db) == []


def test_nothing_waiting_nothing_sent(client, monkeypatch):
    monkeypatch.setenv('SENDOH_ADMIN_USERNAMES', 'alice')
    with client.app.state.sessions() as db:
        assert check(db) == 0
        assert alerts(db) == []
