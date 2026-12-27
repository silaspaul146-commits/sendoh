"""A new receiving number is announced everywhere and waits a day before payouts."""
from sqlalchemy import update

from app.core.models import ReceivingDestination
from test_collections import headers
from test_invitations import bind_phone
from test_mesomb_lifecycle import client  # noqa: F401
from test_money_numbers import add, BASE


def verify_new(client, phone):
    r = add(client, phone, receive_default=True)
    n, c = r.json()['number'], r.json()['challenge']
    ok = client.post(f"{BASE}/{n['id']}/verify", headers=headers('bob'),
                     json={'challenge_id': c['challenge_id'], 'code': c['test_code']})
    assert ok.status_code == 200, ok.text
    return n, ok.json()


def inbox(client):
    return client.get('/api/v1/me/notifications', headers=headers('bob')).json()['items']


def test_first_receiving_number_needs_no_wait_or_alert(client):
    bind_phone(client)
    r = add(client, '690123456')
    assert r.json()['payouts_start_at'] is None
    assert not [i for i in inbox(client) if i['kind'] == 'RECEIVING_CHANGED']


def test_new_number_waits_a_day_and_is_announced(client, monkeypatch):
    monkeypatch.setenv('SENDOH_SHOW_TEST_CODES', '1')
    bind_phone(client)
    first = add(client, '690123456').json()['number']
    _, listing = verify_new(client, '671234589')
    assert listing['payouts_start_at'] is not None
    dest = client.get('/api/v1/me/receiving-destination', headers=headers('bob')).json()
    assert dest['destination']['payouts_start_at'] == listing['payouts_start_at']
    alerts = [i for i in inbox(client) if i['kind'] == 'RECEIVING_CHANGED']
    assert len(alerts) == 1 and 'ending 589' in alerts[0]['title']
    # Going back to a number used before is instant: the owner can undo a change.
    back = client.post(f"{BASE}/{first['id']}/defaults", headers=headers('bob'),
                       json={'receive_default': True})
    assert back.status_code == 200 and back.json()['payouts_start_at'] is None


def test_hold_ends_after_a_day(client, monkeypatch):
    monkeypatch.setenv('SENDOH_SHOW_TEST_CODES', '1')
    bind_phone(client)
    add(client, '690123456')
    verify_new(client, '671234589')
    with client.app.state.sessions() as db:
        db.execute(update(ReceivingDestination).values(created_at=ReceivingDestination.created_at - 86401))
        db.commit()
    assert client.get(BASE, headers=headers('bob')).json()['payouts_start_at'] is None
