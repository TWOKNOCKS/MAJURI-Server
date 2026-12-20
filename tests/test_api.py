import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
from uuid import uuid4
import unittest
import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient

from app.config import Settings
from app.guide import GuideService,OpenAIResponsesGuide,GuideReply
from app.main import create_app

DAY="2026-12-20"
# Container header for transport validation only; not claimed to be playable media.
BMFF=b"\x00\x00\x00\x18ftypisom\x00\x00\x00\x00isommp42"

class ApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.postgres_url=os.getenv("MAJURI_TEST_POSTGRES_URL")
        self.schema=None
        url="sqlite:///"+str(self.root/"test.sqlite3")
        if self.postgres_url:
            # Isolate each case in a disposable PostgreSQL schema.
            import psycopg
            from psycopg import sql
            self.schema="test_"+uuid4().hex
            with psycopg.connect(self.postgres_url,autocommit=True) as conn:
                conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(self.schema)))
            parts=urlsplit(self.postgres_url)
            query=dict(parse_qsl(parts.query));query["options"]="-csearch_path="+self.schema
            url=urlunsplit(parts._replace(query=urlencode(query)))
        cfg=Settings(environment="test",database_url=url,media_dir=self.root/"media",
                     public_base_url="http://testserver",data_key=Fernet.generate_key().decode(),
                     upload_limit_bytes=1024,rate_limit_enabled=False)
        self.app=create_app(cfg)
        self.client=TestClient(self.app)
        self.client.__enter__()
        self.a=self.guest();self.b=self.guest()

    def tearDown(self):
        self.client.__exit__(None,None,None)
        if self.schema:
            import psycopg
            from psycopg import sql
            with psycopg.connect(self.postgres_url,autocommit=True) as conn:
                conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(self.schema)))
        self.tmp.cleanup()

    def guest(self):
        r=self.client.post("/v1/auth/guest")
        self.assertEqual(201,r.status_code,r.text);return r.json()

    def h(self,auth=None):
        return {"Authorization":"Bearer "+(auth or self.a)["access_token"]}

    def call(self,method,path,auth=None,expected=200,**kw):
        headers=self.h(auth)
        headers.update(kw.pop("headers",{}))
        r=self.client.request(method,path,headers=headers,**kw)
        self.assertEqual(expected,r.status_code,f"{method} {path}: {r.text[:300]}")
        return r.json() if r.headers.get("content-type","").startswith("application/json") else r

    def mood(self,value="happy"):
        return self.call("PUT","/v1/moods/"+DAY,json={"local_date":DAY,"mood":value,"note":"private-mood"})

    def conversation(self,**kw):
        return self.call("POST","/v1/conversations",expected=201,json={"kind":"practice","topic":"opinion",
             "target":"팀원","local_date":DAY,"client_id":str(uuid4()),**kw})

    def letter(self,**kw):
        return self.call("POST","/v1/letters",expected=201,json={"local_date":DAY,"client_id":str(uuid4()),
             "format":"text","recipient":"가족","body":"고마워",**kw})

    def saved_letter(self,**kw):
        obj=self.letter(**kw)
        return self.call("POST",f"/v1/letters/{obj['id']}/save",json={"version":obj["version"]})

    def upload(self,auth=None):
        return self.call("POST","/v1/media?format=audio",auth,expected=201,content=BMFF,headers={"Content-Type":"audio/mp4"})

    def share(self,letter):
        return self.call("POST",f"/v1/letters/{letter['id']}/shares",expected=201,json={"confirm_share":True,"expires_in_hours":1})

    def test_01_health_and_openapi(self):
        self.assertEqual(self.client.get("/healthz").json()["status"],"ok")
        self.assertEqual(self.client.get("/readyz").json()["status"],"ready")
        schema=self.client.get("/openapi.json").json()
        self.assertIn("/v1/conversations/{conversation_id}/messages",schema["paths"])
        self.assertIn("HTTPBearer",schema["components"]["securitySchemes"])
        self.assertEqual("no-store",self.client.get("/v1/me").headers.get("cache-control"))
        self.assertEqual(401,self.client.get("/v1/me").status_code)

    def test_02_refresh_rotation_logout(self):
        rotated=self.client.post("/v1/auth/refresh",json={"refresh_token":self.a["refresh_token"]})
        self.assertEqual(200,rotated.status_code)
        new=rotated.json()
        self.call("GET","/v1/me",self.a,expected=401)
        self.assertEqual(401,self.client.post("/v1/auth/refresh",json={"refresh_token":self.a["refresh_token"]}).status_code)
        self.assertEqual(self.a["user"]["id"],self.call("GET","/v1/me",new)["id"])
        self.call("POST","/v1/auth/logout",new,expected=204)
        self.call("GET","/v1/me",new,expected=401)

    def test_03_mood_upsert_and_text_encryption(self):
        first=self.mood();second=self.mood("calm")
        self.assertEqual(first["id"],second["id"])
        self.assertEqual("calm",second["mood"])
        self.assertEqual(1,len(self.call("GET",f"/v1/moods?from_date={DAY}&to_date={DAY}")))
        self.call("GET","/v1/moods/"+DAY,self.b,expected=404)
        rt=self.app.state.runtime
        with rt.db.transaction() as db:
            row=db.one("SELECT * FROM moods WHERE id=?",(first["id"],))
            session=db.one("SELECT access_hash FROM sessions WHERE user_id=?",(self.a["user"]["id"],))
        self.assertNotIn("private-mood",row["note_enc"]);self.assertNotEqual("calm",row["mood_enc"])
        self.assertEqual("private-mood",rt.cipher.decrypt(row["note_enc"]))
        self.assertNotEqual(session["access_hash"],self.a["access_token"])

    def test_04_conversation_idempotency_and_finish(self):
        c=self.conversation();cid=c["id"];self.assertEqual(1,len(c["messages"]))
        data={"client_message_id":str(uuid4()),"text":"내 말을 들어줬으면 해."}
        path=f"/v1/conversations/{cid}/messages"
        first=self.call("POST",path,json=data)
        same=self.call("POST",path,json=data)
        self.assertEqual(first,same);self.assertEqual("local",first["messages"][1]["provider"])
        self.call("POST",path,expected=409,json={**data,"text":"다른 말"})
        self.call("GET",f"/v1/conversations/{cid}",self.b,expected=404)
        self.call("POST",f"/v1/conversations/{cid}/finish",expected=409,json={"reflection":data["text"],"version":0})
        finished=self.call("POST",f"/v1/conversations/{cid}/finish",json={"reflection":data["text"],"version":first["version"]})
        self.assertEqual("finished",finished["state"])
        self.call("POST",path,expected=409,json={"client_message_id":str(uuid4()),"text":"추가"})
        self.assertEqual(3,len(finished["messages"]))

    def test_05_provider_consent_and_revocation(self):
        self.call("POST","/v1/conversations",expected=403,json={"kind":"reflection","local_date":DAY,"external_ai":True})
        class Stub:
            def __init__(self): self.calls=0
            def reply(self,*args): self.calls+=1;return GuideReply("테스트 답변","openai")
        stub=Stub();self.app.state.runtime.guide.external=stub
        self.call("PUT","/v1/me/ai-consent",json={"allow_external_ai":True})
        c=self.call("POST","/v1/conversations",expected=201,json={"kind":"reflection","local_date":DAY,"external_ai":True})
        p=f"/v1/conversations/{c['id']}/messages"
        sent=self.call("POST",p,json={"client_message_id":str(uuid4()),"text":"오늘 힘들었어."})
        self.assertEqual("openai",sent["messages"][1]["provider"]);self.assertEqual(1,stub.calls)
        self.call("PUT","/v1/me/ai-consent",json={"allow_external_ai":False})
        sent=self.call("POST",p,json={"client_message_id":str(uuid4()),"text":"오늘도 이야기할래."})
        self.assertEqual("local",sent["messages"][1]["provider"]);self.assertEqual(1,stub.calls)

    def test_06_obvious_risk_stays_local(self):
        c=self.call("POST","/v1/conversations",expected=201,json={"kind":"reflection","local_date":DAY})
        result=self.call("POST",f"/v1/conversations/{c['id']}/messages",json={"client_message_id":str(uuid4()),"text":"죽고 싶어"})
        self.assertEqual("local",result["messages"][-1]["provider"])
        self.assertIn("안전",result["messages"][-1]["text"])

    def test_07_letter_versioning_and_empty_validation(self):
        l=self.letter(body="");cid=l["id"];p=f"/v1/letters/{cid}"
        self.call("POST",p+"/save",expected=422,json={"version":0})
        changed=self.call("PUT",p,json={"version":0,"format":"text","recipient":"엄마","body":"고마워요","local_date":DAY})
        self.assertEqual(1,changed["version"])
        self.call("PUT",p,expected=409,json={"version":0,"format":"text","body":"이전 버전","local_date":DAY})
        self.call("GET",p,self.b,expected=404)
        saved=self.call("POST",p+"/save",json={"version":1})
        self.assertEqual("saved",saved["status"])
        self.call("PUT",p,expected=409,json={"version":2,"format":"text","body":"수정","local_date":DAY})

    def test_08_share_confirmation_expiry_revocation_xss(self):
        draft=self.letter(body="<script>alert(1)</script>\n편지")
        pp=f"/v1/letters/{draft['id']}/shares"
        self.call("POST",pp,expected=409,json={"confirm_share":True})
        saved=self.call("POST",f"/v1/letters/{draft['id']}/save",json={"version":0})
        self.call("POST",pp,expected=422,json={"confirm_share":False})
        share=self.share(saved);raw=share["url"].rsplit("/",1)[1]
        public=self.client.get("/v1/public/shares/"+raw)
        self.assertEqual(200,public.status_code);self.assertNotIn("recipient",public.json())
        html=self.client.get("/s/"+raw)
        self.assertEqual(200,html.status_code);self.assertIn("&lt;script&gt;",html.text);self.assertNotIn("<script>alert",html.text)
        self.call("DELETE",pp+"/"+share["id"],expected=204)
        self.assertEqual(404,self.client.get("/s/"+raw).status_code)
        share2=self.share(saved);raw2=share2["url"].rsplit("/",1)[1]
        with self.app.state.runtime.db.transaction(write=True) as db:
            db.execute("UPDATE shares SET expires_at=? WHERE id=?",("2000-01-01T00:00:00.000000Z",share2["id"]))
        self.assertEqual(404,self.client.get("/v1/public/shares/"+raw2).status_code)

    def test_09_media_limits_access_and_cleanup(self):
        self.call("POST","/v1/media?format=audio",expected=415,content=b"not a media file",headers={"Content-Type":"audio/mp4"})
        self.call("POST","/v1/media?format=audio",expected=413,content=b"X"*1025,headers={"Content-Type":"audio/mp4"})
        media=self.upload()
        self.call("GET",f"/v1/media/{media['id']}",self.b,expected=404)
        self.call("POST","/v1/letters",self.b,expected=404,json={"format":"audio","media_id":media["id"],"local_date":DAY})
        l=self.saved_letter(format="audio",media_id=media["id"],body="")
        self.call("DELETE",f"/v1/media/{media['id']}",expected=409)
        file=self.call("GET",f"/v1/media/{media['id']}/content")
        self.assertEqual(BMFF,file.content)
        share=self.share(l);raw=share["url"].rsplit("/",1)[1]
        self.assertEqual(BMFF,self.client.get("/v1/public/shares/"+raw+"/media").content)
        self.call("DELETE",f"/v1/letters/{l['id']}",expected=204)
        self.assertEqual(404,self.client.get("/s/"+raw).status_code)
        self.assertEqual([],list((self.root/"media").glob("*.m4a")))

    def test_10_records_and_rest_idempotency(self):
        self.mood("angry");self.saved_letter()
        c=self.conversation()
        self.call("POST",f"/v1/conversations/{c['id']}/finish",json={"version":0,"reflection":"정리한 말"})
        rest={"client_id":str(uuid4()),"local_date":DAY,"duration_seconds":60}
        a=self.call("POST","/v1/rests",expected=201,json=rest)
        b=self.call("POST","/v1/rests",expected=201,json=rest)
        self.assertEqual(a,b)
        result=self.call("GET",f"/v1/records?from_date={DAY}&to_date={DAY}")
        self.assertEqual({"mood","letter","practice","rest"},{x["kind"] for x in result["records"]})
        self.assertNotIn("고마워",json.dumps(result,ensure_ascii=False))
        self.assertEqual([],self.call("GET",f"/v1/records?from_date={DAY}&to_date={DAY}",self.b)["records"])
        self.call("GET",f"/v1/records?from_date=2026-12-21&to_date={DAY}",expected=422)
        self.call("DELETE",f"/v1/rests/{a['id']}",expected=204)

    def test_11_delete_records_and_account(self):
        self.mood();media=self.upload();l=self.saved_letter(format="audio",media_id=media["id"],body="");share=self.share(l)
        self.call("DELETE","/v1/me/records",expected=422,json={"confirm_delete":False})
        self.call("DELETE","/v1/me/records",expected=204,json={"confirm_delete":True})
        self.call("GET","/v1/me")
        self.assertEqual([],self.call("GET",f"/v1/records?from_date={DAY}&to_date={DAY}")["records"])
        self.assertEqual(404,self.client.get("/s/"+share["url"].rsplit("/",1)[1]).status_code)
        self.assertEqual([],list((self.root/"media").iterdir()))
        self.call("DELETE","/v1/me",expected=204,json={"confirm_delete":True})
        self.call("GET","/v1/me",expected=401)
        self.call("GET","/v1/me",self.b)

    def test_12_validation_no_input_echo_and_body_limit(self):
        bad=self.client.put("/v1/me/ai-consent",headers=self.h(),json={"allow_external_ai":"SECRET-PERSONAL-TEXT"})
        self.assertEqual(422,bad.status_code)
        self.assertNotIn("SECRET-PERSONAL-TEXT",bad.text)
        self.call("POST","/v1/letters",expected=413,content=b'{' + (b' ' * 270000) + b'}',headers={"Content-Type":"application/json"})

    def test_13_external_provider_mock_contract(self):
        requests=[]
        def fake(req):
            requests.append(json.loads(req.content))
            return httpx.Response(200,json={"output":[{"type":"message","content":[{"type":"output_text","text":"한 문장으로 말해볼까?"}]}]})
        guide=OpenAIResponsesGuide("fake-test-key","test-model",transport=httpx.MockTransport(fake))
        result=guide.reply([{"role":"user","text":"표현을 연습할래"}],"practice","opinion")
        self.assertEqual("openai",result.provider)
        self.assertIs(False,requests[0]["store"]);self.assertEqual("test-model",requests[0]["model"])
        self.assertNotIn("user_id",requests[0]);self.assertNotIn("target",requests[0])
        def failure(req): return httpx.Response(500,json={"error":"service down"})
        fallback=GuideService(OpenAIResponsesGuide("fake-test-key","test-model",transport=httpx.MockTransport(failure)))
        self.assertEqual("local",fallback.reply([{"role":"user","text":"연습할래"}],"practice","opinion",allow_external=True).provider)

if __name__=="__main__":
    unittest.main()
