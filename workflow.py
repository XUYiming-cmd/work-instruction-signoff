import hashlib
import io
import json
import math
import secrets
import time
import sqlite3
from accounts import directory, BUSINESS
import re
from pathlib import Path
from pdf_render import pdf_page
from pypdf import PdfReader
from support import Fault,need,now,require_role,scope,upload

APP="instructions"
PORT=8776
SAMPLES=Path(__file__).resolve().parent/"samples"
DOCS={"A":"WI-017","B":"WI-018"}
META="id,line,doc,version,summary,stage,sha,pages,author,stamp"
def inspect_pdf(data,doc,version,line):
    need(data.startswith(b"%PDF-"),"pdf")
    try:
        pdf=PdfReader(io.BytesIO(data),strict=True)
        need(not pdf.is_encrypted,"encrypted")
        need(0<len(pdf.pages)<=60,"pdfPages")
        first=pdf.pages[0].extract_text() or ""
        for key,val in (("Document",doc),("Revision",version),("Line",line)):
            matches=re.findall(r"\b"+key+r"\s*:\s*([^\s]+)",first)
            need(matches==[val],"pdfMeta")
        for page in pdf.pages:
            _ = page.mediabox
        return len(pdf.pages),hashlib.sha256(data).hexdigest()
    except Fault:
        raise
    except Exception as exc:
        raise Fault("pdf") from exc

def record(db,vid,action,actor):
    db.execute("INSERT INTO events(vid,action,actor,stamp) VALUES(?,?,?,?)",(vid,action,actor,now()))

def create(db,line,version,summary,actor,data):
    doc=DOCS[line]
    need(re.fullmatch(r"(?:0|[1-9]\d{0,2})\.(?:0|[1-9]\d{0,2})",version),"version")
    need(0<len(summary)<=400,"note")
    pages,sha=inspect_pdf(data,doc,version,line)
    existing=db.execute("SELECT version,stage FROM versions WHERE doc=?",(doc,)).fetchall()
    need(all(r["stage"] not in ("draft","checked") for r in existing),"activeDraft",409)
    need(all(tuple(map(int,version.split(".")))>tuple(map(int,r["version"].split("."))) for r in existing),"versionOrder",409)
    vid=db.execute("INSERT INTO versions(line,doc,version,summary,stage,sha,pages,author,stamp,pdf) VALUES(?,?,?,?,?,?,?,?,?,?)",
        (line,doc,version,summary,"draft",sha,pages,actor,now(),data)).lastrowid
    record(db,vid,"draft",actor)
    return vid

def publish(db,vid,line,actor):
    db.execute("UPDATE versions SET stage='archived' WHERE doc=(SELECT doc FROM versions WHERE id=?) AND stage='released'",(vid,))
    db.execute("UPDATE versions SET stage='released' WHERE id=?",(vid,))
    db.execute("INSERT INTO assignments(vid,uid) SELECT ?,u.id FROM users u JOIN staff s ON s.uid=u.id WHERE s.enabled=1 AND u.role='operator' AND u.line=?",(vid,line))
    record(db,vid,"released",actor)

