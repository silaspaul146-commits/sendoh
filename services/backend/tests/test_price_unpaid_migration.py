import hashlib
import json
from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text, inspect


def test_only_unpaid_open_collections_move_to_pricing(tmp_path, monkeypatch):
    url = f'sqlite:///{tmp_path}/price.db'
    monkeypatch.setenv('DATABASE_URL', url)
    config = Config(str(Path(__file__).parents[1] / 'alembic.ini'))
    command.upgrade(config, 'd1e4a7c20022')
    engine = create_engine(url)
    with engine.begin() as db:
        db.execute(text('INSERT INTO users (id,display_name,token_hash) VALUES (:id,:n,:h)'),
                   {'id': 'u', 'n': 'Org', 'h': hashlib.sha256(b'u').hexdigest()})
        for cid, status in (('open', 'ACTIVE'), ('paid', 'ACTIVE'), ('closed', 'CLOSED')):
            db.execute(text("INSERT INTO collections (id,organizer_id,public_token,name,description,currency,mode,status,created_at,round,members_see_status) "
                            "VALUES (:id,'u',:id,'C','','XAF','ANY_AMOUNT',:s,'2026-12-01',1,0)"), {'id': cid, 's': status})
        cols = [c for c in inspect(db).get_columns('provider_payments') if not c['nullable'] and c.get('default') is None and not c.get('server_default')]
        values = {c['name']: (1 if 'INT' in str(c['type']).upper() else 'x') for c in cols}
        values.update(id='p1', collection_id='paid', method='MTN', mode='SANDBOX', status='SUCCEEDED')
        db.execute(text(f"INSERT INTO provider_payments ({','.join(values)}) VALUES ({','.join(':'+k for k in values)})"), values)
    command.upgrade(config, 'head')
    with engine.connect() as db:
        rows = dict(db.execute(text('SELECT id, pricing FROM collections')).all())
    assert json.loads(rows['open'])['version'] == '2026-12-v1'
    assert rows['paid'] is None and rows['closed'] is None
    engine.dispose()
