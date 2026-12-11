"""Employee directory and account-service queue shared by both local applications."""
import hashlib
import re
import secrets
from support import need, now, require_role

ROSTER = [
    ("operator","1001","operator","A","陈晨","Chen Chen"),
    ("operator2","1002","operator","A","沈秋","Qiu Shen"),
    ("operatorB","1003","operator","B","吴明","Ming Wu"),
    ("lead","2001","lead","A","林岚","Lan Lin"),
    ("leadB","2002","lead","B","陆蓝","Lan Lu"),
    ("leadA2","2003","lead","A","苏阳","Yang Su"),
    ("tech","3001","tech","*","周宁","Ning Zhou"),
    ("manager","4001","manager","*","许安","An Xu"),
    ("manager2","4002","manager","*","张文","Wen Zhang"),
    ("qa","5001","qa","*","唐禾","He Tang"),
    ("admin","9001","admin","*","程宇","Yu Cheng"),
]
BUSINESS=("operator","lead","tech","manager","qa")

def credentials(password):
    salt=secrets.token_bytes(16)
    return salt,hashlib.pbkdf2_hmac("sha256",password.encode(),salt,160000)

def setup_directory(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS staff(uid TEXT PRIMARY KEY REFERENCES users(id),emp TEXT UNIQUE NOT NULL,enabled INTEGER NOT NULL DEFAULT 1);
        CREATE TABLE IF NOT EXISTS tickets(ref TEXT PRIMARY KEY,kind TEXT,emp TEXT,name TEXT,role TEXT,line TEXT,note TEXT,status TEXT,created TEXT,resolution TEXT,agent TEXT,stamp TEXT,salt BLOB,digest BLOB);
    """)
    db.execute("BEGIN IMMEDIATE")
    for uid,emp,role,line,zh,en in ROSTER:
        if not db.execute("SELECT 1 FROM users WHERE id=?",(uid,)).fetchone():
            db.execute("INSERT INTO users VALUES(?,?,?,?,?,?,?)",(uid,role,line,zh,en,*credentials("LineDemo26!")))
        db.execute("INSERT OR IGNORE INTO staff(uid,emp) VALUES(?,?)",(uid,emp))
    db.commit()

def directory(db):
    return [dict(r) for r in db.execute("""SELECT u.id,s.emp,u.zh,u.en,u.role,u.line FROM users u
            JOIN staff s ON s.uid=u.id WHERE s.enabled=1 AND u.role!='admin' ORDER BY emp""")]

def open_ticket(db,b):
    kind=b.get("kind")
    emp=str(b.get("emp","")).strip()
    name=str(b.get("name","")).strip()
    note=str(b.get("note","")).strip()
    role=b.get("role","operator")
    line=b.get("line","A")
    need(kind in ("apply","incident") and re.fullmatch(r"[0-9]{4,10}",emp) and 0<len(name)<=50 and 0<len(note)<=500,"ticket")
    need(role in BUSINESS and line in ("A","B"),"ticket")
    salt=digest=None
    if kind=="apply":
        password=b.get("password","")
        need(isinstance(password,str) and 8<=len(password)<=100,"password")
        need(not db.execute("SELECT 1 FROM staff WHERE emp=?",(emp,)).fetchone(),"empUsed",409)
        need(not db.execute("SELECT 1 FROM tickets WHERE emp=? AND kind='apply' AND status='open'",(emp,)).fetchone(),"empUsed",409)
        salt,digest=credentials(password)
    ref="AC-"+secrets.token_hex(6).upper()
    db.execute("INSERT INTO tickets VALUES(?,?,?,?,?,?,?,'open',?,NULL,NULL,NULL,?,?)",(ref,kind,emp,name,role,line,note,now(),salt,digest))
    return {"ref":ref}

def resolve(db,u,b):
    require_role(u,"admin")
    r=db.execute("SELECT * FROM tickets WHERE ref=?",(b.get("ref"),)).fetchone()
    need(r and r["status"]=="open","conflict",409)
    note=str(b.get("resolution","")).strip()
    action=b.get("action")
    need(0<len(note)<=500 and action in ("approve","reject","resolve","disable","enable","adjust"),"ticket")
    if r["kind"]=="apply":
        need(action in ("approve","reject"),"ticket")
        if action=="approve":
            uid=r["emp"]
            need(not db.execute("SELECT 1 FROM staff WHERE emp=?",(uid,)).fetchone(),"empUsed",409)
            db.execute("INSERT INTO users VALUES(?,?,?,?,?,?,?)",(uid,r["role"],r["line"],r["name"],r["name"],r["salt"],r["digest"]))
            db.execute("INSERT INTO staff(uid,emp) VALUES(?,?)",(uid,uid))
    else:
        need(action in ("resolve","disable","enable","adjust"),"ticket")
        if action in ("disable","enable","adjust"):
            who=db.execute("SELECT uid FROM staff WHERE emp=?",(r["emp"],)).fetchone()
            need(who and who[0]!=u["id"],"access",403)
            if action=="adjust":
                role,line=b.get("role"),b.get("line")
                need(role in BUSINESS and line in ("A","B"),"ticket")
                db.execute("UPDATE users SET role=?,line=? WHERE id=?",(role,line,who[0]))
                note+=f" [{role} / {line}]"
            else:
                db.execute("UPDATE staff SET enabled=? WHERE uid=?",(action=="enable",who[0]))
            db.execute("DELETE FROM sessions WHERE uid=?",(who[0],))
    db.execute("UPDATE tickets SET status=?,resolution=?,agent=?,stamp=?,salt=NULL,digest=NULL WHERE ref=?",(action,note,u["id"],now(),r["ref"]))
    return {}

def admin_state(db):
    return {"tickets":[dict(r) for r in db.execute("SELECT ref,kind,emp,name,role,line,note,status,created,resolution,agent,stamp FROM tickets ORDER BY created DESC,rowid DESC")]}
