"""Members see who has paid: names and status only, and only when the organizer allows it."""
import hashlib
from sqlalchemy.orm import Session
from app.core.models import Collection, User
from test_collections import client, headers
from test_invitations import collection, invite, respond


def members(client, c, user='bob'):
    return client.get(f"/api/v1/me/joined-collections/{c['id']}/members", headers=headers(user))


def test_new_collections_share_status_without_amounts_or_strangers(client):
    c = collection(client, mode='EXPECTED_TOTAL', expected_amount=5000,
                   participants=[{'name': 'Typed but never joined'}])
    assert c['members_see_status'] is True
    respond(client, invite(client, c).json())
    response = members(client, c)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body['members'] == [{'name': 'bob', 'status': 'NOT_YET', 'you': True}]
    text = str(body)
    assert 'Typed but never joined' not in text and '5000' not in text and '237' not in text


def test_people_outside_the_collection_get_nothing(client):
    c = collection(client)
    invite(client, c)  # bob invited, not accepted
    assert members(client, c).status_code == 404
    assert members(client, c, user='alice').status_code == 404  # the organizer uses the full view


def test_older_collections_stay_private_until_the_organizer_allows(client):
    c = collection(client)
    respond(client, invite(client, c).json())
    with Session(client.app.state.engine) as db:
        db.get(Collection, c['id']).members_see_status = False  # as migrated
        db.commit()
    assert members(client, c).status_code == 403
    path = f"/api/v1/collections/{c['id']}/members-see-status"
    assert client.post(path, headers=headers('bob'), json={'enabled': True}).status_code == 404
    on = client.post(path, headers=headers(), json={'enabled': True})
    assert on.status_code == 200 and on.json() == {'members_see_status': True}
    assert members(client, c).status_code == 200
    client.post(path, headers=headers(), json={'enabled': False})
    assert members(client, c).status_code == 403


def test_organizer_can_choose_private_at_creation(client):
    c = collection(client, members_see_status=False)
    assert c['members_see_status'] is False
