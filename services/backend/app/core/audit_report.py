"""Read the audit log. Prints ids, actions and amounts, never phone numbers.

On Render (Shell):
  python -m app.core.audit_report 24                 everything in the last 24 hours
  python -m app.core.audit_report 24 LIMIT_REACHED   one kind of action
  python -m app.core.audit_report 168 @username      one person, last 7 days
"""
import json
import sys
import time

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import load_settings
from app.core.models import AuditEvent, User


def report(db, since, action=None, user_id=None, limit=500):
    query = select(AuditEvent).where(AuditEvent.at >= since)
    if action:
        query = query.where(AuditEvent.action == action)
    if user_id:
        query = query.where(AuditEvent.actor_id == user_id)
    rows = db.scalars(query.order_by(AuditEvent.at.desc()).limit(limit)).all()
    return [dict(at=time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime(e.at)) + 'Z', action=e.action,
                 actor=e.actor_id, subject=e.subject_id, amount=e.amount, detail=e.detail)
            for e in rows]


if __name__ == '__main__':
    hours = float(sys.argv[1]) if len(sys.argv) > 1 else 24
    target = sys.argv[2] if len(sys.argv) > 2 else None
    engine = create_engine(load_settings().database_url)
    with Session(engine) as db:
        user_id = action = None
        if target and target.startswith('@'):
            user_id = db.scalar(select(User.id).where(User.username == target[1:].lower()))
            if user_id is None:
                sys.exit('No such username.')
        elif target:
            action = target.upper()
        print(json.dumps(report(db, int(time.time() - hours * 3600), action, user_id), indent=2))
