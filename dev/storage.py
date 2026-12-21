"""Local SQLite history and password-protected admin configuration."""
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from knowledge import CATALOG

DATA=Path(os.environ.get('AGRIAI_DATA',Path(__file__).parent/'data'))
DATA.mkdir(parents=True,exist_ok=True)
DATA.chmod(0o700)
CONFIG=DATA/'settings.json'
config_lock=threading.Lock()
sessions={}
session_lock=threading.Lock()


def db():
    con=sqlite3.connect(DATA/'aura.sqlite3',timeout=15)
    con.row_factory=sqlite3.Row
    return con

with db() as con:
    con.execute('CREATE TABLE IF NOT EXISTS detections (id TEXT PRIMARY KEY, created_at TEXT, filename TEXT, class_name TEXT, confidence REAL, result TEXT, thumbnail BLOB, review TEXT DEFAULT "pending")')
(DATA/'aura.sqlite3').chmod(0o600)


def settings():
    with config_lock:
        return json.loads(CONFIG.read_text()) if CONFIG.exists() else {}


def save_settings(values):
    with config_lock:
        current=json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
        current.update(values)
        temp=CONFIG.with_suffix('.tmp')
        fd=os.open(temp,os.O_CREAT|os.O_WRONLY|os.O_TRUNC,0o600)
        with os.fdopen(fd,'w') as file:json.dump(current,file)
        os.replace(temp,CONFIG)
    return current


def password_hash(password,salt):
    return hashlib.pbkdf2_hmac('sha256',password.encode(),bytes.fromhex(salt),300000).hex()


def login(password,setup=False):
    with session_lock:
        current=settings()
        if setup:
            if current.get('password_hash'):raise ValueError('Un compte administrateur existe déjà.')
            if len(password)<10:raise ValueError('Choisissez un mot de passe de 10 caractères minimum.')
            salt=secrets.token_hex(16)
            current=save_settings({'salt':salt,'password_hash':password_hash(password,salt)})
        if not current.get('password_hash') or not hmac.compare_digest(current['password_hash'],password_hash(password,current['salt'])):
            raise ValueError('Mot de passe incorrect.')
        token=secrets.token_urlsafe(32)
        sessions[token]=time.time()+8*3600
        return token


def authenticated(token):
    with session_lock:
        return sessions.get(token,0)>time.time()


def add_detection(filename,result,thumbnail):
    identity=secrets.token_hex(12)
    now=datetime.now(timezone.utc).isoformat()
    with db() as con:
        con.execute('INSERT INTO detections(id,created_at,filename,class_name,confidence,result,thumbnail) VALUES(?,?,?,?,?,?,?)',(identity,now,filename,result['class_name'],result['confidence'],json.dumps(result),thumbnail))
    return identity


def record(row):
    plant,disease,topic=CATALOG[row['class_name']]
    return {**{k:row[k] for k in ('id','created_at','filename','class_name','confidence','review')},'plant':plant,'disease':disease,'healthy':topic=='healthy','top_k':json.loads(row['result'])['top_k']}


def detections():
    with db() as con:return [record(row) for row in con.execute('SELECT * FROM detections ORDER BY created_at DESC')]


def detection(identity):
    with db() as con:row=con.execute('SELECT * FROM detections WHERE id=?',(identity,)).fetchone()
    return record(row) if row else None


def thumbnail(identity):
    with db() as con:row=con.execute('SELECT thumbnail FROM detections WHERE id=?',(identity,)).fetchone()
    return bytes(row[0]) if row else None


def review(identity,status):
    if status not in ('pending','reviewed'):raise ValueError('Statut invalide.')
    with db() as con:
        cursor=con.execute('UPDATE detections SET review=? WHERE id=?',(status,identity))
        if cursor.rowcount!=1:raise ValueError('Détection introuvable.')
