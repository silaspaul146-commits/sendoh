"""Provider independence: a second provider plugs in with one adapter and one setting."""
import hashlib
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.core.models import Base, ProviderPayment, User
from app.payments import gateway
from app.payments.gateway import PaymentGateway, ReconciliationRequired, as_gateway
from app.payments.providers.mesomb import MeSombGateway
from test_mesomb_lifecycle import FakeProvider, setup, create, due, result


class FakePay:
    """An imaginary provider with its own record format: nothing like MeSomb's."""
    name = 'FAKEPAY'

    def __init__(self):
        self.charges = {}

    def collect(self, *, external_id, amount, payer, service, fees_included):
        self.charges[external_id] = dict(ref='fp-' + external_id, state='done', paid=amount,
                                         cut=round(amount * 0.03), who=payer, net=service)
        return {'accepted': True}

    def deposit(self, *, external_id, amount, receiver, service):
        self.charges[external_id] = dict(ref='fp-' + external_id, state='done', paid=amount, cut=0,
                                         who=receiver, net=service)
        return {'accepted': True}

    def lookup(self, external_id):
        return [self.charges[external_id]] if external_id in self.charges else []

    def _state(self, record):
        return {'done': 'SUCCEEDED', 'failed': 'FAILED'}.get(record['state'], 'PENDING')

    def verify_collection(self, record, *, amount, service, payer, provider_id=None):
        if record['paid'] != amount or record['net'] != service or record['who'] != payer:
            raise ReconciliationRequired('FIELD_MISMATCH')
        return self._state(record)

    def collection_amounts(self, record, *, amount):
        gross, fee = Decimal(record['paid']), Decimal(record['cut'])
        return gross, fee, gross - fee

    def verify_delivery(self, record, *, amount, service, phone, provider_id=None):
        if record['paid'] != amount or record['who'] != phone:
            raise ReconciliationRequired('PAYOUT_EVIDENCE_UNVERIFIED')
        return self._state(record), Decimal(record['paid']), Decimal(0)

    def reference(self, record):
        return record['ref']

    def status(self, record):
        return record['state']

    def evidence(self, record):
        return {}

    def failure(self, exc):
        return type(exc).__name__


def test_adapters_meet_the_port():
    assert isinstance(FakePay(), PaymentGateway)
    assert isinstance(MeSombGateway(FakeProvider()), PaymentGateway)
    # A bare MeSomb-format transport is wrapped; a full gateway is used as is.
    assert isinstance(as_gateway(FakeProvider()), MeSombGateway)
    pay = FakePay()
    assert as_gateway(pay) is pay


def test_unknown_provider_stops_startup(monkeypatch):
    from types import SimpleNamespace
    from app.payments.mesomb_payments import configuration
    monkeypatch.setenv('SENDOH_MESOMB_MODE', 'sandbox')
    monkeypatch.setenv('SENDOH_PAYMENTS_PROVIDER', 'nobody')
    with pytest.raises(RuntimeError, match='SENDOH_PAYMENTS_PROVIDER'):
        configuration(SimpleNamespace(environment='staging'))


@pytest.fixture
def fakepay(monkeypatch, tmp_path):
    monkeypatch.setitem(gateway.GATEWAYS, 'FAKEPAY', lambda config: FakePay())
    monkeypatch.setenv('SENDOH_PAYMENTS_PROVIDER', 'fakepay')
    monkeypatch.setenv('SENDOH_MESOMB_MODE', 'sandbox')
    monkeypatch.setenv('MESOMB_SANDBOX_CONFIRMED', '1')
    for key in ('APPLICATION_KEY', 'ACCESS_KEY', 'SECRET_KEY', 'WEBHOOK_SECRET'):
        monkeypatch.setenv('MESOMB_' + key, 'test-' + key)
    monkeypatch.setenv('MESOMB_TEST_PHONES', '670000000,690000000')
    from app.main import create_app
    app = create_app('sqlite:///' + str(tmp_path / 'fakepay.db'))
    Base.metadata.create_all(app.state.engine)
    with app.state.sessions() as db:
        db.add_all([User(display_name=n, username=n, token_hash=hashlib.sha256(n.encode()).hexdigest())
                    for n in ('alice', 'bob', 'eve')])
        db.commit()
    return TestClient(app)


def test_a_contribution_runs_end_to_end_on_another_provider(fakepay):
    assert isinstance(fakepay.app.state.mesomb_client, FakePay)
    c, _ = setup(fakepay)
    r = create(fakepay, c)
    assert r.status_code == 201, r.text
    assert r.json()['provider'] == 'FAKEPAY'
    due(fakepay, r.json()['id'])
    paid = result(fakepay, r.json()['id'])
    assert paid['status'] == 'SUCCEEDED'
    assert paid['accounting']['verified'] is True
    with fakepay.app.state.sessions() as db:
        assert db.get(ProviderPayment, r.json()['id']).provider == 'FAKEPAY'
