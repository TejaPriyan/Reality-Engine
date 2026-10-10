"""Versioned API over the deterministic engine with database persistence,
command log audit trails, user authentication, snapshotting, and world sharing.
Supports SQLite and PostgreSQL.
"""
import uuid
import json
import secrets
from datetime import date, timedelta
from typing import Literal, Optional, Dict, Any, List, Union
from fastapi import FastAPI, HTTPException, Query, Header, Depends
from pydantic import BaseModel, ConfigDict, Field
from . import engine as E
from . import db as DB
from . import ai_advisor

MAX_WORLDS, MAX_DAYS_PER_CALL, MAX_WORLD_AGE = 200, 3650, 36500  # resource-exhaustion limits

# Initialize database tables on startup
DB.init_db()

app = FastAPI(title='Reality Engine API', version='0.2.0')
WORLDS: dict = {}
SESSIONS: dict = {}  # token -> user_id

# --- Pydantic Schemas ---

class CreateWorld(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str = Field(min_length=1, max_length=40)
    seed: int = Field(ge=0, le=4294967295)

class Simulate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    days: int = Field(ge=1, le=MAX_DAYS_PER_CALL)

class Command(BaseModel):
    model_config = ConfigDict(extra='forbid')
    type: Literal['SET_TAX', 'SET_SVC', 'BUILD', 'DISASTER']
    v: Optional[Union[float, int]] = None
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

def get_current_user_id(authorization: Optional[str] = Header(None)) -> Optional[str]:
    if not authorization:
        return None
    token = authorization.replace('Bearer ', '').strip()
    return SESSIONS.get(token)

def db_save_world(w: dict, user_id: Optional[str] = None):
    try:
        session = DB.SessionLocal()
        record = session.query(DB.WorldRecord).filter_by(id=w['id']).first()
        if not record:
            record = DB.WorldRecord(
                id=w['id'],
                user_id=user_id,
                name=w['name'],
                seed=w['seed'],
                day=w['day'],
                is_public=False,
                checkpoint_json=json.dumps(w)
            )
            session.add(record)
        else:
            record.day = w['day']
            record.checkpoint_json = json.dumps(w)
        session.commit()
        session.close()
    except Exception:
        pass

def db_log_command(wid: str, day: int, seq: int, payload: dict):
    try:
        session = DB.SessionLocal()
        cmd_rec = DB.CommandRecord(
            world_id=wid,
            day=day,
            seq=seq,
            payload_json=json.dumps(payload)
        )
        session.add(cmd_rec)
        session.commit()
        session.close()
    except Exception:
        pass

def get(wid: str):
    w = WORLDS.get(wid)
    if w:
        return w
    # Try restoring from database
    try:
        session = DB.SessionLocal()
        record = session.query(DB.WorldRecord).filter_by(id=wid).first()
        if record:
            w = json.loads(record.checkpoint_json)
            WORLDS[wid] = w
            session.close()
            return w
        session.close()
    except Exception:
        pass
    raise HTTPException(404, 'World not found')

def view(w: dict):
    return dict(
        id=w['id'], name=w['name'], seed=w['seed'], day=w['day'],
        date=(date(2026, 1, 1) + timedelta(days=w['day'])).isoformat(),
        sig=E.sig(w), policy=dict(tax=w['tax'], svc=w['svc']),
        treasury=w['treasury'], metrics=w['m'], grid=w['grid'], events=w['ev'][-20:]
    )

# --- Auth Routes ---

@app.post('/api/v1/auth/register', status_code=201)
def register(b: UserRegister):
    session = DB.SessionLocal()
    existing = session.query(DB.User).filter_by(username=b.username).first()
    if existing:
        session.close()
        raise HTTPException(400, 'Username already exists')
    uid = uuid.uuid4().hex
    pwd_hash, salt = DB.hash_password(b.password)
    user = DB.User(id=uid, username=b.username, password_hash=pwd_hash, salt=salt)
    session.add(user)
    session.commit()
    session.close()
    token = secrets.token_hex(24)
    SESSIONS[token] = uid
    return {'status': 'ok', 'user_id': uid, 'username': b.username, 'token': token}

@app.post('/api/v1/auth/login')
def login(b: UserLogin):
    session = DB.SessionLocal()
    user = session.query(DB.User).filter_by(username=b.username).first()
    if not user or not DB.verify_password(b.password, user.password_hash, user.salt):
        session.close()
        raise HTTPException(401, 'Invalid username or password')
    token = secrets.token_hex(24)
    SESSIONS[token] = user.id
    res = {'status': 'ok', 'user_id': user.id, 'username': user.username, 'token': token}
    session.close()
    return res

@app.get('/api/v1/auth/me')
def me(user_id: Optional[str] = Depends(get_current_user_id)):
    if not user_id:
        raise HTTPException(401, 'Not authenticated')
    session = DB.SessionLocal()
    user = session.query(DB.User).filter_by(id=user_id).first()
    session.close()
    if not user:
        raise HTTPException(404, 'User not found')
    return {'user_id': user.id, 'username': user.username}

# --- Core Simulation Routes ---

@app.get('/api/v1/health')
def health():
    return {'status': 'ok', 'worlds': len(WORLDS)}

@app.post('/api/v1/worlds', status_code=201)
def create(b: CreateWorld, user_id: Optional[str] = Depends(get_current_user_id)):
    if len(WORLDS) >= MAX_WORLDS:
        raise HTTPException(429, 'World limit reached')
    wid = uuid.uuid4().hex[:12]
    w = E.new_world(b.name, b.seed, wid)
    WORLDS[wid] = w
    db_save_world(w, user_id=user_id)
    return view(w)

@app.get('/api/v1/worlds')
def listing(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
    ws = list(WORLDS.values())[offset:offset + limit]
    return {'total': len(WORLDS), 'items': [dict(id=w['id'], name=w['name'], seed=w['seed'], day=w['day']) for w in ws]}

@app.get('/api/v1/worlds/{wid}/state')
def state(wid: str):
    return view(get(wid))

@app.post('/api/v1/worlds/{wid}/simulate')
def simulate(wid: str, b: Simulate):
    w = get(wid)
    if w['day'] + b.days > MAX_WORLD_AGE:
        raise HTTPException(422, f'World age limit is {MAX_WORLD_AGE} days')
    for _ in range(b.days):
        E.step(w)
    db_save_world(w)
    return view(w)

@app.post('/api/v1/worlds/{wid}/commands')
def command(wid: str, b: Command):
    w = get(wid)
    cmd_dict = b.model_dump(exclude_none=True)
    err = E.cmd(w, cmd_dict)
    if err:
        raise HTTPException(422, err)
    # Log command persistently
    seq = len(w['cmds'])
    db_log_command(wid, w['day'], seq, cmd_dict)
    db_save_world(w)
    return view(w)

@app.get('/api/v1/worlds/{wid}/events')
def events(wid: str):
    w = get(wid)
    return {'events': w['ev'], 'commands': w['cmds']}

@app.post('/api/v1/worlds/{wid}/replay')
def replay(wid: str):
    w = get(wid)
    verified = E.replay(w)
    return {'verified': verified, 'sig': E.sig(w), 'commands': len(w['cmds'])}

# --- Snapshots, Sharing & Cloning ---

@app.post('/api/v1/worlds/{wid}/snapshots', status_code=201)
def create_snapshot(wid: str, b: CreateSnapshot):
    w = get(wid)
    sid = uuid.uuid4().hex[:12]
    session = DB.SessionLocal()
    snap = DB.SnapshotRecord(
        id=sid,
        world_id=wid,
        day=w['day'],
        name=b.name,
        state_json=json.dumps(w)
    )
    session.add(snap)
    session.commit()
    session.close()
    return {'status': 'ok', 'snapshot_id': sid, 'name': b.name, 'day': w['day']}

@app.get('/api/v1/worlds/{wid}/snapshots')
def list_snapshots(wid: str):
    get(wid)  # ensures world exists
    session = DB.SessionLocal()
    snaps = session.query(DB.SnapshotRecord).filter_by(world_id=wid).order_by(DB.SnapshotRecord.created_at.desc()).all()
    res = [{'id': s.id, 'name': s.name, 'day': s.day, 'created_at': s.created_at.isoformat()} for s in snaps]
    session.close()
    return {'world_id': wid, 'snapshots': res}

@app.post('/api/v1/worlds/{wid}/snapshots/{sid}/restore')
def restore_snapshot(wid: str, sid: str):
    get(wid)
    session = DB.SessionLocal()
    snap = session.query(DB.SnapshotRecord).filter_by(world_id=wid, id=sid).first()
    if not snap:
        session.close()
        raise HTTPException(404, 'Snapshot not found')
    restored = json.loads(snap.state_json)
    WORLDS[wid] = restored
    db_save_world(restored)
    session.close()
    return view(restored)

@app.post('/api/v1/worlds/{wid}/share')
def share(wid: str):
    w = get(wid)
    session = DB.SessionLocal()
    record = session.query(DB.WorldRecord).filter_by(id=wid).first()
    if record:
        record.is_public = True
        session.commit()
    session.close()
    return {'world_id': wid, 'is_public': True, 'share_url': f'/api/v1/worlds/{wid}/state'}

@app.post('/api/v1/worlds/{wid}/clone', status_code=201)
def clone(wid: str, b: Optional[CloneWorld] = None, user_id: Optional[str] = Depends(get_current_user_id)):
    if len(WORLDS) >= MAX_WORLDS:
        raise HTTPException(429, 'World limit reached')
    w = get(wid)
    new_wid = uuid.uuid4().hex[:12]
    new_name = (b.name if b and b.name else f"{w['name']} (Fork)")[:40]
    # Bit-for-bit clone
    cloned_w = json.loads(json.dumps(w))
    cloned_w['id'] = new_wid
    cloned_w['name'] = new_name
    WORLDS[new_wid] = cloned_w
    db_save_world(cloned_w, user_id=user_id)
    return view(cloned_w)

@app.get('/api/v1/worlds/{wid}/reconstitute')
def reconstitute(wid: str):
    """Rebuilds the entire world from seed + database command_log, verifying pure determinism."""
    w = get(wid)
    session = DB.SessionLocal()
    cmds_db = session.query(DB.CommandRecord).filter_by(world_id=wid).order_by(DB.CommandRecord.seq).all()
    session.close()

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
        'reconstituted_sig': E.sig(r)
    }

# --- AI Economic Advisor & Disaster Simulation ---

@app.post('/api/v1/worlds/{wid}/ai-advisor')
def get_ai_advisor(wid: str, b: Optional[AdvisorRequest] = None):
    w = get(wid)
    return ai_advisor.diagnose_economy(w, goal=b.goal if b else None)

@app.post('/api/v1/worlds/{wid}/ai-apply')
def apply_ai_plan(wid: str, b: Optional[AdvisorRequest] = None):
    w = get(wid)
    advice = ai_advisor.diagnose_economy(w, goal=b.goal if b else None)
    applied = []
    for c in advice['proposed_plan']['commands']:
        err = E.cmd(w, c)
        if not err:
            seq = len(w['cmds'])
            db_log_command(wid, w['day'], seq, c)
            applied.append(c)
    db_save_world(w)
    return {
        'status': 'plan_applied',
        'commands_applied': applied,
        'world': view(w)
    }

@app.post('/api/v1/worlds/{wid}/disaster')
def trigger_disaster(wid: str, b: DisasterRequest):
    w = get(wid)
    err = E.cmd(w, {'type': 'DISASTER', 'k': b.type, 'v': b.days})
    if err:
        raise HTTPException(422, err)
    seq = len(w['cmds'])
    db_log_command(wid, w['day'], seq, {'type': 'DISASTER', 'k': b.type, 'v': b.days})
    db_save_world(w)
    return {
        'status': 'crisis_declared',
        'disaster': w.get('disaster'),
        'events': w['ev'][-5:]
    }

