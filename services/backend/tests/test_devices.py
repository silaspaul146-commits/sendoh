import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.models import Base, OtpChallenge, SignInDevice
from app.identity.devices import clean_name, clean_platform
from app.main import create_app

PHONE = '+237670123456'


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('SENDOH_DEV_OTP_DIR', str(tmp_path / 'codes'))
    app = create_app(f'sqlite:///{tmp_path}/devices.db')
    Base.metadata.create_all(app.state.engine)
    with TestClient(app) as c:
        c.code_dir = tmp_path / 'codes'
        c.engine = app.state.engine
        yield c
    app.state.engine.dispose()


def sign_in(client, name=None, platform='android', phone=PHONE):
    with Session(client.engine) as db:  # no 60 s wait between test sign-ins
        db.execute(update(OtpChallenge).values(sent_at=0))
        db.commit()
    data = client.post('/api/v1/auth/code', json={'phone': phone}).json()
    code = (client.code_dir / data['challenge_id']).read_text()
    body = {'phone': phone, 'challenge_id': data['challenge_id'], 'code': code}
    if name:
        body |= {'device_name': name, 'platform': platform}
    response = client.post('/api/v1/auth/verify', json=body)
    assert response.status_code == 200
    return {'Authorization': 'Bearer ' + response.json()['access_token']}, response.json()


def test_lists_phones_and_marks_this_one(client):
    a, _ = sign_in(client, 'Samsung Galaxy A15')
    b, _ = sign_in(client, 'Tecno Spark 20')
    listed = client.get('/api/v1/me/devices', headers=b).json()['devices']
    assert [d['name'] for d in listed] == ['Tecno Spark 20', 'Samsung Galaxy A15']
    assert [d['current'] for d in listed] == [True, False]
    assert listed[0]['platform'] == 'android' and listed[0]['signed_in_at']


def test_new_phone_alerts_the_phones_already_signed_in(client):
    first, _ = sign_in(client, 'Samsung Galaxy A15')
    assert not [n for n in client.get('/api/v1/me/notifications', headers=first).json()['items']
                if n['kind'] == 'NEW_SIGN_IN']
    sign_in(client, 'Tecno Spark 20')
    alerts = [n for n in client.get('/api/v1/me/notifications', headers=first).json()['items']
              if n['kind'] == 'NEW_SIGN_IN']
    assert len(alerts) == 1
    assert 'Tecno Spark 20' in alerts[0]['title'] and 'Not you?' in alerts[0]['title']


def test_first_sign_in_and_signed_out_phones_do_not_alert(client):
    first, _ = sign_in(client, 'Old phone')
    assert client.post('/api/v1/auth/logout', json={}, headers=first).status_code == 200
    second, _ = sign_in(client, 'New phone')
    items = client.get('/api/v1/me/notifications', headers=second).json()['items']
    assert not [n for n in items if n['kind'] == 'NEW_SIGN_IN']


def test_sign_out_one_phone(client):
    a, _ = sign_in(client, 'Lost phone')
    b, _ = sign_in(client, 'My phone')
    lost = [d for d in client.get('/api/v1/me/devices', headers=b).json()['devices'] if not d['current']][0]
    assert client.post(f"/api/v1/me/devices/{lost['id']}/sign-out", headers=b).json() == {'signed_out': 1}
    assert client.get('/api/v1/me', headers=a).status_code == 401
    assert client.get('/api/v1/me', headers=b).status_code == 200
    assert client.post(f"/api/v1/me/devices/{lost['id']}/sign-out", headers=b).status_code == 404
    assert [d['name'] for d in client.get('/api/v1/me/devices', headers=b).json()['devices']] == ['My phone']


def test_cannot_sign_out_this_phone_from_the_list(client):
    a, _ = sign_in(client, 'My phone')
    mine = client.get('/api/v1/me/devices', headers=a).json()['devices'][0]
    assert client.post(f"/api/v1/me/devices/{mine['id']}/sign-out", headers=a).status_code == 409


def test_cannot_sign_out_someone_elses_phone(client):
    a, _ = sign_in(client, 'Mine')
    other, _ = sign_in(client, 'Theirs', phone='+237670999888')
    theirs = client.get('/api/v1/me/devices', headers=other).json()['devices'][0]
    assert client.post(f"/api/v1/me/devices/{theirs['id']}/sign-out", headers=a).status_code == 404
    assert client.get('/api/v1/me', headers=other).status_code == 200


