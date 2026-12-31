"""The live switch: one setting moves Sendoh from test money to real money, safely."""
import hashlib
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.models import Base, ProviderPayment, User
from app.payments import mesomb_payments
from app.payments.mesomb_payments import configuration
from test_collections import headers
from test_mesomb_lifecycle import FakeProvider, setup, create, due, result


def env(monkeypatch, mode, **extra):
    monkeypatch.setenv('SENDOH_MESOMB_MODE', mode)
    for key in ('APPLICATION_KEY', 'ACCESS_KEY', 'SECRET_KEY', 'WEBHOOK_SECRET'):
        monkeypatch.setenv('MESOMB_' + key, 'test-' + key)
    for key, value in extra.items():
        monkeypatch.setenv(key, value)


def settings(environment, otp_provider='camoo'):
    return SimpleNamespace(environment=environment, otp_provider=otp_provider)


def test_live_needs_an_explicit_confirmation(monkeypatch):
    env(monkeypatch, 'live')
    with pytest.raises(RuntimeError, match='SENDOH_LIVE_PAYMENTS_CONFIRMED'):
        configuration(settings('production'))
    monkeypatch.setenv('SENDOH_LIVE_PAYMENTS_CONFIRMED', '1')
    config = configuration(settings('production'))
    assert config.mode == 'LIVE' and config.provider == 'MESOMB'
    # Any Cameroon number may pay for real; no sandbox numbers needed.
    assert config.allows('677123456') and config.test_phones == frozenset()


def test_live_on_staging_needs_its_own_permission_and_never_in_development(monkeypatch):
    env(monkeypatch, 'live', SENDOH_LIVE_PAYMENTS_CONFIRMED='1')
    with pytest.raises(RuntimeError, match='SENDOH_ALLOW_LIVE_ON_STAGING'):
        configuration(settings('staging'))
    monkeypatch.setenv('SENDOH_ALLOW_LIVE_ON_STAGING', '1')
    assert configuration(settings('staging')).mode == 'LIVE'
    with pytest.raises(RuntimeError, match='only on production or staging'):
        configuration(settings('development'))


def test_production_never_runs_on_the_sandbox_and_bad_values_stop_startup(monkeypatch):
    env(monkeypatch, 'sandbox', MESOMB_SANDBOX_CONFIRMED='1', MESOMB_TEST_PHONES='670000000')
    with pytest.raises(RuntimeError, match='never runs on the MeSomb sandbox'):
        configuration(settings('production'))
    sandbox = configuration(settings('staging'))
    assert sandbox.mode == 'SANDBOX'
    assert sandbox.allows('670000000') and not sandbox.allows('677123456')
    monkeypatch.setenv('SENDOH_MESOMB_MODE', 'maybe')
    with pytest.raises(RuntimeError, match='disabled, sandbox or live'):
        configuration(settings('staging'))
    monkeypatch.setenv('SENDOH_MESOMB_MODE', 'live')
    monkeypatch.delenv('MESOMB_SECRET_KEY')
    with pytest.raises(RuntimeError, match='Missing MeSomb live credentials'):
        configuration(settings('production'))


def test_live_money_needs_real_sign_in_codes(monkeypatch):
    """With codes logged or shown, anyone could sign in as an organizer and redirect a payout."""
    env(monkeypatch, 'live', SENDOH_LIVE_PAYMENTS_CONFIRMED='1', SENDOH_ALLOW_LIVE_ON_STAGING='1')
    with pytest.raises(RuntimeError, match='OTP_PROVIDER=camoo or infobip'):
        configuration(settings('staging', otp_provider='log'))
    for flag in ('SENDOH_SHOW_TEST_CODES', 'SENDOH_STAGING_PUSH_OTP'):
        monkeypatch.setenv(flag, '1')
        with pytest.raises(RuntimeError, match='never run with test codes'):
            configuration(settings('staging'))
        monkeypatch.delenv(flag)
    assert configuration(settings('staging')).mode == 'LIVE'


@pytest.fixture
def live(monkeypatch, tmp_path):
    """A server running live: the configuration says LIVE and so does the switch."""
    env(monkeypatch, 'sandbox', MESOMB_SANDBOX_CONFIRMED='1', MESOMB_TEST_PHONES='670000000')
    sandbox = configuration(settings('staging'))
    monkeypatch.setenv('SENDOH_MESOMB_MODE', 'live')
    import app.main as main
    monkeypatch.setattr(main, 'configuration', lambda s: replace(sandbox, mode='LIVE', test_phones=frozenset()))
    application = main.create_app('sqlite:///' + str(tmp_path / 'live.db'))
    Base.metadata.create_all(application.state.engine)
    with application.state.sessions() as db:
        db.add_all([User(display_name=n, username=n, token_hash=hashlib.sha256(n.encode()).hexdigest())
                    for n in ('alice', 'bob', 'eve')])
        db.commit()
    application.state.mesomb_client = FakeProvider()
    return TestClient(application)


def test_a_live_payment_uses_a_real_number_and_says_it_is_live(live):
    c, _ = setup(live)
    r = create(live, c, payer_phone='677123456')
    assert r.status_code == 201, r.text
    body = r.json()
    assert body['mode'] == 'LIVE' and body['provider'] == 'MESOMB' and body['notice'] is None
    due(live, body['id'])
    assert result(live, body['id'])['status'] == 'SUCCEEDED'
    detail = live.get(f"/api/v1/collections/{c['id']}", headers=headers()).json()
    assert detail['sandbox_collected_amount'] == 1000
    health = live.get('/health').json()
    assert health['payments_enabled'] is True and health['payments_mode'] == 'LIVE'


def test_test_money_never_counts_toward_a_live_collection(live):
    c, _ = setup(live)
    pid = create(live, c, payer_phone='677123456').json()['id']
    due(live, pid)
    # A leftover sandbox payment in the same collection.
    with live.app.state.sessions() as db:
        p = db.get(ProviderPayment, pid)
        db.add(ProviderPayment(**{k: getattr(p, k) for k in (
            'collection_id', 'participant_id', 'payer_id', 'beneficiary_id', 'fingerprint',
            'application_hash', 'amount', 'method', 'payer_phone', 'status', 'round',
            'created_at', 'updated_at', 'next_check_at')}, request_key='old-sandbox-key', mode='SANDBOX'))
        db.commit()
        assert db.scalar(select(ProviderPayment).where(ProviderPayment.mode == 'SANDBOX')) is not None
    detail = live.get(f"/api/v1/collections/{c['id']}", headers=headers()).json()
    assert detail['sandbox_collected_amount'] == 1000
