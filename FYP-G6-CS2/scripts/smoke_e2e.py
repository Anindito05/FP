"""Service-level workflow smoke with fake persistence and fake companion LLM.

Exercises registration -> session -> normal turn -> crisis -> consent-first
escalation choice without requiring Neon credentials or real external services.
"""
import asyncio
import os
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET","smoke-test-secret-that-is-long-enough-123")
os.environ.setdefault("FIELD_ENCRYPTION_KEY","8V7V7RXHX2L1r4GzqPp4vR4crF0o8Q5NnOeY4qE2WzA=")
from datetime import datetime,timezone
from uuid import uuid4
from types import SimpleNamespace
from app.schemas import RegisterRequest,SessionCreate,MessageIn,EscalationResponse
from app.services import auth_service,chat_service,escalation_service
from app.models import Consent,ChatSession,User
from app.security import decode_token
from app.llm import LLMResult

class MemoryDB:
    def __init__(self):self.items=[];self.consent=None
    def add(self,item):
        self.items.append(item)
        if isinstance(item,User):
            if item.is_guest is None:item.is_guest=False
            if item.role is None:item.role="user"
        if isinstance(item,Consent) and item.type=="data_logging":self.consent=item
    async def scalar(self,statement,*_):
        sql=str(statement).lower()
        if "from consents" in sql:return self.consent
        return None
    async def scalars(self,*_):return SimpleNamespace(all=lambda:[])
    async def flush(self):
        for row in self.items:
            if getattr(row,"id",None) is None:row.id=uuid4()
            if isinstance(row,ChatSession):
                row.started_at=row.started_at or datetime.now(timezone.utc)
                row.message_count=row.message_count or 0
                row.status=row.status or "active"
        if self.consent is None:
            self.consent=Consent(user_id=next((x.id for x in self.items if getattr(x,"email",None)),None),type="data_logging",granted=True,version="1",created_at=datetime.now(timezone.utc))
    async def commit(self):pass

class FakeLLM:
    calls=0
    async def generate(self,*_,**__):
        self.calls+=1
        return LLMResult("That sounds like a rough day. Want to tell me what happened?")

async def main():
    db=MemoryDB()
    user=await auth_service.register(RegisterRequest(email="smoke@example.test",password="correct-horse-battery-staple",display_name="Smoke",accepted_terms=True),db)
    # Recover the persisted domain object from the in-memory unit-of-work.
    user=next(row for row in db.items if getattr(row,"email",None)==user.email)
    claims=decode_token(__import__("app.security",fromlist=["create_access_token"]).create_access_token(user.id,user.role),"access")
    assert claims["sub"]==str(user.id)
    session_out=await chat_service.start_session(user,SessionCreate(title="Smoke"),db)
    session=next(row for row in db.items if isinstance(row,ChatSession))
    assert str(session.id)==str(session_out.id)
    fake=FakeLLM();chat_service.build_llm_client=lambda _settings:fake
    chat_service.get_context=lambda *_: asyncio.sleep(0,result=[])
    normal=await chat_service.handle_message(user,session,MessageIn(content="I had a stressful day at work",client_msg_id="normal-1"),db)
    assert normal.route=="normal" and fake.calls==1
    crisis=await chat_service.handle_message(user,session,MessageIn(content="I intend to kill myself tonight",client_msg_id="crisis-1"),db)
    assert crisis.route=="crisis" and fake.calls==1 and crisis.escalation_offer
    accepted=await escalation_service.handle_choice(user,EscalationResponse(offer_id=crisis.escalation_offer.offer_id,choice="decline"),db,session)
    assert accepted.route=="crisis"
    print("PASS service workflow: register -> session -> normal fake-LLM turn -> scripted crisis -> escalation choice")
    print("PASS crisis invariant: companion called once for normal turn and not called for crisis turn")

if __name__=="__main__":asyncio.run(main())