def initialize(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS versions(id INTEGER PRIMARY KEY,line TEXT,doc TEXT,version TEXT,summary TEXT,stage TEXT,sha TEXT,pages INT,author TEXT,stamp TEXT,pdf BLOB,UNIQUE(doc,version));
    CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY,vid INT REFERENCES versions(id),action TEXT,actor TEXT,stamp TEXT);
    CREATE TABLE IF NOT EXISTS assignments(vid INT REFERENCES versions(id),uid TEXT REFERENCES users(id),sha TEXT,signed_at TEXT,PRIMARY KEY(vid,uid));
    CREATE TABLE IF NOT EXISTS opened(vid INT REFERENCES versions(id),uid TEXT REFERENCES users(id),sha TEXT,PRIMARY KEY(vid,uid));
    CREATE TABLE IF NOT EXISTS document_info(vid INTEGER PRIMARY KEY REFERENCES versions(id),kind TEXT,title TEXT,lot TEXT);
    CREATE TABLE IF NOT EXISTS contact_seed(name TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS contacts(owner TEXT,person TEXT,PRIMARY KEY(owner,person));
    CREATE TABLE IF NOT EXISTS intents(token TEXT PRIMARY KEY,vid INT,uid TEXT,action TEXT,sha TEXT,consent TEXT,expires REAL,receipt INTEGER);
    CREATE TABLE IF NOT EXISTS receipts(id INTEGER PRIMARY KEY,vid INT REFERENCES versions(id),uid TEXT,emp TEXT,display TEXT,action TEXT,sha TEXT,ink TEXT,consent TEXT,stamp TEXT,UNIQUE(vid,uid,action));
    CREATE TABLE IF NOT EXISTS copies(receipt INT REFERENCES receipts(id),recipient TEXT,emp TEXT,PRIMARY KEY(receipt,recipient));
    CREATE TABLE IF NOT EXISTS doc_notes(id INTEGER PRIMARY KEY,vid INT REFERENCES versions(id),actor TEXT,kind TEXT,note TEXT,stamp TEXT);
    CREATE TRIGGER IF NOT EXISTS immutable_receipt_update BEFORE UPDATE ON receipts BEGIN SELECT RAISE(ABORT,'immutable receipt'); END;
    CREATE TRIGGER IF NOT EXISTS immutable_receipt_delete BEFORE DELETE ON receipts BEGIN SELECT RAISE(ABORT,'immutable receipt'); END;
    """)
    db.execute("BEGIN IMMEDIATE")
    if not db.execute("SELECT 1 FROM versions").fetchone():
        # Import the previous standalone sign-off database only into the paired workspace.
        legacy=Path(__file__).parent/".local-data"/"workspace.sqlite3"
        target=Path(db.execute("PRAGMA database_list").fetchone()[2])
        if target.parent.parent.name=="production-parameter-checker" and legacy.exists() and legacy.resolve()!=target.resolve():
            old=sqlite3.connect(legacy.resolve().as_uri()+"?mode=ro",uri=True)
            try:
                tables={r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                for table in ("users","staff"):
                    if table in tables:
                        for row in old.execute("SELECT * FROM "+table):
                            db.execute(f"INSERT OR IGNORE INTO {table} VALUES({','.join('?' for _ in row)})",row)
                for table in ("versions","events","assignments","opened","document_info","receipts","copies","doc_notes","contacts"):
                    if table not in tables:continue
                    for row in old.execute("SELECT * FROM "+table):
                        db.execute(f"INSERT INTO {table} VALUES({','.join('?' for _ in row)})",row)
            finally:old.close()
        if not db.execute("SELECT 1 FROM versions").fetchone():
            vid=create(db,"A","1.0","首次发布 / Initial release","tech",(SAMPLES/"WI-017_v1.0.pdf").read_bytes())
            record(db,vid,"checked","lead")
            publish(db,vid,"A","manager")
            db.execute("UPDATE assignments SET sha=(SELECT sha FROM versions WHERE id=?),signed_at=? WHERE uid='operator2' AND vid=?",(vid,now(),vid))
            record(db,vid,"signed","operator2")
    if db.execute("INSERT OR IGNORE INTO contact_seed VALUES('demo-directory-v2')").rowcount:
        db.executemany("INSERT OR IGNORE INTO contacts VALUES(?,?)",[
            ("operator","lead"),("operator","tech"),("operator2","tech"),("lead","tech"),
            ("tech","lead"),("manager","lead"),("qa","tech"),("operatorB","leadB")])
    if not db.execute("SELECT 1 FROM versions WHERE doc='WI-018'").fetchone():
        vid=create(db,"B","1.0","首次发布 / Initial release","tech",(SAMPLES/"WI-018_v1.0.pdf").read_bytes())
        record(db,vid,"checked","leadB")
        publish(db,vid,"B","manager")
    db.execute("""INSERT OR IGNORE INTO document_info SELECT id,'controlled','',CASE line WHEN 'A' THEN 'LOT-A-001' ELSE 'LOT-B-001' END FROM versions""")

def source(db):
    return """SELECT v.id,v.line,v.doc,v.version,v.summary,v.stage,v.sha,v.pages,v.author,v.stamp,d.kind,d.title,d.lot
       FROM versions v JOIN document_info d ON d.vid=v.id"""

def rights(db,u,v):
    if not v or u["line"] not in ("*",v["line"]):return False
    if v["author"]==u["id"]:return True
    if v["kind"]=="controlled":
        return u["role"]!="operator" or v["stage"] in ("released","archived")
    if db.execute("SELECT 1 FROM assignments WHERE vid=? AND uid=?",(v["id"],u["id"])).fetchone():return True
    return bool(db.execute("SELECT 1 FROM copies c JOIN receipts r ON r.id=c.receipt WHERE r.vid=? AND c.recipient=?",(v["id"],u["id"])).fetchone())

def targets(db,u,line,chosen):
    need(isinstance(chosen,list) and len(chosen)<=100 and all(isinstance(x,str) for x in chosen),"assignee")
    people={p["id"]:p for p in directory(db) if p["line"] in ("*",line)}
    ids=list(dict.fromkeys(chosen))
    need(all(k in people for k in ids),"assignee")
    return [people[k] for k in ids]

def pack(db,u,v):
    vid=v["id"]
    overview=u["id"]==v["author"] or (v["kind"]=="controlled" and u["role"]!="operator")
    assignments=[dict(r) for r in db.execute("""SELECT a.*,u.zh,u.en,s.emp FROM assignments a JOIN users u ON u.id=a.uid
        JOIN staff s ON s.uid=u.id WHERE a.vid=? AND (? OR a.uid=?) ORDER BY s.emp""",(vid,overview,u["id"]))]
    receipts=[]
    for r in db.execute("SELECT id,uid,emp,display,action,sha,consent,stamp FROM receipts WHERE vid=? ORDER BY id",(vid,)):
        cc=[dict(x) for x in db.execute("SELECT recipient,emp FROM copies WHERE receipt=?",(r["id"],))]
        copied=any(x["recipient"]==u["id"] for x in cc)
        if overview or copied or r["uid"]==u["id"]:
            receipts.append(dict(r)|{"cc":cc,"copied":copied})
    events=[dict(r) for r in db.execute("SELECT action,actor,stamp FROM events WHERE vid=? ORDER BY id",(vid,)) if overview or r["action"]!="signed" or r["actor"]==u["id"]]
    notes=[dict(r) for r in db.execute("SELECT actor,kind,note,stamp FROM doc_notes WHERE vid=? ORDER BY id",(vid,))]
    return dict(v)|{"assignments":assignments,"events":events,"receipts":receipts,"notes":notes}

def check_action(db,u,v,action):
    if action=="sign":
        need(v["stage"]=="released","conflict",409)
        row=db.execute("SELECT signed_at FROM assignments WHERE vid=? AND uid=?",(v["id"],u["id"])).fetchone()
        need(row,"access",403)
        need(row["signed_at"] is None,"conflict",409)
    else:
        need(action in ("check","publish") and v["kind"]=="controlled","access",403)
        role,stage=("lead","draft") if action=="check" else ("manager","checked")
        require_role(u,role)
        need(u["id"]!=v["author"],"selfReview",403)
        need(v["stage"]==stage,"conflict",409)

def valid_strokes(strokes):
    need(isinstance(strokes,list) and 0<len(strokes)<=120,"ink")
    points=0
    distance=0
    for stroke in strokes:
        need(isinstance(stroke,list) and 1<=len(stroke)<=2000,"ink")
        points+=len(stroke)
        need(points<=12000,"ink")
        prev=None
        for p in stroke:
            need(isinstance(p,list) and len(p)==2 and all(type(x) in (float,int) and 0<=x<=1 for x in p),"ink")
            if prev:distance+=math.dist(p,prev)
            prev=p
    need(points>=3 and distance>.025,"ink")

def receipt_font():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont
    font_path=Path("/Library/Fonts/Arial Unicode.ttf")
    font_name="LineworkReceipt" if font_path.is_file() else "STSong-Light"
    if font_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont(font_name,str(font_path)) if font_path.is_file() else UnicodeCIDFont(font_name))
    return font_name

def ordinary_sample(kind,title,summary,line,lot,employee):
    import textwrap
    from reportlab.pdfgen.canvas import Canvas
    buf=io.BytesIO();canvas=Canvas(buf,pagesize=(595,842));font=receipt_font()
    canvas.setTitle(title)
    canvas.setFillColorRGB(.09,.22,.27);canvas.rect(0,718,595,124,fill=1,stroke=0)
    canvas.setFillColorRGB(1,1,1);canvas.setFont(font,11);canvas.drawString(40,800,"Linework  /  生产文件 · Shop-floor records")
    labels={"handover":"交接记录 / Shift handover","training":"培训确认 / Training acknowledgement","joint":"会签文件 / Joint sign-off"}
    canvas.setFont(font,22);canvas.drawString(40,755,labels[kind])
    canvas.setFillColorRGB(.1,.21,.26);canvas.setFont(font,12)
    canvas.drawString(40,675,f"产线 / Line  {line}       批次 / Lot  {lot}       发起人工号 / Sender  {employee}")
    y=628
    for paragraph in (title,summary):
        for text in textwrap.wrap(paragraph,34):
            canvas.drawString(40,y,text);y-=20
        y-=16
    canvas.drawString(40,98,"请核对批次与事项后，在签核台使用本人工号签署。")
    canvas.drawString(40,76,"Review the lot and request before signing with your own account.")
    canvas.setFont(font,9);canvas.drawString(40,38,"个人作品 · 模拟流程  /  Portfolio demonstration")
    canvas.showPage();canvas.save()
    return buf.getvalue()

def signed_pdf(data,v,r,copies,lang=""):
    from reportlab.pdfgen.canvas import Canvas
    from pypdf import PdfWriter
    def label(zh,en):
        return zh if lang=="zh" else en if lang=="en" else f"{zh} / {en}"
    purpose={"sign":label("已阅签收","Acknowledgement"),"check":label("组长审核","Line review"),
             "publish":label("批准发布","Release approval")}[r["action"]]
    font_name=receipt_font()
    buf=io.BytesIO()
    c=Canvas(buf,pagesize=(595,842))
    c.setFillColorRGB(.08,.2,.25);c.rect(0,728,595,114,fill=1,stroke=0)
    c.setFillColorRGB(1,1,1);c.setFont(font_name,22);c.drawString(42,775,label("手写签署回执","Signature receipt"))
    c.setFillColorRGB(.1,.2,.23);c.setFont(font_name,11)
    lines=[f'{v["doc"]}   /   V{v["version"]}   /   {v["lot"]}',
           f'{label("回执","Receipt")} #{r["id"]}   /   {purpose}',
           f'{label("签署人","Signer")}   {r["display"]}  {r["emp"]}',
           f'{label("已确认阅读","Reading confirmed")}    {r["consent"]}',
           f'{label("签署时间","Signed at")}    {r["stamp"]}',
           label("原始文件 SHA-256","Original PDF SHA-256"),r["sha"]]
    for i,line in enumerate(lines):c.drawString(42,686-i*24,line)
    c.setStrokeColorRGB(.75,.81,.83);c.rect(42,325,510,166);c.setLineWidth(2);c.setStrokeColorRGB(.08,.18,.27)
    for stroke in json.loads(r["ink"]):
        curve=c.beginPath();curve.moveTo(52+490*stroke[0][0],480-144*stroke[0][1])
        for x,y in stroke[1:]:curve.lineTo(52+490*x,480-144*y)
        c.drawPath(curve)
    c.setFont(font_name,10);c.drawString(42,302,label("抄送工号","CC employee IDs"))
    by=[x["emp"] for x in copies]
    for i in range(0,len(by),7):c.drawString(42,282-15*(i//7),", ".join(by[i:i+7]))
    c.showPage();c.save()
    writer=PdfWriter();writer.append(io.BytesIO(data));writer.append(io.BytesIO(buf.getvalue()));out=io.BytesIO();writer.write(out)
    return out.getvalue()

def create_document(db,u,b):
    line=scope(u,b.get("line"))
    version=str(b.get("version","")).strip()
    summary=str(b.get("summary","")).strip()
    kind=b.get("kind","controlled")
    lot=str(b.get("lot","LOT-"+line+"-001")).strip()
    need(re.fullmatch(r"[A-Za-z0-9_-]{1,40}",lot),"lotFields")
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='lots'").fetchone():
        need(db.execute("SELECT 1 FROM lots WHERE code=? AND line=?",(lot,line)).fetchone(),"lotFields")
    else:
        need(lot in (["LOT-A-001","LOT-A-002"] if line=="A" else ["LOT-B-001"]),"lotFields")
    raw=(SAMPLES/("WI-017_v1.1.pdf" if line=="A" else "WI-018_v1.1.pdf")).read_bytes() if b.get("sample") is True else upload(b.get("file"))
    title=str(b.get("title","")).strip()[:100]
    if b.get("sample") is True and kind in ("handover","training","joint"):
        raw=ordinary_sample(kind,title,summary,line,lot,u["emp"])
    if kind=="controlled":
        vid=create(db,line,version,summary,u["id"],raw)
    else:
        need(kind in ("handover","training","joint") and title and 0<len(summary)<=400,"docFields")
        recipients=targets(db,u,line,b.get("signers"))
        need(recipients,"assignee")
        try:
            need(raw.startswith(b"%PDF-"),"pdf")
            pdf=PdfReader(io.BytesIO(raw),strict=True)
            need(not pdf.is_encrypted,"encrypted")
            pages=len(pdf.pages)
            need(0<pages<=60,"pdfPages")
        except Fault:raise
        except Exception as exc:raise Fault("pdf") from exc
        code="SF-"+secrets.token_hex(4).upper()
        vid=db.execute("""INSERT INTO versions(line,doc,version,summary,stage,sha,pages,author,stamp,pdf)
         VALUES(?,?,'1.0',?,'released',?,?,?,?,?)""",(line,code,summary,hashlib.sha256(raw).hexdigest(),pages,u["id"],now(),raw)).lastrowid
        db.executemany("INSERT INTO assignments(vid,uid) VALUES(?,?)",[(vid,p["id"]) for p in recipients])
        record(db,vid,"issued",u["id"])
    db.execute("INSERT INTO document_info VALUES(?,?,?,?)",(vid,kind,title,lot))
    return {"id":vid}

def dispatch(db,u,method,path,b):
    if path=="state" and method=="GET":
        versions=[pack(db,u,v) for v in db.execute(source(db)+" ORDER BY v.id DESC") if rights(db,u,v)]
        people=directory(db)
        has_lots=db.execute("SELECT 1 FROM sqlite_master WHERE name='lots'").fetchone()
        lots=[dict(r) for r in db.execute("SELECT code,line FROM lots ORDER BY code")] if has_lots else [{"code":"LOT-A-001","line":"A"},{"code":"LOT-A-002","line":"A"},{"code":"LOT-B-001","line":"B"}]
        return {"versions":versions,"people":people,"lots":[l for l in lots if u["line"] in ("*",l["line"])],"favorites":[r[0] for r in db.execute("SELECT person FROM contacts WHERE owner=?",(u["id"],))]}
    if path=="contacts" and method=="POST":
        person=b.get("person")
        need(person!=u["id"] and any(p["id"]==person for p in directory(db)),"assignee")
        if b.get("add") is True:db.execute("INSERT OR IGNORE INTO contacts VALUES(?,?)",(u["id"],person))
        else:db.execute("DELETE FROM contacts WHERE owner=? AND person=?",(u["id"],person))
        return {}
    if path.startswith("sample/") and method=="GET":
        name=path[7:]
        need(name in ("WI-017_v1.0.pdf","WI-017_v1.1.pdf","WI-018_v1.0.pdf","WI-018_v1.1.pdf"),"missing",404)
        return (SAMPLES.joinpath(name).read_bytes(),"application/pdf",{"Content-Disposition":f'attachment; filename="{name}"'})
    if path=="version" and method=="POST":return create_document(db,u,b)
    parts=path.split("/")
    if method=="GET" and len(parts)==4 and parts[0]=="version" and parts[2]=="page":
        need(parts[1].isdigit() and parts[3].isdigit(),"missing",404)
        v=db.execute(source(db)+" WHERE v.id=?",(int(parts[1]),)).fetchone()
        need(rights(db,u,v),"access",403)
        raw=db.execute("SELECT pdf FROM versions WHERE id=?",(v["id"],)).fetchone()[0]
        need(hashlib.sha256(raw).hexdigest()==v["sha"],"digest",409)
        return pdf_page(raw,int(parts[3]))
    if len(parts)==3 and parts[0]=="receipt" and method=="GET":
        r=db.execute("SELECT * FROM receipts WHERE id=?",(parts[1],)).fetchone()
        need(r,"missing",404)
        v=db.execute(source(db)+" WHERE v.id=?",(r["vid"],)).fetchone()
        need(rights(db,u,v),"access",403)
        item=next((x for x in pack(db,u,v)["receipts"] if x["id"]==r["id"]),None)
        need(item,"access",403)
        if parts[2]=="ink":return {"strokes":json.loads(r["ink"])}
        need(parts[2]=="pdf","missing",404)
        raw=db.execute("SELECT pdf FROM versions WHERE id=?",(v["id"],)).fetchone()[0]
        need(hashlib.sha256(raw).hexdigest()==r["sha"]==v["sha"],"digest",409)
        return signed_pdf(raw,v,r,item["cc"],b.get("lang","")),"application/pdf",{"Content-Disposition":f'attachment; filename="receipt-{r["id"]}.pdf"'}
    need(len(parts)==3 and parts[0]=="version" and parts[1].isdigit() and method=="POST","missing",404)
    vid=int(parts[1]);v=db.execute(source(db)+" WHERE v.id=?",(vid,)).fetchone()
    need(rights(db,u,v),"access",403)
    op=parts[2];uid=u["id"]
    if op=="open":
        data=db.execute("SELECT pdf FROM versions WHERE id=?",(vid,)).fetchone()[0]
        need(hashlib.sha256(data).hexdigest()==v["sha"],"digest",409)
        db.execute("INSERT OR REPLACE INTO opened VALUES (?,?,?)",(vid,uid,v["sha"]))
        return data,"application/pdf",{"Content-Disposition":f'inline; filename="{v["doc"]}_v{v["version"]}.pdf"'}
    if op=="note":
        note=str(b.get("note","")).strip();need(0<len(note)<=500,"note")
        kind=b.get("kind","question");need(kind in ("question","correction"),"note")
        if kind=="correction":need(db.execute("SELECT 1 FROM receipts WHERE vid=? AND uid=?",(vid,uid)).fetchone(),"access",403)
        db.execute("INSERT INTO doc_notes(vid,actor,kind,note,stamp) VALUES(?,?,?,?,?)",(vid,uid,kind,note,now()))
        return {}
    if op=="consent":
        action=b.get("action")
        check_action(db,u,v,action)
        need(b.get("sha")==v["sha"],"digest",409)
        need(db.execute("SELECT 1 FROM opened WHERE vid=? AND uid=? AND sha=?",(vid,uid,v["sha"])).fetchone(),"openFirst",409)
        need(b.get("confirmed") is True,"confirm")
        token=secrets.token_urlsafe(24)
        db.execute("DELETE FROM intents WHERE uid=? AND vid=? AND receipt IS NULL",(uid,vid))
        db.execute("INSERT INTO intents VALUES(?,?,?,?,?,?,?,NULL)",(token,vid,uid,action,v["sha"],now(),time.time()+900))
        return {"token":token}
    if op=="abandon":
        db.execute("DELETE FROM intents WHERE token=? AND uid=? AND vid=? AND receipt IS NULL",(b.get("token"),uid,vid))
        return {}
    need(op in ("check","publish","sign"),"missing",404)
    intent=db.execute("SELECT * FROM intents WHERE token=? AND vid=? AND uid=? AND action=?",(b.get("token"),vid,uid,op)).fetchone()
    if intent and intent["receipt"]:return {"receipt":intent["receipt"]}
    check_action(db,u,v,op)
    need(b.get("sha")==v["sha"],"digest",409)
    need(intent and intent["sha"]==v["sha"] and intent["expires"]>=time.time(),"readConfirm",409)
    valid_strokes(b.get("strokes"))
    cc=targets(db,u,v["line"],b.get("cc",[]))
    need(all(p["id"]!=uid for p in cc),"assignee")
    if v["kind"]=="controlled" and op=="check":
        need(all(p["role"]!="operator" or p["id"]==v["author"] for p in cc),"assignee")
    stamp=now()
    rid=db.execute("INSERT INTO receipts(vid,uid,emp,display,action,sha,ink,consent,stamp) VALUES(?,?,?,?,?,?,?,?,?)",(vid,uid,u["emp"],u["zh"],op,v["sha"],json.dumps(b["strokes"]),intent["consent"],stamp)).lastrowid
    db.executemany("INSERT INTO copies VALUES(?,?,?)",[(rid,p["id"],p["emp"]) for p in cc])
    if op=="check":
        db.execute("UPDATE versions SET stage='checked' WHERE id=?",(vid,));record(db,vid,"checked",uid)
    elif op=="publish":publish(db,vid,v["line"],uid)
    else:
        db.execute("UPDATE assignments SET signed_at=?,sha=? WHERE vid=? AND uid=?",(stamp,v["sha"],vid,uid))
        record(db,vid,"signed",uid)
        if v["kind"]!="controlled" and not db.execute("SELECT 1 FROM assignments WHERE vid=? AND signed_at IS NULL",(vid,)).fetchone():
            db.execute("UPDATE versions SET stage='completed' WHERE id=?",(vid,))
    db.execute("UPDATE intents SET receipt=? WHERE token=?",(rid,intent["token"]))
    return {"receipt":rid}
