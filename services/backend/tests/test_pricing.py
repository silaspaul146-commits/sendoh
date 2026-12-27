import random

import pytest

from app.payments import pricing as P


V1 = P.V1


# ---- Current model (v2): MeSomb 3% in, 0% out; Sendoh 0.7% -----------------

def test_current_model_contributor_pays_share_plus_fees_organizer_gets_it_all():
    assert P.CURRENT is P.V2
    s = P.split(200_000, 20)
    assert (s['target'], s['share'], s['pot']) == (200_000, 10_000, 200_000)  # no 1% raise
    assert s['payout_fees'] == 0 and s['receives'] == 200_000               # sending is free
    c = P.contribution(10_000)
    assert c['sendoh_fee'] == 70                                            # 0.7%
    assert c['total'] == 10_382                                             # ceil(10,070 / 0.97)
    assert c['collection_fee'] == 312 and c['fees'] == 382
    # MeSomb keeps 3% of the whole debit; the pot gets the share, Sendoh its whole fee.
    assert c['provider_takes'] == 312
    assert c['pot_receives'] == 10_070 and c['sendoh_keeps'] == 70


def test_current_model_examples():
    rows = {500: (20, 537), 1_000: (25, 1_057), 5_000: (35, 5_191), 50_000: (350, 51_908)}
    for share, (sendoh, total) in rows.items():
        c = P.contribution(share)
        assert (c['sendoh_fee'], c['total']) == (sendoh, total), share
    assert P.sendoh_fee(10_000_000) == 10_000  # cap unchanged


def test_current_model_holds_for_many_amounts():
    rng = random.Random(3)
    for _ in range(5_000):
        share = rng.randint(1, 900_000_000)
        c = P.contribution(share)
        # Smallest debit whose 3% (rounded up) still leaves share + Sendoh's fee.
        assert c['total'] - P.ceil_div(c['total'] * 300, 10_000) >= share + c['sendoh_fee']
        assert (c['total'] - 1) - P.ceil_div((c['total'] - 1) * 300, 10_000) < share + c['sendoh_fee']
        assert c['sendoh_keeps'] >= c['sendoh_fee'] and c['pot_receives'] - c['sendoh_keeps'] == share
        assert c['fees'] == c['total'] - share


def test_current_model_person_payment_has_no_sendoh_fee(monkeypatch):
    from app.payments import fee_quotes
    monkeypatch.delenv('SENDOH_SANDBOX_PERSON_FEE_POLICY', raising=False)
    a = fee_quotes.calculate(5_000, fee_quotes.configured_policy())
    assert (a['sendoh_fee'], a['delivery_fee'], a['collection_fee']) == (0, 0, 155)
    assert a['total_debit'] == 5_155 and a['expected_collection_net'] == 5_000


def test_older_snapshots_still_load():
    old = {k: v for k, v in V1.snapshot().items() if k not in ('gross_up', 'person_sendoh')}
    assert P.for_collection(old) == V1
    assert P.for_collection(dict(old, version='pilot-y')).gross_up is False