def test_sign_out_everywhere_else(client):
    a, tokens_a = sign_in(client, 'One')
    b, _ = sign_in(client, 'Two')
    c, _ = sign_in(client, 'Three')
    assert client.post('/api/v1/me/devices/sign-out-others', headers=c).json() == {'signed_out': 2}
    assert client.get('/api/v1/me', headers=a).status_code == 401
    assert client.get('/api/v1/me', headers=b).status_code == 401
    assert client.get('/api/v1/me', headers=c).status_code == 200
    # A signed-out phone cannot come back with its refresh token either.
    assert client.post('/api/v1/auth/refresh', json={'refresh_token': tokens_a['refresh_token']}).status_code == 401


def test_refresh_keeps_the_phone_and_updates_last_active(client):
    a, tokens = sign_in(client, 'Phone A')
    with Session(client.engine) as db:
        db.execute(update(SignInDevice).values(last_active_at=1))
        db.commit()
    refreshed = client.post('/api/v1/auth/refresh', json={'refresh_token': tokens['refresh_token']}).json()
    listed = client.get('/api/v1/me/devices',
                        headers={'Authorization': 'Bearer ' + refreshed['access_token']}).json()['devices']
    assert len(listed) == 1 and listed[0]['current'] and listed[0]['last_active_at'] > 1


def test_older_apps_without_a_name_still_sign_in(client):
    a, _ = sign_in(client)
    assert client.get('/api/v1/me/devices', headers=a).json()['devices'][0]['name'] == 'Phone'


def test_names_are_cleaned():
    assert clean_name('  <b>Pixel\n 8</b> ') == 'bPixel 8/b'
    assert clean_name('') == 'Phone'
    assert len(clean_name('x' * 200)) == 60
    assert clean_platform('Android') == 'android' and clean_platform('symbian') == 'other'


def items(client, headers):
    return client.get('/api/v1/me/notifications', headers=headers).json()


def test_clear_one_and_clear_all(client):
    first, _ = sign_in(client, 'Phone A')
    sign_in(client, 'Phone B')
    sign_in(client, 'Phone C')
    listed = items(client, first)
    assert len(listed['items']) == 2 and listed['unread_count'] == 2
    one = listed['items'][0]['id']
    assert client.post(f'/api/v1/me/notifications/{one}/clear', headers=first).json() == {'ok': True}
    listed = items(client, first)
    assert [n['id'] for n in listed['items']] != [one] and len(listed['items']) == 1
    assert listed['unread_count'] == 1
    assert client.post('/api/v1/me/notifications/clear-all', headers=first).json() == {'cleared': 1}
    assert items(client, first)['items'] == [] and items(client, first)['unread_count'] == 0


def test_cannot_clear_someone_elses(client):
    first, _ = sign_in(client, 'Phone A')
    sign_in(client, 'Phone B')
    mine = items(client, first)['items'][0]['id']
    stranger, _ = sign_in(client, 'Other', phone='+237670999888')
    assert client.post(f'/api/v1/me/notifications/{mine}/clear', headers=stranger).status_code == 404
    assert len(items(client, first)['items']) == 1


def test_sign_ins_and_sign_outs_are_audited_without_phone_numbers(client):
    from app.core.models import AuditEvent
    a, _ = sign_in(client, 'Phone A')
    b, _ = sign_in(client, 'Phone B')
    assert client.post('/api/v1/me/devices/sign-out-others', headers=b).status_code == 200
    assert client.post('/api/v1/auth/logout', json={}, headers=b).status_code == 200
    with Session(client.engine) as db:
        rows = db.query(AuditEvent).order_by(AuditEvent.at, AuditEvent.action).all()
        actions = [e.action for e in rows]
        assert actions.count('SIGN_IN') == 2
        assert 'SIGNED_OUT_OTHER_PHONES' in actions and 'SIGN_OUT' in actions
        first = [e for e in rows if e.action == 'SIGN_IN'][0]
        assert first.detail['new_account'] is True
        assert all(PHONE not in str(e.detail) and PHONE[4:] not in str(e.detail) for e in rows)
