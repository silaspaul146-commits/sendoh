"""The operator dashboard: only named accounts see it, it adds up, and it shows no numbers."""
from sqlalchemy import select

from app.core.models import AuditEvent
from test_collections import headers
from test_mesomb_lifecycle import client, setup, create, due, result  # noqa: F401
from test_person_execution import Provider, flow, start, sweep  # noqa: F401
from test_person_orders import prepared  # noqa: F401


def view(c, who='alice', days=30):
    return c.get(f'/api/v1/admin/overview?days={days}', headers=headers(who))


def test_hidden_from_everyone_not_named(client, monkeypatch):
    monkeypatch.delenv('SENDOH_ADMIN_USERNAMES', raising=False)
    assert view(client).status_code == 404
    monkeypatch.setenv('SENDOH_ADMIN_USERNAMES', 'alice')
    assert view(client, 'bob').status_code == 404
    assert client.get('/api/v1/admin/overview').status_code == 401


def test_contributions_add_up_and_the_view_is_audited(client, monkeypatch):
    monkeypatch.setenv('SENDOH_ADMIN_USERNAMES', ' @Alice , someone ')
    client.app.state.mesomb_client = Provider()
    c, _ = setup(client)
    pid = create(client, c).json()['id']
    due(client, pid)
    assert result(client, pid)['status'] == 'SUCCEEDED'
    r = view(client)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['mode'] == 'SANDBOX'
    # 1,000 share: Sendoh 25, Mobile Money 32, payer charged 1,057.
    assert body['collections']['count'] == 1
    assert body['collections']['shares'] == 1000 and body['collections']['charged'] == 1057
    assert body['collections']['sendoh'] == 25 and body['collections']['mobile_money_charged'] == 32
    assert body['totals']['revenue'] == 25 and body['totals']['volume'] == 1000
    assert body['held']['in_collections'] == 1000
    assert body['totals']['paying'] == 1 and body['totals']['success_rate'] == 100.0
    assert body['totals']['average_payment'] == 1000 and body['totals']['take_rate'] == 2.5
    # Nothing in the period before: growth reads as new, not as a division by zero.
    assert body['change']['revenue'] == 'new' and body['previous']['revenue'] == 0
    assert body['networks']['MTN'] == 1000 and body['all_time']['collections'] >= 1
    assert sum(d['revenue'] for d in body['daily']) == 25 and len(body['daily']) == 30
    [row] = body['recent']
    assert row['kind'] == 'CONTRIBUTION' and row['fees'] == 57 and len(row['ref']) == 8
    assert (row['paid'], row['mobile_money'], row['sendoh']) == (1057, 32, 25)
    assert '670000000' not in r.text and 'payer_phone' not in r.text
    with client.app.state.sessions() as db:
        [e] = db.scalars(select(AuditEvent).where(AuditEvent.action == 'DASHBOARD_VIEWED')).all()
        assert e.detail == {'days': 30, 'via': 'account'}


def test_person_payments_count(flow, monkeypatch):
    c, r, o = flow
    monkeypatch.setenv('SENDOH_ADMIN_USERNAMES', 'alice')
    assert start(c, o).status_code == 200
    sweep(c); sweep(c)
    body = view(c).json()
    amounts = o['quote']['amounts']
    assert body['person_payments']['count'] == 1
    assert body['person_payments']['sent'] == amounts['recipient_amount']
    assert body['person_payments']['sendoh'] == amounts['sendoh_fee']
    assert body['person_payments']['charged'] == amounts['total_debit']
    assert body['recent'][0]['kind'] == 'PERSON_PAYMENT'


def test_days_are_bounded(client, monkeypatch):
    monkeypatch.setenv('SENDOH_ADMIN_USERNAMES', 'alice')
    assert view(client, days=0).status_code == 422
    assert view(client, days=400).status_code == 422
    assert len(view(client, days=7).json()['daily']) == 7


def test_system_view_counts_people_and_collections(client, monkeypatch):
    monkeypatch.setenv('SENDOH_ADMIN_USERNAMES', 'alice')
    c, _ = setup(client)
    assert client.get('/api/v1/admin/system', headers=headers('bob')).status_code == 404
    r = client.get('/api/v1/admin/system?days=7', headers=headers())
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['people']['total'] >= 2
    assert body['collections']['total'] >= 1 and body['collections']['active'] >= 1
    assert body['collections']['created'] >= 1 and len(body['daily']) == 7
    assert sum(d['collections'] for d in body['daily']) >= 1
    assert body['health']['otp_provider'] and body['health']['payments_live'] is False
    assert set(body['health']['queues']) == {'push_waiting', 'payments_pending', 'payouts_sending', 'in_review'}
    assert '+237' not in r.text and 'phone' not in r.text.replace('phones', '')


KEY = 'k' * 40


def test_the_private_key_opens_it_without_signing_in(client, monkeypatch):
    monkeypatch.setenv('SENDOH_ADMIN_KEY', KEY)
    monkeypatch.delenv('SENDOH_ADMIN_USERNAMES', raising=False)
    r = client.get('/api/v1/admin/overview?days=7', headers={'X-Sendoh-Admin-Key': KEY})
    assert r.status_code == 200, r.text
    assert client.get('/api/v1/admin/system?days=7', headers={'X-Sendoh-Admin-Key': KEY}).status_code == 200
    assert client.get('/api/v1/admin/overview', headers={'X-Sendoh-Admin-Key': 'nope'}).status_code == 404
    with client.app.state.sessions() as db:
        e = db.scalars(select(AuditEvent).where(AuditEvent.action == 'DASHBOARD_VIEWED')).first()
        assert e.actor_id is None and e.detail['via'] == 'key'


def test_short_or_missing_key_never_works(client, monkeypatch):
    monkeypatch.setenv('SENDOH_ADMIN_KEY', 'short')
    assert client.get('/api/v1/admin/overview', headers={'X-Sendoh-Admin-Key': 'short'}).status_code == 404
    monkeypatch.delenv('SENDOH_ADMIN_KEY')
    assert client.get('/api/v1/admin/overview', headers={'X-Sendoh-Admin-Key': ''}).status_code == 404


def test_ten_wrong_keys_lock_every_key_for_the_hour(client, monkeypatch):
    monkeypatch.setenv('SENDOH_ADMIN_KEY', KEY)
    for _ in range(10):
        assert client.get('/api/v1/admin/overview', headers={'X-Sendoh-Admin-Key': 'x' * 40}).status_code == 404
    locked = client.get('/api/v1/admin/overview', headers={'X-Sendoh-Admin-Key': KEY})
    assert locked.status_code == 429
