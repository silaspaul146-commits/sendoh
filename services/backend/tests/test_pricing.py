import random

import pytest

from app.payments import pricing as P


def test_business_model_example_rounds_in_the_organizers_favour():
    s = P.split(200_000, 20)
    assert s['target'] == 204_082          # 200,000 ÷ 0.98, rounded up
    assert s['share'] == 10_205            # rounded up, never down
    assert s['pot'] == 204_100
    assert s['payout_provider_fee'] == 2_041 and s['payout_sendoh_fee'] == 2_041
    assert s['receives'] == 200_018        # at least what was asked
    assert s['rounding_extra'] == 18


def test_payer_sees_share_plus_frais():
    c = P.contribution(10_205)
    assert c['collection_fee'] == 205      # a plain 2% of the share
    assert c['sendoh_fee'] == 62           # 0.6%, rounded up
    assert c['fees'] == 267 and c['total'] == 10_472
    # Mobile Money keeps 2% of 10,472 = 210; Sendoh absorbs the extra 5.
    assert c['provider_takes'] == 210 and c['sendoh_keeps'] == 57
    assert c['pot_receives'] - c['sendoh_keeps'] == 10_205


def test_sendoh_fee_minimum_cap_and_small_payments():
    assert P.sendoh_fee(999) == 0          # no Sendoh fee under 1,000
    assert P.sendoh_fee(1_000) == 20       # minimum
    assert P.sendoh_fee(5_000) == 30
    assert P.sendoh_fee(10_000_000) == 10_000  # cap


def test_any_amount_pot_pays_two_percent_at_payout():
    assert P.payout_for(100_000)['receives'] == 98_000
    assert P.payout_for(1)['receives'] == 0


def test_organizer_set_amounts_add_up_to_at_least_what_was_wanted():
    wanted = [20_000, 15_000, 7_500, 3_333]
    pot = sum(P.asked_for(w) for w in wanted)
    assert P.payout_for(pot)['receives'] >= sum(wanted)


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
        s = P.split(desired, people)
        assert s['receives'] >= desired
        # Never more than one share's worth of rounding plus a franc.
        assert s['receives'] - desired <= people + 1
        # The target is the smallest pot that works.
        assert P.payout_for(s['target'])['receives'] >= desired
        if s['target'] > 1:
            assert P.payout_for(s['target'] - 1)['receives'] < desired
        c = P.contribution(s['share']) if s['share'] <= 900_000_000 else None
        if c:
            # Every franc of the share reaches the pot, whatever Sendoh keeps.
            assert c['pot_receives'] - c['sendoh_keeps'] == c['share']
            assert c['fees'] == P.ceil_div(c['share'] * 200, 10_000) + P.sendoh_fee(c['share'])


def test_receives_never_drops_when_the_pot_grows():
    previous = 0
    for pot in range(1, 30_000):
        now = P.payout_for(pot)['receives']
        assert now >= previous
        previous = now


def test_a_collection_keeps_its_pricing_version():
    snap = P.V1.snapshot()
    assert P.for_collection(snap) == P.V1
    assert P.for_collection(None) == P.V1
    custom = dict(snap, version='pilot-x', sendoh_bps=80)
    assert P.for_collection(custom).sendoh_bps == 80


def test_preview_endpoint_returns_server_numbers(tmp_path):
    from fastapi.testclient import TestClient
    from app.main import create_app
    client = TestClient(create_app(f'sqlite:///{tmp_path}/pricing.db'))
    r = client.post('/api/v1/pricing/preview', json={'kind': 'split', 'amount': 200_000, 'people': 20})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body['share'] == 10_205 and body['receives'] == 200_018
    assert body['contribution']['total'] == 10_472
    r = client.post('/api/v1/pricing/preview', json={'kind': 'split', 'amount': 200_000})
    assert r.status_code == 422
    r = client.post('/api/v1/pricing/preview', json={'kind': 'contribution', 'amount': 500})
    assert r.json()['sendoh_fee'] == 0


def test_sendoh_never_keeps_less_than_nothing():
    # Under 1,000 there is no Sendoh fee; Mobile Money's rounding is at most a franc
    # or two, which is taken from Sendoh's payout fee at settlement instead.
    for share in range(1, 50_000, 7):
        c = P.contribution(share)
        assert c['sendoh_keeps'] >= -2
        if c['sendoh_fee']:
            assert c['sendoh_keeps'] >= 0
