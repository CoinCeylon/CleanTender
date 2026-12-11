"""Restricted post-award collaboration and user-specific outcomes."""
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import PurePath
from typing import Annotated
from urllib.parse import quote
from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.security import public_tender_clause, is_private_tender
from app.core.errors import AppError, NotFoundError
from app.core.security import Principal, get_principal, require_roles
from app.db.session import get_db
from app.models.bid_index import BidIndex
from app.models.delivery import Delivery, ContractIssue
from app.models.milestone import Milestone
from app.models.nexus import DeliveryAttachment, MilestoneSchedule
from app.models.tender import Tender
from app.models.user import User
from app.services import tender_lifecycle as lifecycle
from app.services.contracts import participant
from app.schemas.common import to_utc

router = APIRouter(tags=['contracts'])
Db = Annotated[Session, Depends(get_db)]
Who = Annotated[Principal, Depends(require_roles('buyer','vendor','auditor','admin'))]


def authorized(db, tid, who, lock=False):
    t = lifecycle.get_tender(db, tid, lock=lock)
    if not participant(who, t):
        raise AppError(403, 'contract_private', 'This contract workspace is restricted to its authorized participants.')
    return t


def profile(db, uid):
    u = db.get(User, uid) if uid else None
    return {'name':u.full_name, 'organization':u.organization, 'email':u.email} if u else None


def validate_evidence(filename, data):
    # Download-only allowlist and type checks. Not a malware scanner.
    from app.services.storage import ALLOWED
    ext=filename.rsplit('.',1)[-1].lower() if '.' in filename else ''
    if ext=='txt':
        try: data.decode('utf-8')
        except UnicodeDecodeError: raise AppError(415,'unsupported_media_type','Text evidence must be UTF-8.')
        if b'\x00' in data: raise AppError(415,'unsupported_media_type','Binary data is not text evidence.')
    elif ext not in ALLOWED or not data.startswith(ALLOWED[ext][1]):
        raise AppError(415,'unsupported_media_type','Use PDF, PNG, JPEG, DOCX or UTF-8 TXT evidence with matching content.')
    if not data: raise AppError(400,'empty_file','Evidence file is empty.')
    if ext=="docx":
        from io import BytesIO
        from app.services.storage import validate_docx
        validate_docx(BytesIO(data))

def delivery_out(d,db=None):
    result= {'id':d.id, 'summary':d.summary, 'filename':d.filename, 'sha256':d.sha256, 'status':d.status, 'feedback':d.feedback, 'submitted_at':d.submitted_at}
    result['attachments']=[{'id':a.id,'filename':a.filename,'sha256':a.sha256,'size_bytes':a.size_bytes} for a in db.scalars(select(DeliveryAttachment).where(DeliveryAttachment.delivery_id==d.id)).all()] if db else []
    return result


def issue_out(i):
    return {'id':i.id,'tender_id':i.tender_id,'reason':i.reason,'status':i.status,'resolution':i.resolution,'created_at':i.created_at,'formal_dispute':i.formal_dispute,'reporter_id':i.reporter_id,'resolved_at':i.resolved_at,'resolved_by':i.resolved_by}


def contract_out(db,t):
    paid = sum(m.amount_lovelace for m in t.milestones if m.status=='released')
    return {'id':t.id,'title':t.title,'status':t.status,'budget_lovelace':t.budget_lovelace,'winning_bid':t.winning_bid,'paid':paid,'remaining':max(0,(t.winning_bid or 0)-paid),'supplier':profile(db,t.winning_vendor_id),'buyer':profile(db,t.creator_id),'payout_key':t.winner_payout_key,'award_tx':t.awarded_tx}

@router.get('/contracts')
def list_contracts(db:Db, who:Who):
    if not who.user_id: raise AppError(403,'account_required','Sign in with an account.')
    condition = {'buyer':Tender.creator_id==who.user_id,'vendor':Tender.winning_vendor_id==who.user_id,'auditor':Tender.assigned_auditor_id==who.user_id,'admin':True}[who.role]
    return [contract_out(db,t) for t in db.scalars(select(Tender).where(Tender.status.in_(['awarded','completed']),condition).order_by(Tender.id.desc())).all()]

