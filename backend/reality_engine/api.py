"""Versioned API over the deterministic engine with database persistence,
command log audit trails, user authentication, snapshotting, and world sharing.
Supports SQLite and PostgreSQL.
"""
import os
import uuid
import json
import hashlib
import secrets
import logging
from datetime import date, datetime, timedelta, timezone
from typing import Literal, Optional, List, Union
from fastapi import FastAPI, HTTPException, Query, Header, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from . import engine as E
from . import db as DB
from . import ai_advisor

logger = logging.getLogger(__name__)

MAX_WORLDS, MAX_DAYS_PER_CALL, MAX_WORLD_AGE = 200, 3650, 36500  # resource-exhaustion limits
SESSION_TTL_DAYS = 7

# Initialize database tables on startup
DB.init_db()

app = FastAPI(title='Reality Engine API', version='0.3.0')

_DEFAULT_CORS_ORIGINS = [
    'https://tejapriyan.github.io',
    'http://localhost:3000',
    'http://localhost:8000',
    'http://127.0.0.1:8000',
    'http://localhost:5173',
    'http://127.0.0.1:5173',
]
_env_origins = os.getenv('ALLOWED_ORIGINS', '').strip()
ALLOWED_ORIGINS = (
    [o.strip() for o in _env_origins.split(',') if o.strip()]
    if _env_origins
    else _DEFAULT_CORS_ORIGINS
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=['GET', 'POST', 'OPTIONS'],
    allow_headers=['Authorization', 'Content-Type'],
)

WORLDS: dict = {}

# --- Pydantic Schemas ---

class SyncCommand(BaseModel):
    model_config = ConfigDict(extra='forbid')
    d: int = Field(ge=0, le=MAX_WORLD_AGE)
    type: Literal['SET_TAX', 'SET_SVC', 'BUILD', 'DISASTER']
    v: Optional[Union[int, float]] = None
    k: Optional[Union[int, str]] = None
    t: Optional[Literal['R', 'C', 'I', 'E', 'P', 'T', 'S', 'X']] = None

class CreateWorld(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=40)
    seed: int = Field(ge=0, le=4294967295)
    day: Optional[int] = Field(default=None, ge=0, le=MAX_WORLD_AGE)
    cmds: Optional[List[SyncCommand]] = Field(default=None, max_length=5000)
    grid: Optional[List[str]] = Field(default=None, min_length=E.N, max_length=E.N)

    @field_validator('grid')
    @classmethod
    def validate_grid_cells(cls, value: Optional[List[str]]) -> Optional[List[str]]:
        if value is not None:
            allowed = {'', *E.B.keys()}
            for cell in value:
                if cell not in allowed:
                    raise ValueError(f'Invalid grid cell value: {cell}')
        return value

class Simulate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    days: int = Field(ge=1, le=MAX_DAYS_PER_CALL)

class Command(BaseModel):
    model_config = ConfigDict(extra='forbid')
    type: Literal['SET_TAX', 'SET_SVC', 'BUILD', 'DISASTER']
    v: Optional[Union[int, float]] = None
    k: Optional[Union[int, str]] = None
    t: Optional[Literal['R', 'C', 'I', 'E', 'P', 'T', 'S', 'X']] = None

class AdvisorRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    goal: Optional[str] = None

class DisasterRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    type: Literal['HEATWAVE', 'GRIDLOCK']
    days: int = Field(ge=1, le=120)

class UserRegister(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=100)

class UserLogin(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=6, max_length=100)

class CreateSnapshot(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=60)

class CloneWorld(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: Optional[str] = Field(default=None, max_length=40)

# --- Helpers ---

def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode('utf-8')).hexdigest()

def _as_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)

def _extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != 'bearer':
        return None
    token = parts[1].strip()
    return token or None

def _create_session(db: Session, user_id: str) -> str:
    token = secrets.token_hex(24)
    now = DB.utcnow()
    sess = DB.SessionRecord(
        token_hash=_hash_token(token),
        user_id=user_id,
        created_at=now,
        expires_at=now + timedelta(days=SESSION_TTL_DAYS),
    )
    db.add(sess)
    db.commit()
    return token

