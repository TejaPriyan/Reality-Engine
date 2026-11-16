"""Database models and persistence layer for Reality Engine.
Supports SQLite (default) and PostgreSQL via DATABASE_URL environment variable.
Implements users, sessions, worlds, command_log, snapshots, scenarios, and cryptographic audit records.
"""
import os
import secrets
import hashlib
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import (
    create_engine, Column, Integer, String, Text, Boolean, ForeignKey,
    DateTime, Index
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship

DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///reality_engine.db')

# Connect args: check_same_thread only for sqlite
connect_args = {'check_same_thread': False} if DATABASE_URL.startswith('sqlite') else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def utcnow() -> datetime:
    return datetime.now(timezone.utc)

class User(Base):
    __tablename__ = 'users'
    id = Column(String(36), primary_key=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    password_hash = Column(String(128), nullable=False)
    salt = Column(String(64), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    worlds = relationship('WorldRecord', back_populates='owner')
    sessions = relationship('SessionRecord', back_populates='user', cascade='all, delete-orphan')

class SessionRecord(Base):
    __tablename__ = 'sessions'
    token_hash = Column(String(64), primary_key=True)
    user_id = Column(String(36), ForeignKey('users.id'), nullable=False, index=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    expires_at = Column(DateTime(timezone=True), nullable=False)

    user = relationship('User', back_populates='sessions')

class WorldRecord(Base):
    __tablename__ = 'worlds'
    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey('users.id'), nullable=True, index=True)
    name = Column(String(40), nullable=False)
    seed = Column(Integer, nullable=False)
    day = Column(Integer, nullable=False, default=0)
    is_public = Column(Boolean, default=False, nullable=False)
    checkpoint_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    owner = relationship('User', back_populates='worlds')
    commands = relationship('CommandRecord', back_populates='world', cascade='all, delete-orphan', order_by='CommandRecord.seq')
    snapshots = relationship('SnapshotRecord', back_populates='world', cascade='all, delete-orphan')
    scenarios = relationship('ScenarioRecord', back_populates='world', cascade='all, delete-orphan')

class CommandRecord(Base):
    __tablename__ = 'command_log'
    id = Column(Integer, primary_key=True, autoincrement=True)
    world_id = Column(String(36), ForeignKey('worlds.id'), nullable=False, index=True)
    day = Column(Integer, nullable=False)
    seq = Column(Integer, nullable=False)
    payload_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    world = relationship('WorldRecord', back_populates='commands')
    __table_args__ = (Index('ix_cmd_world_seq', 'world_id', 'seq'),)

class SnapshotRecord(Base):
    __tablename__ = 'snapshots'
    id = Column(String(36), primary_key=True)
    world_id = Column(String(36), ForeignKey('worlds.id'), nullable=False, index=True)
    day = Column(Integer, nullable=False)
    name = Column(String(60), nullable=False)
    state_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    world = relationship('WorldRecord', back_populates='snapshots')

class ScenarioRecord(Base):
    __tablename__ = 'scenarios'
    id = Column(String(36), primary_key=True)
    world_id = Column(String(36), ForeignKey('worlds.id'), nullable=False, index=True)
    parent_id = Column(String(36), nullable=True)
    name = Column(String(60), nullable=False)
    mods_json = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    world = relationship('WorldRecord', back_populates='scenarios')

def init_db():
    Base.metadata.create_all(bind=engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Password hashing using secure scrypt
def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    if not salt:
        salt = secrets.token_hex(16)
    pwd_hash = hashlib.scrypt(
        password.encode('utf-8'),
        salt=salt.encode('utf-8'),
        n=16384, r=8, p=1
    ).hex()
    return pwd_hash, salt

def verify_password(password: str, password_hash: str, salt: str) -> bool:
    calc_hash, _ = hash_password(password, salt)
    return secrets.compare_digest(calc_hash, password_hash)
