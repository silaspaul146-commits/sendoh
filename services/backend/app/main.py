import hashlib, logging, os, traceback, uuid, time
from fastapi import FastAPI, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import create_engine, select, text, event
from sqlalchemy.orm import sessionmaker
from app.payments.payout_probe import router as payout_probe_router
from app.payments.pricing_api import router as pricing_router
from app.core.models import User, Collection, Activity, AuthSession
from app.identity.auth import router, profile
from app.core.schemas import CollectionInput
from app.collections.service import create_collection, serialize, Conflict
from app.core.config import load_settings
from app.core.request_limits import RequestSizeLimit
from app.collections.invitations import router as invitation_router
from app.notifications.inbox import router as notification_router
from app.collections.collection_reminders import router as collection_reminders_router
from app.collections.settlement import router as settlement_router
from app.payments.near import router as near_router
from app.collections.home import router as home_router
from app.identity.account import router as account_router
from app.identity.devices import router as devices_router
from app.admin.dashboard import router as admin_router
from app.identity.money_numbers import router as money_numbers_router
from app.identity.sms import router as sms_router
from app.notifications.push import configured_sender, lifespan_for
from app.admin.alerts import lifespan_with_alerts
from app.payments.simulator import router as payment_router, enabled as test_payments_enabled
from app.identity.people import router as people_router
from app.payments.receiving import router as receiving_router
from app.payments.person_orders import router as person_orders_router
from app.payments.person_execution import router as person_execution_router
from app.payments.mesomb_payments import configuration, router as mesomb_router, lifespan_with_payments
from app.payments.gateway import build as build_gateway



class ClearActivity(BaseModel):
    model_config = ConfigDict(extra='forbid')
    id: str | None = Field(default=None, max_length=36)