def test_preview_endpoint_returns_server_numbers(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app
    client = TestClient(create_app(f'sqlite:///{tmp_path}/pricing.db'))
    r = client.post('/api/v1/pricing/preview', json={'kind': 'split', 'amount': 200_000, 'people': 20})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['share'] == 10_000 and body['receives'] == 200_000
    assert body['contribution']['total'] == 10_382
    r = client.post('/api/v1/pricing/preview', json={'kind': 'split', 'amount': 200_000})
    assert r.status_code == 422
    r = client.post('/api/v1/pricing/preview', json={'kind': 'contribution', 'amount': 500})
    assert r.json()['sendoh_fee'] == 20
    r = client.post('/api/v1/pricing/preview', json={'kind': 'asked_many', 'amounts': [20_000, 10_000, 5_000]})
    assert r.status_code == 200, r.text
    assert r.json()['asks'] == [20_000, 10_000, 5_000] and r.json()['receives'] == 35_000
    assert client.post('/api/v1/pricing/preview', json={'kind': 'asked_many', 'amounts': [0]}).status_code == 422
    assert client.post('/api/v1/pricing/preview', json={'kind': 'split'}).status_code == 422


# ---- First model (v1), kept for collections created with it ----------------

def test_business_model_example_rounds_in_the_organizers_favour():
    s = P.split(200_000, 20, V1)
    assert s['target'] == 202_021          # 200,000 ÷ 0.99, rounded up: covers the 1% payout fee
    assert s['share'] == 10_102            # rounded up, never down
    assert s['pot'] == 202_040
    assert s['payout_provider_fee'] == 2_021 and s['payout_sendoh_fee'] == 0
    assert s['receives'] == 200_019        # at least what was asked
    assert s['rounding_extra'] == 19


def test_contributor_pays_share_plus_two_percent_plus_sendoh():
    c = P.contribution(10_000, V1)
    assert (c['collection_fee'], c['sendoh_fee'], c['fees'], c['total']) == (200, 80, 280, 10_280)
    c = P.contribution(10_102, V1)
    assert c['collection_fee'] == 203      # a plain 2% of the share
    assert c['sendoh_fee'] == 81           # 0.8%, rounded up
    assert c['fees'] == 284 and c['total'] == 10_386
    # Mobile Money keeps 2% of 10,386 = 208; Sendoh absorbs the extra 5.
    assert c['provider_takes'] == 208 and c['sendoh_keeps'] == 76
    assert c['pot_receives'] - c['sendoh_keeps'] == 10_102


def test_sendoh_fee_minimum_and_cap():
    assert P.sendoh_fee(500, V1) == 20         # flat 20 under 1,000
    assert P.sendoh_fee(999, V1) == 20
    assert P.sendoh_fee(1_000, V1) == 25       # minimum
    assert P.sendoh_fee(5_000, V1) == 40
    assert P.sendoh_fee(10_000_000, V1) == 10_000  # cap


def test_any_amount_pot_pays_one_percent_at_payout():
    assert P.payout_for(100_000, V1)['receives'] == 99_000
    assert P.payout_for(1, V1)['receives'] == 0


def test_organizer_set_amounts_add_up_to_at_least_what_was_wanted():
    wanted = [20_000, 15_000, 7_500, 3_333]
    pot = sum(P.asked_for(w, V1) for w in wanted)
    assert P.payout_for(pot, V1)['receives'] >= sum(wanted)


def test_rejects_non_whole_amounts():
    for bad in (0, -5, 10.5, True, '100'):
        with pytest.raises(ValueError):
            P.contribution(bad)
    with pytest.raises(ValueError):
        P.split(10_000, 0)


def test_properties_hold_for_many_amounts():
    rng = random.Random(17)
    for _ in range(5_000):
        desired = rng.randint(1, 50_000_000)
        people = rng.randint(1, 200)
        s = P.split(desired, people, V1)
        assert s['receives'] >= desired
        # Never more than one share's worth of rounding plus a franc.
        assert s['receives'] - desired <= people + 1
        # The target is the smallest pot that works.
        assert P.payout_for(s['target'], V1)['receives'] >= desired
        if s['target'] > 1:
            assert P.payout_for(s['target'] - 1, V1)['receives'] < desired
        c = P.contribution(s['share'], V1) if s['share'] <= 900_000_000 else None
        if c:
            # Every franc of the share reaches the pot, whatever Sendoh keeps.
            assert c['pot_receives'] - c['sendoh_keeps'] == c['share']
            assert c['fees'] == P.ceil_div(c['share'] * 200, 10_000) + P.sendoh_fee(c['share'], V1)


def test_receives_never_drops_when_the_pot_grows():
    previous = 0
    for pot in range(1, 30_000):
        now = P.payout_for(pot, V1)['receives']
        assert now >= previous
        previous = now


def test_a_collection_keeps_its_pricing_version():
    snap = P.V1.snapshot()
    assert P.for_collection(snap) == P.V1
    assert P.for_collection(None) == P.V1
    custom = dict(snap, version='pilot-x', sendoh_bps=80)
    assert P.for_collection(custom).sendoh_bps == 80



def test_sendoh_always_keeps_most_of_its_fee():
    # Mobile Money's few extra francs never eat Sendoh's whole fee.
    for share in range(1, 2_000_000, 997):
        c = P.contribution(share, V1)
        assert 0 < c['sendoh_keeps'] <= c['sendoh_fee']


def test_person_payment_payer_covers_everything(monkeypatch):
    from app.payments import fee_quotes
    monkeypatch.delenv('SENDOH_SANDBOX_PERSON_FEE_POLICY', raising=False)
    policy = fee_quotes.PricedPolicy(V1)
    a = fee_quotes.calculate(1_500, policy)
    # Christelle receives 1,500; the payer approves 1,500 + 30 + 15 + 25.
    assert a['recipient_amount'] == 1_500
    assert (a['collection_fee'], a['delivery_fee'], a['sendoh_fee']) == (30, 15, 25)
    assert a['total_debit'] == 1_570
    # Mobile Money keeps 2% of 1,570 = 32; enough remains to deliver 1,500 + 15.
    assert a['expected_collection_net'] == 1_538
    assert a['expected_collection_net'] >= 1_500 + a['delivery_fee']
    small = fee_quotes.calculate(500, policy)
    assert small['sendoh_fee'] == 20 and small['total_debit'] == 500 + 10 + 5 + 20
    assert policy.fingerprint == fee_quotes.PricedPolicy(V1).fingerprint