@router.get('/contracts/{tid}')
def contract_detail(tid:int, db:Db, who:Who):
    t=authorized(db,tid,who)
    result=contract_out(db,t)
    from app.routers.nexus import profile_data
    result['supplier_profile']=profile_data(db,t.winning_vendor_id)
    result['buyer_profile']=profile_data(db,t.creator_id)
    result['can_submit']=who.role=='vendor' and who.user_id==t.winning_vendor_id and t.status=='awarded'
    result['can_review']=who.role=='buyer' and who.user_id==t.creator_id and t.status=='awarded'
    result['escrow_version']=t.escrow_version
    result['can_audit']=who.role=='auditor' and who.user_id==t.assigned_auditor_id and who.user_id!=t.creator_id and t.status=='awarded' and t.escrow_version==2
    result['milestones']=[{'position':m.position,'status':m.status,'amount_lovelace':m.amount_lovelace,'audit_approved':bool(m.auditor_approved_at),'review_note':m.review_note,'due_at':schedule.due_at if (schedule:=db.get(MilestoneSchedule,m.id)) else None,'approved_at':m.approved_at,'released_at':m.released_at,'release_tx':m.release_tx,'deliveries':[delivery_out(d,db) for d in db.scalars(select(Delivery).where(Delivery.milestone_id==m.id).order_by(Delivery.id.desc())).all()]} for m in t.milestones]
    from app.services.integrity import payment_held
    result['payment_held']=payment_held(db,tid)
    result['issues']=[issue_out(i) for i in db.scalars(select(ContractIssue).where(ContractIssue.tender_id==tid).order_by(ContractIssue.id.desc())).all()]
    return result

@router.get('/my/bid-outcomes')
def outcomes(db:Db, who:Annotated[Principal,Depends(require_roles('vendor'))]):
    result=[]
    for b,t in db.execute(select(BidIndex,Tender).join(Tender,Tender.id==BidIndex.tender_id).where(BidIndex.vendor_id==who.user_id).order_by(Tender.id.desc())):
        state='sealed' if b.revealed_amount is None else 'revealed'
        if t.status in ('awarded','completed'):
            state='won' if t.winner_bidder_key==b.bidder_key and t.winning_vendor_id==who.user_id else 'identity unresolved' if t.winner_bidder_key in (None,b.bidder_key) else 'not selected'
        elif t.status=='cancelled': state='cancelled'
        elif datetime.now(UTC)>=to_utc(t.reveal_end): state='awaiting outcome' if b.revealed_amount is not None else 'reveal not recorded'
        result.append({'tender_id':t.id,'title':t.title,'state':state,'bidding_end':t.bidding_end,'reveal_end':t.reveal_end})
    return result

@router.post('/contracts/{tid}/milestones/{position}/deliveries',status_code=201)
def submit_delivery(tid:int,position:int,db:Db,who:Who,summary:Annotated[str,Form(min_length=5,max_length=4000)],file:Annotated[UploadFile|None,File()]=None,files:Annotated[list[UploadFile]|None,File()]=None):
    t=authorized(db,tid,who,True)
    if who.role!='vendor' or who.user_id!=t.winning_vendor_id or t.status!='awarded': raise AppError(403,'vendor_required','Only the winning supplier may submit work.')
    m=lifecycle._get_milestone(t,position)
    if m.status!='pending': raise AppError(409,'review_locked','This milestone is already approved or paid.')
    latest=db.scalar(select(Delivery).where(Delivery.milestone_id==m.id).order_by(Delivery.id.desc()).limit(1))
    if latest and latest.status=='submitted': raise AppError(409,'awaiting_review','Wait for the buyer to review the current submission.')
    if len(summary.strip())<5: raise AppError(400,'summary_required','Describe your delivery.')
    data=None; name=None
    if file:
        data=file.file.read(5*1024*1024+1)
        if len(data)>5*1024*1024: raise AppError(413,'file_size','Evidence files must be at most 5 MiB.')
        name=PurePath((file.filename or 'evidence').replace('\\','/')).name[:200]
        validate_evidence(name,data)
    extras=files or []
    if len(extras)+(1 if file else 0)>5: raise AppError(400,'too_many_files','Attach at most five files.')
    extra_data=[]
    total=len(data or b'')
    for item in extras:
        chunk=item.file.read(5*1024*1024+1)
        total+=len(chunk)
        if len(chunk)>5*1024*1024 or total>15*1024*1024: raise AppError(413,'file_size','Each evidence file may be at most 5 MiB, 15 MiB per delivery.')
        filename=PurePath((item.filename or 'evidence').replace('\\','/')).name[:200]
        validate_evidence(filename,chunk)
        extra_data.append((filename,chunk))
    d=Delivery(milestone_id=m.id,vendor_id=who.user_id,summary=summary.strip(),filename=name,content=data,sha256=sha256(data).hexdigest() if data is not None else None)
    db.add(d);db.flush()
    for filename,chunk in extra_data: db.add(DeliveryAttachment(delivery_id=d.id,filename=filename,sha256=sha256(chunk).hexdigest(),size_bytes=len(chunk),content=chunk))
    db.commit();db.refresh(d);return delivery_out(d,db)

