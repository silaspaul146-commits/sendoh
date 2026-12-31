"""An unexpected failure gives the usual error shape and an ID, and logs no personal data."""
import logging

from test_collections import client, headers  # noqa: F401


def test_unexpected_error_has_an_id_and_leaks_nothing(client, caplog, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError('phone +237670123456 failed')
    monkeypatch.setattr('app.main.serialize', broken)
    client.post('/api/v1/collections', headers=headers('alice', 'key-unhandled-1'),
                json={'name': 'Trip', 'mode': 'ANY_AMOUNT'})
    with caplog.at_level(logging.ERROR, logger='sendoh.api'):
        r = client.get('/api/v1/collections', headers=headers('alice'))
    assert r.status_code == 500
    body = r.json()['error']
    assert body['code'] == 'SERVER_ERROR' and body['request_id'] == r.headers['X-Request-ID']
    logged = caplog.text
    assert body['request_id'] in logged and 'RuntimeError' in logged
    assert '670123456' not in logged and '670123456' not in r.text