def get_current_user_id(
    authorization: Optional[str] = Header(None),
    db: Session = Depends(DB.get_db),
) -> Optional[str]:
    token = _extract_bearer_token(authorization)
    if not token:
        return None
    sess = db.query(DB.SessionRecord).filter_by(token_hash=_hash_token(token)).first()
    if not sess:
        return None
    if _as_utc(sess.expires_at) <= DB.utcnow():
        db.delete(sess)
        db.commit()
        return None
    return sess.user_id

def require_user_id(user_id: Optional[str] = Depends(get_current_user_id)) -> str:
    if not user_id:
        raise HTTPException(401, 'Not authenticated')
    return user_id

def db_save_world(
    db: Session,
    w: dict,
    user_id: Optional[str] = None,
    record: Optional[DB.WorldRecord] = None,
    commit: bool = True,
) -> DB.WorldRecord:
    try:
        if record is None:
            record = db.query(DB.WorldRecord).filter_by(id=w['id']).first()
        payload = json.dumps(w)
        if record is None:
            record = DB.WorldRecord(
                id=w['id'],
                user_id=user_id,
                name=w['name'],
                seed=w['seed'],
                day=w['day'],
                is_public=False,
                checkpoint_json=payload,
            )
            db.add(record)
        else:
            record.name = w['name']
            record.day = w['day']
            record.checkpoint_json = payload
        if commit:
            db.commit()
        return record
    except Exception:
        db.rollback()
        logger.exception('Failed to persist world %s', w.get('id'))
        raise

def db_log_command(db: Session, wid: str, day: int, seq: int, payload: dict, commit: bool = True):
    try:
        cmd_rec = DB.CommandRecord(
            world_id=wid,
            day=day,
            seq=seq,
            payload_json=json.dumps(payload),
        )
        db.add(cmd_rec)
        if commit:
            db.commit()
    except Exception:
        db.rollback()
        logger.exception('Failed to persist command for world %s', wid)
        raise

def load_world_record(db: Session, wid: str) -> tuple[DB.WorldRecord, dict]:
    record = db.query(DB.WorldRecord).filter_by(id=wid).first()
    if not record:
        raise HTTPException(404, 'World not found')
    w = json.loads(record.checkpoint_json)
    WORLDS[wid] = w
    return record, w

def authorize_world(
    record: DB.WorldRecord,
    user_id: Optional[str],
    *,
    allow_public_read: bool = False,
    require_auth: bool = True,
):
    is_owner = user_id is not None and record.user_id is not None and record.user_id == user_id
    if allow_public_read and record.is_public:
        if require_auth and not user_id:
            raise HTTPException(401, 'Not authenticated')
        return
    if not user_id:
        raise HTTPException(401, 'Not authenticated')
    if not is_owner:
        raise HTTPException(403, 'Not authorized to access this world')

def view(w: dict):
    return dict(
        id=w['id'], name=w['name'], seed=w['seed'], day=w['day'],
        date=(date(2026, 1, 1) + timedelta(days=w['day'])).isoformat(),
        sig=E.sig(w), policy=dict(tax=w['tax'], svc=w['svc']),
        treasury=w['treasury'], metrics=w['m'], grid=w['grid'],
        disaster=w.get('disaster'), events=w['ev'][-20:]
    )

# --- Auth Routes ---

@app.post('/api/v1/auth/register', status_code=201)
def register(b: UserRegister, db: Session = Depends(DB.get_db)):
    existing = db.query(DB.User).filter_by(username=b.username).first()
    if existing:
        raise HTTPException(400, 'Username already exists')
    uid = uuid.uuid4().hex
    pwd_hash, salt = DB.hash_password(b.password)
    user = DB.User(id=uid, username=b.username, password_hash=pwd_hash, salt=salt)
    db.add(user)
    try:
        db.flush()
        token = _create_session(db, uid)
    except IntegrityError:
        db.rollback()
        raise HTTPException(400, 'Username already exists')
    return {'status': 'ok', 'user_id': uid, 'username': b.username, 'token': token}

