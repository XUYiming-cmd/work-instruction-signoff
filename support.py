import base64
import binascii
from datetime import datetime, timezone

class Fault(Exception):
    def __init__(self, code, status=400):
        self.code = code
        self.status = status

def need(condition, code, status=400):
    if not condition:
        raise Fault(code,status)

def public_user(row):
    return {k:row[k] for k in ("id","role","line","zh","en","emp")}

def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def require_role(user, *roles):
    need(user["role"] in roles,"access",403)

def scope(user,line):
    need(line in ("A","B"), "line")
    need(user["line"] in ("*",line),"access",403)
    return line

def upload(value):
    need(isinstance(value,str) and len(value)<=12*1024*1024,"size",413)
    try:
        data=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error):
        raise Fault("format")
    need(0<len(data)<=8*1024*1024,"size",413)
    return data
