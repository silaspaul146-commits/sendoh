"""The shared link says how many members paid: counts only, live."""
from test_mesomb_lifecycle import client, setup, create, due, result  # noqa: F401
from test_person_execution import Provider


def test_public_link_counts_who_paid(client):
    client.app.state.mesomb_client = Provider()
    c, token = setup(client)
    page = client.get(f'/api/v1/public/collections/{token}').json()
    assert (page['totals']['members'], page['totals']['members_paid']) == (1, 0)
    pid = create(client, c).json()['id']
    due(client, pid)
    assert result(client, pid)['status'] == 'SUCCEEDED'
    page = client.get(f'/api/v1/public/collections/{token}').json()
    assert (page['totals']['members'], page['totals']['members_paid']) == (1, 1)
    assert 'participants' not in page and 'bob' not in str(page).lower()