@app.post('/api/v1/auth/login')
def login(b: UserLogin, db: Session = Depends(DB.get_db)):
    user = db.query(DB.User).filter_by(username=b.username).first()
    if not user or not DB.verify_password(b.password, user.password_hash, user.salt):
        raise HTTPException(401, 'Invalid username or password')
    token = _create_session(db, user.id)
    return {'status': 'ok', 'user_id': user.id, 'username': user.username, 'token': token}

@app.post('/api/v1/auth/logout')
def logout(
    authorization: Optional[str] = Header(None),
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    token = _extract_bearer_token(authorization)
    if token:
        sess = db.query(DB.SessionRecord).filter_by(token_hash=_hash_token(token), user_id=user_id).first()
        if sess:
            db.delete(sess)
            db.commit()
    return {'status': 'ok'}

@app.get('/api/v1/auth/me')
def me(user_id: str = Depends(require_user_id), db: Session = Depends(DB.get_db)):
    user = db.query(DB.User).filter_by(id=user_id).first()
    if not user:
        raise HTTPException(404, 'User not found')
    return {'user_id': user.id, 'username': user.username}

# --- Core Simulation Routes ---

@app.get('/api/v1/health')
def health(db: Session = Depends(DB.get_db)):
    return {'status': 'ok', 'worlds': db.query(DB.WorldRecord).count()}

@app.post('/api/v1/worlds', status_code=201)
def create(
    b: CreateWorld,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    world_count = max(db.query(DB.WorldRecord).count(), len(WORLDS))
    if world_count >= MAX_WORLDS:
        raise HTTPException(429, 'World limit reached')

    wid = uuid.uuid4().hex[:12]
    w = E.new_world(b.name, b.seed, wid)
    logged_cmds: List[tuple[int, int, dict]] = []

    if b.day is not None or b.cmds is not None:
        target_day = b.day if b.day is not None else 0
        cmds_in = b.cmds or []
        prev_d = 0
        for item in cmds_in:
            if item.d < prev_d or item.d > target_day:
                raise HTTPException(422, 'Command days must be non-decreasing and within world day')
            prev_d = item.d

        idx = 0
        def apply_day_cmds():
            nonlocal idx
            while idx < len(cmds_in) and cmds_in[idx].d <= w['day']:
                cmd_dict = cmds_in[idx].model_dump(exclude={'d'}, exclude_none=True)
                err = E.cmd(w, cmd_dict, log=True)
                if err:
                    raise HTTPException(422, err)
                logged_cmds.append((w['day'], len(w['cmds']), cmd_dict))
                idx += 1

        apply_day_cmds()
        while w['day'] < target_day:
            E.step(w)
            apply_day_cmds()

    if b.grid is not None and w['grid'] != b.grid:
        raise HTTPException(422, 'Client grid does not match deterministic replay of seed and commands')

    try:
        db_save_world(db, w, user_id=user_id, commit=False)
        for cmd_day, seq, cmd_dict in logged_cmds:
            db_log_command(db, wid, cmd_day, seq, cmd_dict, commit=False)
        db.commit()
    except Exception:
        db.rollback()
        raise

    WORLDS[wid] = w
    return view(w)

@app.get('/api/v1/worlds')
def listing(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    q = db.query(DB.WorldRecord).filter(
        (DB.WorldRecord.user_id == user_id) | (DB.WorldRecord.is_public == True)
    )
    total = q.count()
    records = q.order_by(DB.WorldRecord.updated_at.desc(), DB.WorldRecord.id.asc()).offset(offset).limit(limit).all()
    return {
        'total': total,
        'items': [
            {
                'id': r.id,
                'name': r.name,
                'seed': r.seed,
                'day': r.day,
                'is_public': r.is_public,
                'is_owner': r.user_id == user_id,
            }
            for r in records
        ],
    }

@app.get('/api/v1/worlds/{wid}/state')
def state(
    wid: str,
    user_id: Optional[str] = Depends(get_current_user_id),
    db: Session = Depends(DB.get_db),
):
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id, allow_public_read=True, require_auth=False)
    return view(w)

@app.post('/api/v1/worlds/{wid}/simulate')
def simulate(
    wid: str,
    b: Simulate,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id)
    if w['day'] + b.days > MAX_WORLD_AGE:
        raise HTTPException(422, f'World age limit is {MAX_WORLD_AGE} days')
    for _ in range(b.days):
        E.step(w)
    db_save_world(db, w, record=record)
    WORLDS[wid] = w
    return view(w)

@app.post('/api/v1/worlds/{wid}/commands')
def command(
    wid: str,
    b: Command,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id)
    cmd_dict = b.model_dump(exclude_none=True)
    err = E.cmd(w, cmd_dict)
    if err:
        raise HTTPException(422, err)
    seq = len(w['cmds'])
    try:
        db_log_command(db, wid, w['day'], seq, cmd_dict, commit=False)
        db_save_world(db, w, record=record, commit=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    WORLDS[wid] = w
    return view(w)

@app.get('/api/v1/worlds/{wid}/events')
def events(
    wid: str,
    user_id: Optional[str] = Depends(get_current_user_id),
    db: Session = Depends(DB.get_db),
):
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id, allow_public_read=True, require_auth=False)
    return {'events': w['ev'], 'commands': w['cmds']}

@app.post('/api/v1/worlds/{wid}/replay')
def replay(
    wid: str,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id, allow_public_read=True, require_auth=True)
    verified = E.replay(w)
    return {'verified': verified, 'sig': E.sig(w), 'commands': len(w['cmds'])}

# --- Snapshots, Sharing & Cloning ---

@app.post('/api/v1/worlds/{wid}/snapshots', status_code=201)
def create_snapshot(
    wid: str,
    b: CreateSnapshot,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id)
    sid = uuid.uuid4().hex[:12]
    snap = DB.SnapshotRecord(
        id=sid,
        world_id=wid,
        day=w['day'],
        name=b.name,
        state_json=json.dumps(w),
    )
    db.add(snap)
    db.commit()
    return {'status': 'ok', 'snapshot_id': sid, 'name': b.name, 'day': w['day']}

@app.get('/api/v1/worlds/{wid}/snapshots')
def list_snapshots(
    wid: str,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    record, _ = load_world_record(db, wid)
    authorize_world(record, user_id)
    snaps = db.query(DB.SnapshotRecord).filter_by(world_id=wid).order_by(DB.SnapshotRecord.created_at.desc()).all()
    res = [{'id': s.id, 'name': s.name, 'day': s.day, 'created_at': s.created_at.isoformat()} for s in snaps]
    return {'world_id': wid, 'snapshots': res}

@app.post('/api/v1/worlds/{wid}/snapshots/{sid}/restore')
def restore_snapshot(
    wid: str,
    sid: str,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    record, _ = load_world_record(db, wid)
    authorize_world(record, user_id)
    snap = db.query(DB.SnapshotRecord).filter_by(world_id=wid, id=sid).first()
    if not snap:
        raise HTTPException(404, 'Snapshot not found')
    restored = json.loads(snap.state_json)
    restored_day = restored['day']
    restored_cmd_count = len(restored.get('cmds', []))
    try:
        db.query(DB.CommandRecord).filter(
            DB.CommandRecord.world_id == wid,
            (DB.CommandRecord.day > restored_day) | (DB.CommandRecord.seq > restored_cmd_count),
        ).delete(synchronize_session=False)
        db_save_world(db, restored, record=record, commit=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    WORLDS[wid] = restored
    return view(restored)

@app.post('/api/v1/worlds/{wid}/share')
def share(
    wid: str,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    record, _ = load_world_record(db, wid)
    authorize_world(record, user_id)
    record.is_public = True
    db.commit()
    return {'world_id': wid, 'is_public': True, 'share_url': f'/api/v1/worlds/{wid}/state'}

@app.post('/api/v1/worlds/{wid}/clone', status_code=201)
def clone(
    wid: str,
    b: Optional[CloneWorld] = None,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    world_count = max(db.query(DB.WorldRecord).count(), len(WORLDS))
    if world_count >= MAX_WORLDS:
        raise HTTPException(429, 'World limit reached')
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id, allow_public_read=True, require_auth=True)
    new_wid = uuid.uuid4().hex[:12]
    new_name = (b.name if b and b.name else f"{w['name']} (Fork)")[:40]
    cloned_w = json.loads(json.dumps(w))
    cloned_w['id'] = new_wid
    cloned_w['name'] = new_name

    src_cmds = db.query(DB.CommandRecord).filter_by(world_id=wid).order_by(DB.CommandRecord.seq).all()
    try:
        db_save_world(db, cloned_w, user_id=user_id, commit=False)
        for cmd_rec in src_cmds:
            db.add(DB.CommandRecord(
                world_id=new_wid,
                day=cmd_rec.day,
                seq=cmd_rec.seq,
                payload_json=cmd_rec.payload_json,
            ))
        db.commit()
    except Exception:
        db.rollback()
        raise
    WORLDS[new_wid] = cloned_w
    return view(cloned_w)

@app.get('/api/v1/worlds/{wid}/reconstitute')
def reconstitute(
    wid: str,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    """Rebuilds the entire world from seed + database command_log, verifying pure determinism."""
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id, allow_public_read=True, require_auth=True)
    cmds_db = db.query(DB.CommandRecord).filter_by(world_id=wid).order_by(DB.CommandRecord.seq).all()

    r = E.new_world(w['name'], w['seed'])
    cmd_list = [json.loads(c.payload_json) for c in cmds_db]
    curr_day = w['day']

    # Step and apply commands
    i = 0
    while r['day'] < curr_day:
        while i < len(cmd_list) and cmds_db[i].day <= r['day']:
            E.cmd(r, cmd_list[i], log=False)
            i += 1
        E.step(r)
    while i < len(cmd_list):
        E.cmd(r, cmd_list[i], log=False)
        i += 1

    identical = E.sig(r) == E.sig(w)
    return {
        'world_id': wid,
        'commands_replayed': len(cmd_list),
        'database_verified': identical,
        'current_sig': E.sig(w),
        'reconstituted_sig': E.sig(r),
    }

# --- AI Economic Advisor & Disaster Simulation ---

@app.post('/api/v1/worlds/{wid}/ai-advisor')
def get_ai_advisor(
    wid: str,
    b: Optional[AdvisorRequest] = None,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id)
    return ai_advisor.diagnose_economy(w, goal=b.goal if b else None)

@app.post('/api/v1/worlds/{wid}/ai-apply')
def apply_ai_plan(
    wid: str,
    b: Optional[AdvisorRequest] = None,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id)
    advice = ai_advisor.diagnose_economy(w, goal=b.goal if b else None)
    applied = []
    try:
        for c in advice['proposed_plan']['commands']:
            err = E.cmd(w, c)
            if not err:
                seq = len(w['cmds'])
                db_log_command(db, wid, w['day'], seq, c, commit=False)
                applied.append(c)
        db_save_world(db, w, record=record, commit=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    WORLDS[wid] = w
    return {
        'status': 'plan_applied',
        'commands_applied': applied,
        'world': view(w),
    }

@app.post('/api/v1/worlds/{wid}/disaster')
def trigger_disaster(
    wid: str,
    b: DisasterRequest,
    user_id: str = Depends(require_user_id),
    db: Session = Depends(DB.get_db),
):
    record, w = load_world_record(db, wid)
    authorize_world(record, user_id)
    cmd_dict = {'type': 'DISASTER', 'k': b.type, 'v': b.days}
    err = E.cmd(w, cmd_dict)
    if err:
        raise HTTPException(422, err)
    seq = len(w['cmds'])
    try:
        db_log_command(db, wid, w['day'], seq, cmd_dict, commit=False)
        db_save_world(db, w, record=record, commit=False)
        db.commit()
    except Exception:
        db.rollback()
        raise
    WORLDS[wid] = w
    return {
        'status': 'crisis_declared',
        'disaster': w.get('disaster'),
        'events': w['ev'][-5:],
    }