@router.get('/contracts/{tid}/deliveries/{did}/download')
def evidence(tid:int,did:int,db:Db,who:Who):
    authorized(db,tid,who)
    d=db.scalar(select(Delivery).join(Milestone).where(Delivery.id==did,Milestone.tender_id==tid))
    if not d or d.content is None: raise NotFoundError('Evidence')
    return Response(d.content,media_type='application/octet-stream',headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(d.filename or 'evidence',safe=''),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

class Note(BaseModel):
    model_config=ConfigDict(str_strip_whitespace=True,extra='forbid')
    reason:str=Field(min_length=5,max_length=2000)

@router.post('/contracts/{tid}/milestones/{position}/return')
def return_delivery(tid:int,position:int,body:Note,db:Db,who:Who):
    t=authorized(db,tid,who,True)
    if who.role!='buyer' or t.status!='awarded': raise AppError(403,'buyer_required','Only the buyer may return a delivery.')
    m=lifecycle._get_milestone(t,position)
    d=db.scalar(select(Delivery).where(Delivery.milestone_id==m.id).order_by(Delivery.id.desc()).limit(1))
    if m.status!='pending' or not d or d.status!='submitted': raise AppError(409,'review_locked','No pending delivery to return.')
    d.status='returned';d.feedback=body.reason;db.commit();return delivery_out(d,db)

class IssueNote(Note):
    formal_dispute:bool=False

@router.post('/contracts/{tid}/issues',status_code=201)
def report(tid:int,body:IssueNote,db:Db,who:Who):
    t=authorized(db,tid,who,True)
    if who.role=='admin': raise AppError(403,'participant_required','Only contract participants may submit a concern.')
    if body.formal_dispute and t.status!='awarded': raise AppError(409,'contract_closed','Formal disputes can hold only active contracts.')
    i=ContractIssue(tender_id=tid,reporter_id=who.user_id,reason=body.reason,formal_dispute=body.formal_dispute);db.add(i);db.commit();db.refresh(i);return issue_out(i)

@router.post('/contracts/{tid}/issues/{iid}/resolve')
def resolve(tid:int,iid:int,body:Note,db:Db,who:Who):
    authorized(db,tid,who,True)
    if who.role!='admin': raise AppError(403,'admin_required','Only an administrator may record issue resolution.')
    i=db.get(ContractIssue,iid)
    if not i or i.tender_id!=tid: raise NotFoundError('Issue')
    if i.status!='open': raise AppError(409,'already_resolved','Issue already resolved.')
    i.status='resolved';i.resolution=body.reason;i.resolved_by=who.user_id;i.resolved_at=datetime.now(UTC);db.commit();return issue_out(i)

@router.get('/internal/guide/{role}')
def private_guide(role:str,who:Annotated[Principal,Depends(get_principal)]):
    if role not in ('admin','auditor') or role!=who.role or not who.user_id: raise AppError(403,'guide_private','This guide is restricted to authorized accounts.')
    if role=='admin':
        return {'title':'Administrator operating manual','steps':[{'title':'Check service readiness','text':'Review Automation and recorded jobs. Run doctor.py and operator preflight on the host; API readiness is not proof of network readiness.'},{'title':'Manage accounts','text':'Provision individual accounts, review history, and suspend only when responsibilities are resolved.'},{'title':'Monitor contracts and concerns','text':'Open Contracts, inspect recorded awards and evidence, and record issue resolutions without overriding buyer or auditor approval.'},{'title':'Recover uncertain operations','text':'Inspect logs, journal, wallet collateral and chain state before retrying. Never clear chain volumes or reset a database to recover a payment.'},{'title':'Keep demo access local','text':'Use dedicated testnet wallets. Disable shared demo accounts for public deployment.'}]}
    return {'title':'Independent auditor manual','steps':[{'title':'Find assigned work','text':'Use Approval queue or Contracts to review assigned tenders.'},{'title':'Inspect evidence','text':'Review supplier delivery, buyer acceptance and contract terms independently.'},{'title':'Authorize or request changes','text':'Authorize only eligible buyer-approved milestones; return incorrect work with a reason. Do not include confidential information in public milestone feedback.'},{'title':'Verify payment','text':'Inspect Activity and transaction references. An authorization is not payment confirmation.'}]}

@router.get('/my/workspace-alerts')
def alerts(db:Db,who:Who):
    """Derived current tasks, not a persistent notification/read-receipt service."""
    result=[]
    def add(t,title,text,href,event_key=''):
        result.append({'tender_id':t.id,'title':title,'text':text,'href':href,'event_key':event_key})
    if who.role=='vendor':
        now=datetime.now(UTC)
        for b,t in db.execute(select(BidIndex,Tender).join(Tender,Tender.id==BidIndex.tender_id).where(BidIndex.vendor_id==who.user_id)):
            if t.status in ('open','reveal') and to_utc(t.bidding_end)<=now<to_utc(t.reveal_end) and b.revealed_amount is None:
                from app.routers.workspace import own_bid_state
                if own_bid_state(db,b,t,now) in ('reveal required','reveal failed'):
                    from app.core.config import settings
                    from app.services import midnight_jobs
                    deadline=to_utc(t.reveal_end)-(midnight_jobs.cutoff() if settings.midnight_mode else timedelta(0))
                    add(t,'Reveal your bid',t.title+' · deadline '+deadline.isoformat(),f'/tenders/{t.id}#tender-actions')
            elif t.status in ('awarded','completed'):
                if t.winning_vendor_id==who.user_id and b.bidder_key==t.winner_bidder_key: add(t,'Award recorded',t.title,f'/contracts/{t.id}')
                elif t.winner_bidder_key and t.winner_bidder_key!=b.bidder_key: add(t,'Bid not selected',t.title,f'/tenders/{t.id}')
    conditions={'buyer':Tender.creator_id==who.user_id,'vendor':Tender.winning_vendor_id==who.user_id,'auditor':Tender.assigned_auditor_id==who.user_id,'admin':True}
    if not who.user_id: raise AppError(403,'account_required','Sign in with an account.')
    from app.services.integrity import payment_held
    for t in db.scalars(select(Tender).where(Tender.status=='awarded',conditions[who.role])).all():
        held=payment_held(db,t.id)
        if held: add(t,'Formal dispute — payment hold',t.title,f'/contracts/{t.id}#issues')
        for m in t.milestones:
            latest=db.scalar(select(Delivery).where(Delivery.milestone_id==m.id).order_by(Delivery.id.desc()).limit(1))
            if who.role=='buyer' and m.status=='pending' and latest and latest.status=='submitted': add(t,'Delivery ready for review',f'{t.title} · milestone {m.position+1}',f'/contracts/{t.id}#milestone-{m.position}',str(latest.id))
            if who.role=='buyer' and m.status=='approved' and m.auditor_approved_at and not held: add(t,'Payment authorized',f'{t.title} · milestone {m.position+1}',f'/tenders/{t.id}#milestones')
            if who.role=='auditor' and t.escrow_version==2 and t.creator_id!=who.user_id and m.status=='approved' and not m.auditor_approved_at: add(t,'Independent review required',f'{t.title} · milestone {m.position+1}',f'/contracts/{t.id}#milestone-{m.position}')
            if who.role=='vendor' and m.status=='pending' and latest and latest.status=='returned': add(t,'Delivery returned for changes',f'{t.title} · milestone {m.position+1}',f'/contracts/{t.id}#milestone-{m.position}',str(latest.id))
        if who.role=='admin' and db.scalar(select(ContractIssue.id).where(ContractIssue.tender_id==t.id,ContractIssue.status=='open').limit(1)): add(t,'Open contract concern',t.title,f'/contracts/{t.id}')
    from app.models.integrity import Qualification
    from app.core.config import settings
    from app.services import midnight_jobs
    cutoff=datetime.now(UTC)+(midnight_jobs.cutoff() if settings.midnight_mode else timedelta(0))
    if who.role=='auditor':
        for q,t in db.execute(select(Qualification,Tender).join(Tender,Tender.id==Qualification.tender_id).where(Tender.assigned_auditor_id==who.user_id,Tender.creator_id!=who.user_id,Tender.status=='open',Tender.bidding_end>cutoff,Qualification.status=='pending')):
            add(t,'Supplier qualification review',t.title,f'/tenders/{t.id}#qualifications',str(q.id))
    elif who.role=='vendor':
        for q,t in db.execute(select(Qualification,Tender).join(Tender,Tender.id==Qualification.tender_id).where(Qualification.vendor_id==who.user_id,Qualification.status.in_(['approved','rejected']),public_tender_clause())):
            add(t,'Supplier eligibility '+q.status,t.title,f'/tenders/{t.id}#qualifications',str(q.id))
    from app.models.apex import TenderQuestion
    if who.role == 'buyer':
        for t in db.scalars(select(Tender).where(Tender.creator_id==who.user_id,Tender.status=='open',Tender.bidding_end>datetime.now(UTC),Tender.id.in_(select(TenderQuestion.tender_id).where(TenderQuestion.answer.is_(None))))):
            add(t,'Supplier clarification pending',t.title,f'/tenders/{t.id}#clarifications')
    elif who.role == 'vendor':
        for q,t in db.execute(select(TenderQuestion,Tender).join(Tender,Tender.id==TenderQuestion.tender_id).where(TenderQuestion.author_id==who.user_id,TenderQuestion.answered_at.is_not(None),public_tender_clause())):
            add(t,'Clarification answered',t.title,f'/tenders/{t.id}#clarification-{q.id}',str(q.id))
    return result