def create_app(database_url=None):
    settings = load_settings(database_url)
    url = settings.database_url
    engine = create_engine(
        url,
        connect_args={'check_same_thread': False} if url.startswith('sqlite') else {},
        pool_pre_ping=not url.startswith('sqlite'),
    )
    if url.startswith('sqlite'):
        @event.listens_for(engine, 'connect')
        def foreign_keys(connection, _): connection.execute('PRAGMA foreign_keys=ON')
    sessions = sessionmaker(engine, expire_on_commit=False)
    sender = configured_sender()
    mesomb_config = configuration(settings)
    # The interactive API map is for development only: no free map for attackers.
    hidden = settings.environment != 'development'
    app = FastAPI(title='Sendoh API', version='0.6.0',
        **(dict(docs_url=None, redoc_url=None, openapi_url=None) if hidden else {}),
        lifespan=lifespan_with_alerts(lifespan_with_payments(
            lifespan_for(sessions, sender, settings.environment), sessions, mesomb_config), sessions))
    # The payment provider's adapter (a PaymentGateway); tests swap in fakes here.
    app.state.mesomb_client = build_gateway(mesomb_config)
    app.state.mesomb_config = mesomb_config
    app.state.sessions = sessions
    app.add_middleware(RequestSizeLimit)
    app.state.engine = engine
    app.state.settings = settings
    web_url = settings.public_web_url
    bearer = HTTPBearer(auto_error=False)

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_credentials=False,
            allow_methods=['GET', 'POST'],
            allow_headers=['Authorization', 'Content-Type', 'Idempotency-Key'],
        )
    if settings.allowed_hosts:
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))

    def database():
        with sessions() as db:
            yield db

    def actor(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db=Depends(database)):
        if not credentials: raise HTTPException(401, 'Please sign in to continue.')
        digest = hashlib.sha256(credentials.credentials.encode()).hexdigest()
        # Legacy developer tokens must never authenticate a cloud deployment.
        user = db.scalar(select(User).where(User.token_hash == digest)) if settings.environment == 'development' else None
        if not user:
            session = db.get(AuthSession, digest)
            if session and session.expires_at > int(time.time()):
                user = db.get(User, session.user_id)
        if not user: raise HTTPException(401, 'For your security, please sign in again.')
        return user

    @app.middleware('http')
    async def request_id(request: Request, call_next):
        request.state.request_id = str(uuid.uuid4())
        started = time.monotonic()
        try:
            response = await call_next(request)
        except Exception as exc:
            # An unexpected failure: the person gets the usual error shape with an ID
            # support can find in the logs. The log names the error's type and where
            # it happened, never its message (database errors can quote phone numbers).
            frame = traceback.extract_tb(exc.__traceback__)[-1] if exc.__traceback__ else None
            where = f'{os.path.basename(frame.filename)}:{frame.lineno}' if frame else '?'
            route = getattr(request.scope.get('route'), 'path', 'unmatched')
            logging.getLogger('sendoh.api').error(
                'UNHANDLED request_id=%s %s %s error=%s at=%s ms=%d', request.state.request_id,
                request.method, route, type(exc).__name__, where, (time.monotonic() - started) * 1000)
            return JSONResponse(status_code=500, headers={'X-Request-ID': request.state.request_id},
                content={'error': {'code': 'SERVER_ERROR', 'request_id': request.state.request_id,
                         'message': 'Something went wrong on our side. Please try again.'}})
        response.headers['X-Request-ID'] = request.state.request_id
        if request.method == 'POST' and response.status_code < 400:
            wake = getattr(app.state, 'push_wake', None)
            if wake is not None:
                wake.set()
        if request.url.path.startswith('/api/v1/') and not request.url.path.startswith('/api/v1/public/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return JSONResponse(status_code=exc.status_code, content={'error': {
            'code': {401:'AUTHENTICATION_REQUIRED',404:'NOT_FOUND',409:'CONFLICT'}.get(exc.status_code,'REQUEST_ERROR'),
            'message': str(exc.detail), 'request_id': request.state.request_id}})

    @app.exception_handler(RequestValidationError)
    async def validation_error(request, exc):
        return JSONResponse(status_code=422, content={'error': {'code': 'VALIDATION_ERROR', 'message': 'Some details need a second look.', 'fields': [{'path': '.'.join(map(str,e['loc'])), 'message': e['msg']} for e in exc.errors()], 'request_id': request.state.request_id}})

    @app.get('/health')
    def health(db=Depends(database)):
        db.execute(text('SELECT 1'))
        # Which build answered: Render sets RENDER_GIT_COMMIT on every deploy.
        commit = (os.getenv('RENDER_GIT_COMMIT') or os.getenv('SENDOH_COMMIT') or '')[:12] or None
        return {'status': 'ok', 'stage': settings.environment, 'version': '0.6.0', 'commit': commit,
                'push_configured': sender is not None,
                'otp_provider': settings.otp_provider, 'payments_enabled': bool(mesomb_config and mesomb_config.mode == 'LIVE'), 'payments_mode': mesomb_config.mode if mesomb_config else 'OFF', 'mesomb_sandbox_enabled': bool(mesomb_config and mesomb_config.mode == 'SANDBOX'), 'test_payments_enabled': test_payments_enabled(settings)}

    @app.get('/')
    def root():
        return {
            'service': 'Sendoh API',
            'status': 'ok',
            'health': '/health',
            'documentation': '/docs',
        }

    @app.get('/api/v1/me')
    def me(user=Depends(actor)): return profile(user, settings.environment)

    @app.post('/api/v1/collections', status_code=201)
    def create(data: CollectionInput, idempotency_key: str = Header(min_length=8,max_length=120), user=Depends(actor), db=Depends(database)):
        if not user.display_name or not user.username: raise HTTPException(409, 'Complete your name and username before creating a collection.')
        try: return create_collection(db, user.id, idempotency_key, data, web_url)
        except Conflict as exc: raise HTTPException(409, str(exc))

    @app.get('/api/v1/collections')
    def collections(user=Depends(actor), db=Depends(database)):
        return [serialize(db,c,web_url) for c in db.scalars(select(Collection).where(Collection.organizer_id==user.id).order_by(Collection.created_at.desc()))]

    @app.get('/api/v1/collections/{collection_id}')
    def detail(collection_id: str, user=Depends(actor), db=Depends(database)):
        c=db.scalar(select(Collection).where(Collection.id==collection_id,Collection.organizer_id==user.id))
        if not c: raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        return serialize(db,c,web_url)

    @app.get('/api/v1/public/collections/{token}')
    def public(token: str, db=Depends(database)):
        # Closed and settled stay readable so contributors can see their contribution counted.
        c=db.scalar(select(Collection).where(Collection.public_token==token,Collection.status.in_(('ACTIVE','CLOSED','SETTLED'))))
        if not c: raise HTTPException(404, 'We couldn’t find this collection. It may have been closed.')
        return serialize(db,c,web_url,public=True)

    @app.get('/api/v1/me/activity')
    def activity(user=Depends(actor), db=Depends(database)):
        rows = db.execute(select(Activity, Collection.name).join(Collection, Collection.id == Activity.collection_id)
                          .where(Activity.organizer_id == user.id, Activity.cleared_at.is_(None))
                          .order_by(Activity.created_at.desc())).all()
        return [dict(id=a.id, message=a.message, collection_name=name, created_at=a.created_at.isoformat())
                for a, name in rows]

    @app.post('/api/v1/me/activity/clear')
    def clear_activity(data: ClearActivity, user=Depends(actor), db=Depends(database)):
        """Clear one update ({"id": ...}) or all of them ({}). Records stay."""
        from sqlalchemy import update as sql_update
        query = sql_update(Activity).where(Activity.organizer_id == user.id, Activity.cleared_at.is_(None))
        if data.id is not None:
            query = query.where(Activity.id == data.id)
        result = db.execute(query.values(cleared_at=int(time.time())))
        db.commit()
        return {'cleared': result.rowcount}
    app.include_router(router(database, actor, bearer, settings, sender))
    app.include_router(invitation_router(database, actor, web_url))
    app.include_router(collection_reminders_router(database, actor))
    app.include_router(notification_router(database, actor, bearer, settings, sender is not None))
    app.include_router(payment_router(database, actor, settings))
    app.include_router(people_router(database, actor))
    app.include_router(pricing_router())
    app.include_router(receiving_router(database, actor, mesomb_config))
    app.include_router(person_orders_router(database, actor, mesomb_config))
    app.include_router(person_execution_router(database, actor, sessions, mesomb_config))
    app.include_router(mesomb_router(database, actor, sessions, mesomb_config))
    app.include_router(settlement_router(database, actor, sessions, mesomb_config))
    app.include_router(near_router(database, actor))
    app.include_router(home_router(database, actor))
    app.include_router(account_router(database, actor))
    app.include_router(devices_router(database, actor, bearer))
    app.include_router(admin_router(database, actor, bearer, lambda: dict(
        stage=settings.environment, version='0.6.0',
        commit=(os.getenv('RENDER_GIT_COMMIT') or os.getenv('SENDOH_COMMIT') or '')[:12] or None,
        push_configured=sender is not None, otp_provider=settings.otp_provider,
        payments_live=bool(mesomb_config and mesomb_config.mode == 'LIVE'),
        mesomb_connected=mesomb_config is not None)))
    app.include_router(money_numbers_router(database, actor, settings))
    app.include_router(sms_router(database))
    app.include_router(payout_probe_router(sessions, mesomb_config, settings.environment))
    return app

app = create_app()
