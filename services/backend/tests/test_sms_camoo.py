"""Real SMS through Camoo: what is sent, what counts as accepted, limits and delivery reports."""
from dataclasses import replace
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import load_settings
from app.core.models import Base, SmsSend
from app.identity.otp import deliver_otp
from app.identity import sms


@pytest.fixture
def camoo(monkeypatch):
    monkeypatch.setenv('SENDOH_SMS_API_KEY', 'test-key')
    monkeypatch.setenv('SENDOH_SMS_API_SECRET', 'test-secret')
    return replace(load_settings('sqlite://'), otp_provider='camoo')


@pytest.fixture
def db():
    engine = create_engine('sqlite://', connect_args={'check_same_thread': False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(engine, expire_on_commit=False)
    with sessions() as session:
        yield session


def provider(monkeypatch, status=0, message_id='85071351'):
    sent = []

    def post(url, **kwargs):
        sent.append((url, kwargs))
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: {
            '_message': 'success',
            'sms': {'message-count': 1, 'code': 200,
                    'messages': [{'status': status, 'message-id': message_id, 'to': '237670123456'}]}})
    monkeypatch.setattr('app.identity.otp.httpx.post', post)
    return sent


def test_camoo_sends_one_short_bilingual_message_as_sendoh(camoo, monkeypatch):
    sent = provider(monkeypatch)
    receipt = {}
    assert deliver_otp(camoo, '+237670123456', 'aaaa-bbbb', '482913', receipt=receipt) == 'sms'
    url, call = sent[0]
    assert url == 'https://api.camoo.cm/v1/sms.json'
    assert call['headers']['X-Api-Key'] == 'test-key'
    assert call['headers']['X-Api-Secret'] == 'test-secret'
    body = call['data']
    assert body['from'] == 'Sendoh' and body['to'] == '237670123456'
    assert body['route'] == 'premium' and body['datacoding'] == 'plain'
    assert '482913' in body['message'] and len(body['message']) <= 160
    assert body['message'].isascii()
    assert body['reference'] == 'aaaabbbb'
    assert receipt['provider_id'] == '85071351'


def test_camoo_refusal_is_not_treated_as_sent(camoo, monkeypatch):
    provider(monkeypatch, status=2)
    with pytest.raises(RuntimeError):
        deliver_otp(camoo, '+237670123456', 'c', '482913')


def test_camoo_needs_its_keys(monkeypatch):
    monkeypatch.setenv('OTP_PROVIDER', 'camoo')
    monkeypatch.delenv('SENDOH_SMS_API_KEY', raising=False)
    monkeypatch.delenv('SENDOH_SMS_API_SECRET', raising=False)
    with pytest.raises(RuntimeError, match='Missing Camoo configuration'):
        load_settings('sqlite://')


def test_production_refuses_codes_that_never_leave_the_server(monkeypatch):
    monkeypatch.setenv('SENDOH_ENV', 'production')
    monkeypatch.setenv('OTP_PROVIDER', 'log')
    monkeypatch.setenv('PUBLIC_WEB_URL', 'https://sendoh.vercel.app')
    with pytest.raises(RuntimeError, match='real SMS provider'):
        load_settings('postgresql://u:p@h/d')


def test_each_number_has_a_daily_allowance(camoo, db, monkeypatch):
    provider(monkeypatch)
    monkeypatch.setenv('SENDOH_SMS_PER_NUMBER_DAILY', '3')
    for i in range(3):
        assert sms.send_code(db, camoo, '+237670123456', f'c{i}', '111111', 'SIGN_IN') == 'sms'
    with pytest.raises(sms.SmsLimit, match='today'):
        sms.send_code(db, camoo, '+237670123456', 'c4', '111111', 'SIGN_IN')
    # Another number is unaffected.
    assert sms.send_code(db, camoo, '+237699876512', 'c5', '111111', 'SIGN_IN') == 'sms'
    assert db.query(SmsSend).count() == 4


def test_the_service_pauses_codes_at_its_hourly_ceiling(camoo, db, monkeypatch):
    provider(monkeypatch)
    monkeypatch.setenv('SENDOH_SMS_HOURLY_LIMIT', '2')
    sms.send_code(db, camoo, '+237670000001', 'a', '1', 'SIGN_IN')
    sms.send_code(db, camoo, '+237670000002', 'b', '1', 'SIGN_IN')
    with pytest.raises(sms.SmsLimit, match='right now'):
        sms.send_code(db, camoo, '+237670000003', 'c', '1', 'SIGN_IN')


def test_codes_that_never_leave_the_server_are_not_counted(db, tmp_path, monkeypatch):
    monkeypatch.setenv('SENDOH_DEV_OTP_DIR', str(tmp_path))
    log = replace(load_settings('sqlite://'), otp_provider='local')
    assert sms.send_code(db, log, '+237670123456', '11111111-2222-3333-4444-555555555555',
                         '1', 'SIGN_IN') == 'local-development'
    assert db.query(SmsSend).count() == 0


def test_delivery_reports_update_the_send_and_need_the_secret(camoo, db, monkeypatch):
    provider(monkeypatch, message_id='m1')
    sms.send_code(db, camoo, '+237670123456', 'c', '1', 'SIGN_IN')
    monkeypatch.setenv('SENDOH_SMS_REPORT_TOKEN', 'right-token')

    def database():
        yield db
    app = FastAPI()
    app.include_router(sms.router(database))
    client = TestClient(app)
    path = '/api/v1/sms/reports/camoo'
    assert client.get(path, params=dict(token='wrong', id='m1', status='delivered')).status_code == 404
    assert db.query(SmsSend).one().status == 'SENT'
    assert client.get(path, params=dict(token='right-token', id='m1', status='delivered')).status_code == 200
    db.expire_all()
    assert db.query(SmsSend).one().status == 'DELIVERED'
    # A late "sent" never undoes "delivered".
    client.get(path, params=dict(token='right-token', id='m1', status='sent'))
    db.expire_all()
    assert db.query(SmsSend).one().status == 'DELIVERED'
    report = sms.summary(db, 0)
    assert report['total'] == 1 and report['delivered_rate'] == 1.0
