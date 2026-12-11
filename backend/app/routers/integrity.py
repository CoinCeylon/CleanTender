"""Account-scoped declarations and independent pre-bid eligibility reviews."""
from datetime import UTC,datetime,timedelta
from typing import Annotated
from fastapi import APIRouter,Depends,Query
from pydantic import BaseModel,ConfigDict,Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.errors import AppError,NotFoundError,ConflictError
from app.core.security import Principal,require_roles,ensure_can_view
from app.db.session import get_db
from app.models.integrity import Qualification
from app.models.tender import Tender
from app.schemas.common import to_utc
from app.services import tender_lifecycle as lifecycle,integrity,midnight_jobs
from app.core.config import settings

router=APIRouter(tags=['integrity'])
Db=Annotated[Session,Depends(get_db)]
Who=Annotated[Principal,Depends(require_roles('vendor','auditor','admin'))]
class Declaration(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True,extra='forbid')
    declaration:str=Field(min_length=10,max_length=4000)
    conflict_declaration:str=Field(min_length=5,max_length=2000)
class Decision(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True,extra='forbid')
    approved:bool
    reason:str=Field(min_length=5,max_length=2000)
    independent:bool

def output(q):
    return {k:getattr(q,k) for k in ('id','tender_id','vendor_id','declaration','conflict_declaration','status','submitted_at','reviewed_at','reviewer_id','review_note')}

def open_window(t):
    end=to_utc(t.bidding_end)-(midnight_jobs.cutoff() if settings.midnight_mode else timedelta(0))
    if t.status!='open' or datetime.now(UTC)>=end:
        raise ConflictError('qualification_closed','Qualification decisions close at the online bidding cutoff.')
    if not integrity.qualification_required(t):
        raise ConflictError('qualification_not_required','This tender does not require a v1.0.3 qualification review.')

def reviewer(who,t):
    return bool(who.user_id and who.role=='auditor' and who.user_id==t.assigned_auditor_id and who.user_id!=t.creator_id)

@router.get('/tenders/{tid}/qualifications')
def view(tid:int,db:Db,who:Who,offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100)):
    t=lifecycle.get_tender(db,tid);ensure_can_view(who,t)
    if not who.user_id: raise AppError(403,'account_required','Sign in with an account.')
    stmt=select(Qualification).where(Qualification.tender_id==tid)
    if who.role=='vendor': stmt=stmt.where(Qualification.vendor_id==who.user_id)
    elif not reviewer(who,t) and who.role!='admin': raise AppError(403,'qualification_private','Only the assigned auditor may review this queue.')
    return {'required':integrity.qualification_required(t),'can_review':reviewer(who,t),'items':[output(q) for q in db.scalars(stmt.order_by(Qualification.id.desc()).offset(offset).limit(limit))]}

@router.post('/tenders/{tid}/qualifications',status_code=201)
def declare(tid:int,body:Declaration,db:Db,who:Who):
    t=lifecycle.get_tender(db,tid,lock=True)
    if who.role!='vendor' or not who.user_id: raise AppError(403,'vendor_required','Only a supplier may declare qualifications.')
    open_window(t)
    if integrity.qualification_for(db,tid,who.user_id): raise ConflictError('declaration_exists','A declaration is already recorded; contact the assigned auditor if correction is necessary.')
    q=Qualification(tender_id=tid,vendor_id=who.user_id,**body.model_dump());db.add(q);db.commit();db.refresh(q);return output(q)

@router.post('/tenders/{tid}/qualifications/{qid}/review')
def review(tid:int,qid:int,body:Decision,db:Db,who:Who):
    t=lifecycle.get_tender(db,tid,lock=True)
    if not reviewer(who,t): raise AppError(403,'auditor_required','Only the assigned independent auditor may decide eligibility.')
    open_window(t)
    if not body.independent: raise AppError(400,'conflict_declaration_required','Confirm independence before deciding.')
    q=db.get(Qualification,qid)
    if not q or q.tender_id!=tid: raise NotFoundError('Qualification')
    if q.status!='pending': raise ConflictError('review_final','The recorded decision cannot be overwritten.')
    q.status='approved' if body.approved else 'rejected';q.review_note=body.reason;q.reviewed_at=datetime.now(UTC);q.reviewer_id=who.user_id
    db.commit();return output(q)

@router.get('/my/qualification-queue')
def queue(db:Db,who:Who,offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100)):
    if who.role!='auditor' or not who.user_id: raise AppError(403,'auditor_required','Only assigned auditors can access their review queue.')
    stmt=select(Qualification,Tender).join(Tender,Tender.id==Qualification.tender_id).where(Tender.assigned_auditor_id==who.user_id,Tender.creator_id!=who.user_id,Tender.status=='open',Tender.bidding_end>datetime.now(UTC)+(midnight_jobs.cutoff() if settings.midnight_mode else timedelta(0)),Qualification.status=='pending').order_by(Tender.bidding_end,Qualification.id).offset(offset).limit(limit)
    return [{'tender_id':t.id,'title':t.title,'qualification_id':q.id,'bidding_end':t.bidding_end} for q,t in db.execute(stmt)]
