"""Local, loopback-only HTTP adapter shared by both independent demo projects."""
import errno
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
import webbrowser
from contextlib import closing
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Timer
from urllib.parse import parse_qs, urlsplit
from urllib.request import urlopen

from accounts import setup_directory, open_ticket, resolve, admin_state, directory
from workflow import APP, PORT, initialize, dispatch
from support import Fault, need, public_user

ROOT = Path(__file__).resolve().parent
# Sibling projects share accounts and batch/document references, yet each works alone.
peer = ROOT.parent / "production-parameter-checker"
paired = peer.is_dir() and (ROOT.parent / "work-instruction-signoff" / "server.py").is_file()
DATA = Path(os.environ.get("LINEWORK_DATA", str((peer if paired else ROOT) / ".local-data")))
COOKIE = "linework_v2_" + APP

def connect():
    conn = sqlite3.connect(DATA / "workspace.sqlite3", timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def setup():
    DATA.mkdir(parents=True, exist_ok=True)
    with closing(connect()) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,role TEXT,line TEXT,zh TEXT,en TEXT,salt BLOB,digest BLOB);
        CREATE TABLE IF NOT EXISTS service_ports(app TEXT PRIMARY KEY,port INT);
        CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY,uid TEXT REFERENCES users(id),expires INT);
        """)
        setup_directory(db)
        initialize(db)

class Handler(BaseHTTPRequestHandler):
    def send(self, status, data, mime, headers=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        for key,val in (headers or {}).items():
            self.send_header(key,val)
        self.end_headers()
        self.wfile.write(data)

    def route(self, method):
        try:
            host = self.headers.get("Host","")
            need(host in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}, "access",403)
            path = urlsplit(self.path).path
            if method == "GET" and path in {"/", "/ui.js", "/workflow.js", "/desk.js", "/account.js", "/ui.css"}:
                file = ROOT / "web" / ("index.html" if path == "/" else path[1:])
                mime = {".html":"text/html", ".js":"text/javascript", ".css":"text/css"}[file.suffix]
                self.send(200,file.read_bytes(),mime+"; charset=utf-8")
                return
            need(path.startswith("/api/"),"missing",404)
            body = {"lang": parse_qs(urlsplit(self.path).query).get("lang", [""])[0]}
            if method == "POST":
                need(self.headers.get("Origin") in (None, "http://"+host),"access",403)
                need(self.headers.get_content_type()=="application/json","format",415)
                size = int(self.headers.get("Content-Length", "0"))
                need(0 < size <= 24*1024*1024, "size",413)
                body = json.loads(self.rfile.read(size))
                need(isinstance(body,dict),"format")
            jar = SimpleCookie()
            jar.load(self.headers.get("Cookie",""))
            token = jar[COOKIE].value if COOKIE in jar else ""
            token_hash = hashlib.sha256(token.encode()).hexdigest()
            headers = {}
            with closing(connect()) as db, db:
                if method == "POST":
                    db.execute("BEGIN IMMEDIATE")
                else:
                    db.execute("BEGIN")
                user = db.execute("SELECT u.*,f.emp FROM users u JOIN staff f ON f.uid=u.id AND f.enabled=1 JOIN sessions s ON s.uid=u.id WHERE s.token=? AND s.expires>?", (token_hash,time.time())).fetchone()
                if path == "/api/login" and method == "POST":
                    account = db.execute("SELECT u.*,f.emp FROM users u JOIN staff f ON f.uid=u.id WHERE f.enabled=1 AND (u.id=? OR f.emp=?)", (str(body.get("id","")),)*2).fetchone()
                    password = str(body.get("password",""))[:128].encode()
                    need(account and hmac.compare_digest(account["digest"],hashlib.pbkdf2_hmac("sha256",password,account["salt"],160000)), "login",401)
                    token = secrets.token_urlsafe(32)
                    db.execute("DELETE FROM sessions WHERE token=? OR expires<=?",(token_hash,time.time()))
                    db.execute("INSERT INTO sessions VALUES (?,?,?)",(hashlib.sha256(token.encode()).hexdigest(),account["id"],int(time.time())+28800))
                    headers["Set-Cookie"]=f"{COOKIE}={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800"
                    result = public_user(account)
                elif path == "/api/app" and method == "GET":
                    result = {"app":APP,"generation":2}
                elif path == "/api/account/ticket" and method == "POST":
                    result = open_ticket(db,body)
                elif path == "/api/account/status" and method == "POST":
                    ticket=db.execute("SELECT ref,status,resolution FROM tickets WHERE ref=? AND emp=?",(body.get("ref"),body.get("emp"))).fetchone()
                    need(ticket,"missing",404)
                    result=dict(ticket)
                elif path == "/api/me" and method == "GET":
                    result = public_user(user) if user else None
                else:
                    need(user,"session",401)
                    if path == "/api/logout" and method == "POST":
                        db.execute("DELETE FROM sessions WHERE token=?", (token_hash,))
                        headers["Set-Cookie"]=f"{COOKIE}=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"
                        result = {}
                    elif path == "/api/account/resolve" and method=="POST":
                        result=resolve(db,user,body)
                    elif user["role"]=="admin":
                        need(path=="/api/state" and method=="GET","access",403)
                        result=admin_state(db)
                    elif path=="/api/directory" and method=="GET":
                        result=directory(db)
                    else:
                        result = dispatch(db, user, method, path[5:], body)
                        if path=="/api/state" and APP=="parameters":
                            peer_port=db.execute("SELECT port FROM service_ports WHERE app='instructions'").fetchone()
                            result["peerPort"]=peer_port[0] if peer_port else (8776 if paired else None)
            if isinstance(result,tuple):
                data,mime,extra = result
                self.send(200,data,mime,extra)
            else:
                self.send(200,json.dumps(result,ensure_ascii=False,allow_nan=False).encode(),"application/json; charset=utf-8",headers)
        except Fault as exc:
            self.send(exc.status,json.dumps({"error":exc.code}).encode(),"application/json")
        except (ValueError, UnicodeError, TypeError, KeyError):
            self.send(400,b'{"error":"format"}',"application/json")
        except (BrokenPipeError,ConnectionResetError):
            pass
        except Exception:
            import traceback
            traceback.print_exc()
            self.send(500,b'{"error":"server"}',"application/json")

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

def main():
    import argparse
    args = argparse.ArgumentParser()
    args.add_argument("--open",action="store_true")
    args.add_argument("--port",type=int,default=PORT)
    flags = args.parse_args()
    setup()
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1",flags.port), Handler)
    except OSError as exc:
        if not flags.open or exc.errno != errno.EADDRINUSE:
            raise
        existing = f"http://127.0.0.1:{flags.port}"
        try:
            with urlopen(existing+"/api/app",timeout=1) as reply:
                if json.loads(reply.read(256)).get("app")==APP:
                    webbrowser.open(existing)
                    return
        except (OSError, ValueError, AttributeError):
            pass
        httpd = ThreadingHTTPServer(("127.0.0.1",0),Handler)
    with httpd as server:
        with closing(connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO service_ports VALUES(?,?)",(APP,server.server_port))
        url = f"http://127.0.0.1:{server.server_port}"
        print(f"Linework · {APP}  {url}",flush=True)
        if flags.open:
            Timer(0.4,lambda:webbrowser.open(url)).start()
        server.serve_forever()

if __name__ == "__main__":
    main()
