"""Priced collections, end to end: the payer approves share + fees, MeSomb is asked
for exactly that, the share counts toward the collection, and at settlement the
organizer receives the pricing payout while the pot keeps the payout fees."""
from sqlalchemy import select

from app.core.models import ProviderPayment, Settlement
from test_collections import headers
from test_mesomb_lifecycle import client, setup, create, due, result  # noqa: F401
from test_person_execution import Provider
from test_receiving import identify, save
from test_settlement import overview, close, deposits


def quote(client, c, amount=1000):
    return client.post('/api/v1/provider-payments/quote', headers=headers('bob'),
                       json=dict(collection_id=c['id'], amount=amount, method='MTN',
                                 payer_phone='670000000'))


def test_new_collections_carry_their_pricing(client):
    c, _ = setup(client)
    assert c['pricing']['version'] == '2026-12-v1'


def test_review_shows_share_plus_fees_before_approval(client):
    c, _ = setup(client)
    q = quote(client, c, 10_102)
    assert q.status_code == 200, q.text
    q = q.json()
    assert q['contribution'] == 10_102
    assert q['fees'] == {'mobile_money': 203, 'sendoh': 81}
    assert q['payer_fees'] == 284 and q['total'] == 10_386 and q['fees_from'] == 'PAYER'


def test_mesomb_is_asked_for_the_total_and_the_share_counts(client):
    client.app.state.mesomb_client = Provider()
    c, _ = setup(client)
    r = create(client, c)
    assert r.status_code == 201, r.text
    pid = r.json()['id']
    collect = [d for kind, d in client.app.state.mesomb_client.calls if kind == 'collect'][-1]
    assert collect['amount'] == 1045 and collect['fees_included'] is True
    due(client, pid)
    paid = result(client, pid)
    assert paid['status'] == 'SUCCEEDED'
    assert paid['amount'] == 1000 and paid['charged_amount'] == 1045
    assert paid['fees'] == {'mobile_money': 20, 'sendoh': 25, 'total': 45}
    with client.app.state.sessions() as db:
        p = db.get(ProviderPayment, pid)
        assert (p.collection_fee, p.sendoh_fee, p.pricing_version) == (20, 25, '2026-12-v1')
    # The organizer's progress counts the share, never the fees.
    detail = client.get(f"/api/v1/collections/{c['id']}", headers=headers()).json()
    assert detail['sandbox_collected_amount'] == 1000


def test_settlement_sends_the_pricing_payout(client, monkeypatch):
    client.app.state.mesomb_client = Provider()
    c, _ = setup(client)
    identify(client, 'alice', '+237682248238')
    assert save(client).status_code == 200
    object.__setattr__(client.app.state.mesomb_config, 'test_phones',
                       frozenset(('670000000', '682248238')))
    monkeypatch.setenv('SENDOH_SANDBOX_SETTLEMENT_PAYOUTS', '1')
    monkeypatch.delenv('SENDOH_SANDBOX_SETTLEMENT_FEE_POLICY', raising=False)
    pid = create(client, c).json()['id']
    due(client, pid)
    o = overview(client, c)
    assert o['blockers'] == [], o
    q = o['quote']
    # 1,000 of shares: the aggregator's 1% leaves the pot at payout, 990 reaches the phone.
    assert q['payout_amount'] == 990 and q['fees_total'] == 10
    assert q['payout_provider_fee'] == 10 and q['payout_sendoh_fee'] == 0
    r = close(client, c, 990)
    assert r.status_code in (200, 201), r.text
    assert [d['amount'] for d in deposits(client)] == [990]
    with client.app.state.sessions() as db:
        s = db.scalar(select(Settlement).where(Settlement.collection_id == c['id']))
        assert s.policy['version'] == '2026-12-v1'
