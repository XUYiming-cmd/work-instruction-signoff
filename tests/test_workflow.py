import base64
import hashlib
import io
from pypdf import PdfReader, PdfWriter
from local_http import LocalCase, Client
from workflow import SAMPLES

PDF = (SAMPLES/"WI-017_v1.1.pdf").read_bytes()

def upload_body(data=PDF, line="A", version="1.1"):
    return {"line":line,"version":version,"summary":"Revision test","file":base64.b64encode(data).decode()}

class InstructionTests(LocalCase):
    def confirm_sign(self,client,path,action,body,cc=None):
        consent=self.assert_call(client,path+"consent",dict(body,action=action,confirmed=True))
        return self.assert_call(client,path+action,dict(body,token=consent["token"],cc=cc or [],strokes=[[[0.1,0.2],[0.2,0.5],[0.3,0.1]]]))

    def test_pdf_fixture_and_validation(self):
        tech=self.login("tech")
        for filename,lang_text in [("WI-017_v1.0.pdf","Initial issue"),("WI-017_v1.1.pdf","Added batch traceability")]:
            data=self.assert_call(tech,"sample/"+filename)
            doc=PdfReader(io.BytesIO(data))
            self.assertEqual(len(doc.pages),2)
            self.assertIn(lang_text,doc.pages[1].extract_text())
            self.assertIn("装配记录",doc.pages[0].extract_text())
        encrypted=PdfWriter()
        encrypted.append(io.BytesIO(PDF))
        encrypted.encrypt("demo")
        out=io.BytesIO()
        encrypted.write(out)
        for body,err in [(upload_body(b"fake PDF"),"pdf"),(upload_body(b"%PDF-1.7 truncated"),"pdf"),
                         (upload_body(out.getvalue()),"encrypted"),(upload_body(version="1.2"),"pdfMeta"),(upload_body(line="B"),"pdfMeta")]:
            result=self.assert_call(tech,"version",body,400)
            self.assertEqual(result["error"],err)
        self.assertEqual(len(self.assert_call(tech,"state")["versions"]),2)

    def test_revision_lifecycle_and_historical_receipts(self):
        tech,lead,mgr,op=[self.login(k) for k in ("tech","lead","manager","operator")]
        vid=self.assert_call(tech,"version",upload_body())["id"]
        path=f"version/{vid}/"
        sha=hashlib.sha256(PDF).hexdigest()
        body={"sha":sha}
        self.assert_call(tech,"version",upload_body(),409)
        self.assertEqual(len(self.assert_call(op,"state")["versions"]),1)
        self.assert_call(op,path+"open",{},403)
        self.assert_call(mgr,path+"publish",body,409)
        self.assert_call(lead,path+"check",body,409)
        self.assertEqual(self.assert_call(lead,path+"open",{}),PDF)
        self.assert_call(lead,path+"check",{"sha":"wrong"},409)
        self.confirm_sign(lead,path,"check",body)
        self.assert_call(lead,path+"publish",body,403)
        self.assert_call(mgr,path+"open",{})
        self.confirm_sign(mgr,path,"publish",body)
        self.assert_call(op,"version/1/sign",{"sha":"old","confirmed":True},409)
        self.assert_call(op,path+"sign",dict(body,confirmed=True),409)
        self.assert_call(op,path+"open",{})
        self.assert_call(op,path+"consent",dict(body,confirmed=False,action="sign"),400)
        self.confirm_sign(op,path,"sign",body)
        self.assert_call(op,path+"sign",dict(body,confirmed=True),409)
        import server
        server.setup()
        new,old=[v for v in self.assert_call(mgr,"state")["versions"] if v["line"]=="A"]
        self.assertEqual([new["stage"],old["stage"]],["released","archived"])
        self.assertEqual([(r["uid"],r["sha"]) for r in new["assignments"] if r["signed_at"]],[("operator",sha)])
        self.assertEqual([r["uid"] for r in old["assignments"] if r["signed_at"]],["operator2"])
        self.assertEqual([e["action"] for e in new["events"]],["draft","checked","released","signed"])
        self.assertEqual(len(self.assert_call(op,"state")["versions"][0]["assignments"]),1)
        self.assert_call(tech,"version",upload_body(),409)

    def test_role_and_line_isolation(self):
        anonymous=Client()
        self.assert_call(anonymous,"state",status=401)
        tech,leadB,opB,mgr=[self.login(k) for k in ("tech","leadB","operatorB","manager")]
        self.assert_call(opB,"version",upload_body(),403)
        self.assert_call(leadB,"version/1/open",{},403)
        self.assertTrue(all(v["line"]=="B" for v in self.assert_call(opB,"state")["versions"]))
        data=(SAMPLES/"WI-018_v1.1.pdf").read_bytes()
        v=self.assert_call(tech,"version",upload_body(data,"B","1.1"))["id"]
        path=f"version/{v}/"
        self.assert_call(self.login("lead"),path+"open",{},403)
        self.assert_call(leadB,path+"open",{})
        sha={"sha":hashlib.sha256(data).hexdigest()}
        self.confirm_sign(leadB,path,"check",sha)
        self.assert_call(mgr,path+"open",{})
        self.confirm_sign(mgr,path,"publish",sha)
        self.assertEqual(len(self.assert_call(opB,"state")["versions"]),2)
        stale=opB.cookie
        self.assert_call(opB,"logout",{})
        opB.cookie=stale
        self.assert_call(opB,"state",status=401)

    def test_handwritten_receipt_abandon_retry_cc_and_export(self):
        import sqlite3
        import server
        sender=self.login("operator2")
        op=self.login("operator")
        cc=self.login("lead")
        stranger=self.login("operatorB")
        req=upload_body()|{"kind":"handover","title":"Shift handover","lot":"LOT-A-001","signers":["operator"]}
        vid=self.assert_call(sender,"version",req)["id"]
        path=f"version/{vid}/"
        sha=hashlib.sha256(PDF).hexdigest()
        meta={"sha":sha,"action":"sign","confirmed":True}
        self.assert_call(cc,path+"open",{},403)
        self.assert_call(op,path+"consent",meta,409)
        self.assert_call(op,path+"open",{})
        tok=self.assert_call(op,path+"consent",meta)["token"]
        payload={"sha":sha,"token":tok,"cc":["lead"],"strokes":[[[0.1,0.1],[0.25,0.66],[0.4,0.14]]]}
        self.assert_call(op,path+"sign",payload|{"strokes":[]},400)
        self.assert_call(op,path+"abandon",{"token":tok})
        self.assert_call(op,path+"sign",payload,409)
        self.assert_call(cc,path+"open",{},403)
        payload["token"]=self.assert_call(op,path+"consent",meta)["token"]
        self.assert_call(op,path+"sign",payload|{"cc":["operatorB"]},400)
        self.assert_call(op,"contacts",{"person":"lead","add":True})
        signed=self.assert_call(op,path+"sign",payload)
        self.assertEqual(signed,self.assert_call(op,path+"sign",payload))
        self.assert_call(op,"contacts",{"person":"lead","add":False})
        self.assert_call(op,path+"note",{"kind":"correction","note":"Clarification after signature"})
        state=self.assert_call(cc,"state")
        record=next(v for v in state["versions"] if v["id"]==vid)
        self.assertTrue(record["receipts"][0]["copied"])
        self.assertEqual(record["receipts"][0]["cc"],[{"recipient":"lead","emp":"2001"}])
        self.assertEqual(record["notes"][0]["kind"],"correction")
        rpath="receipt/"+str(signed["receipt"])
        self.assertEqual(self.assert_call(cc,rpath+"/ink")["strokes"],payload["strokes"])
        self.assertEqual(len(PdfReader(io.BytesIO(self.assert_call(cc,rpath+"/pdf"))).pages),3)
        self.assertEqual(self.assert_call(cc,path+"open",{}),PDF)
        self.assert_call(stranger,rpath+"/pdf",status=403)
        with server.connect() as db:
            with self.assertRaises(sqlite3.IntegrityError):db.execute("DELETE FROM receipts")
            with self.assertRaises(sqlite3.IntegrityError):db.execute("UPDATE receipts SET ink='[]'")

    def test_no_self_approval_and_all_business_roles_can_issue(self):
        for who in ("operator","tech","manager","lead","qa"):
            c=self.login(who)
            self.assert_call(c,"version",upload_body()|{"kind":"training","title":"Training","signers":["operator"]})
        lead=self.login("lead")
        v=self.assert_call(lead,"version",upload_body())["id"]
        self.assert_call(lead,f"version/{v}/open",{})
        self.assert_call(lead,f"version/{v}/consent",{"action":"check","confirmed":True,"sha":hashlib.sha256(PDF).hexdigest()},403)
