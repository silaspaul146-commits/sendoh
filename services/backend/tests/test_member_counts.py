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


def test_counts_match_each_members_own_state(client):
    """The grouped count agrees with member_position for every member."""
    from app.collections.contribution_state import member_counts, member_position
    from app.core.models import Collection, Participant
    from sqlalchemy import select
    client.app.state.mesomb_client = Provider()
    c, token = setup(client)
    pid = create(client, c).json()['id']
    with client.app.state.sessions() as db:
        col = db.get(Collection, c['id'])
        joined = db.scalars(select(Participant).where(Participant.collection_id == col.id,
                                                      Participant.invitation_state == 'ACCEPTED')).all()
        slow = sum(member_position(db, p, 'ACCEPTED')['state'] in ('FULFILLED', 'CONTRIBUTED') for p in joined)
        assert member_counts(db, col) == dict(members=len(joined), members_paid=slow) == dict(members=1, members_paid=0)
    due(client, pid)
    assert result(client, pid)['status'] == 'SUCCEEDED'
    with client.app.state.sessions() as db:
        assert member_counts(db, db.get(Collection, c['id'])) == dict(members=1, members_paid=1)
