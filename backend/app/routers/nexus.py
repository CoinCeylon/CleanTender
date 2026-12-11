"""Authenticated workspace intelligence, durable alerts and collaboration."""
from datetime import datetime, UTC, timedelta
from hashlib import sha256
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, func, case, and_, or_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.security import public_tender_clause, is_private_tender
from app.core.errors import AppError, NotFoundError
from app.core.security import Principal, require_roles, get_current_user
from app.db.session import get_db
from app.models import Tender, BidIndex, Milestone, User, Delivery, Notification, BusinessProfile, ContractMessage, RelayJob, MidnightJob, AccountAudit, DeliveryAttachment, MilestoneSchedule
from app.routers.contracts import authorized, alerts
from app.services import readiness

router=APIRouter(tags=['workspace'])
Db=Annotated[Session,Depends(get_db)]
Who=Annotated[Principal,Depends(require_roles('buyer','vendor','auditor','admin'))]
Self=Annotated[User,Depends(get_current_user)]

def account(who):
    if who.user_id is None: raise AppError(403,'account_required','Sign in with an individual account.')
    return who.user_id

def scope(who):
    uid=account(who)
    if who.role=='buyer': return Tender.creator_id==uid
    if who.role=='auditor': return and_(public_tender_clause(),or_(Tender.assigned_auditor_id==uid,and_(Tender.assigned_auditor_id.is_(None),Tender.escrow_version==2,settings.auditor_user_id==uid)))
    if who.role=='vendor': return and_(public_tender_clause(),or_(Tender.winning_vendor_id==uid,Tender.id.in_(select(BidIndex.tender_id).where(BidIndex.vendor_id==uid))))
    return True

def phase_expr(now):
    return case((and_(Tender.status.in_(['open','reveal']),Tender.reveal_end<=now),'waiting'),(and_(Tender.status=='open',Tender.bidding_end<=now),'reveal'),else_=Tender.status)

@router.get('/my/analytics')
def analytics(db:Db,who:Who,days:int=Query(90,ge=7,le=365)):
    condition=scope(who); now=datetime.now(UTC); phase=phase_expr(now)
    counts=dict(db.execute(select(phase,func.count(Tender.id)).where(condition).group_by(phase)).all())
    award_scope=and_(condition,Tender.status.in_(['awarded','completed']))
    if who.role=='vendor': award_scope=and_(award_scope,Tender.winning_vendor_id==who.user_id)
    contract_count,award,budget=db.execute(select(func.count(Tender.id),func.coalesce(func.sum(Tender.winning_bid),0),func.coalesce(func.sum(Tender.budget_lovelace),0)).where(award_scope)).one()
    paid=db.scalar(select(func.coalesce(func.sum(Milestone.amount_lovelace),0)).join(Tender).where(award_scope,Milestone.status=='released')) or 0
    review=db.scalar(select(func.count(Milestone.id)).join(Tender).where(award_scope,Milestone.status=='approved',Milestone.auditor_approved_at.is_(None))) or 0
    start=now-timedelta(days=days)
    # SQL aggregation per time bucket, portable across PostgreSQL and SQLite. Creation and release use distinct, real timestamps.
    points=[]
    for i in range(6):
        lo=start+timedelta(days=days*i/6); hi=start+timedelta(days=days*(i+1)/6)
        created=db.scalar(select(func.count(Tender.id)).where(condition,Tender.created_at>=lo,Tender.created_at<hi)) or 0
        releases=db.scalar(select(func.coalesce(func.sum(Milestone.amount_lovelace),0)).join(Tender).where(award_scope,Milestone.status=='released',Milestone.released_at>=lo,Milestone.released_at<hi)) or 0
        points.append({'from':lo.date().isoformat(),'to':hi.date().isoformat(),'created':created,'paid':int(releases)})
    extra={}
    if who.role=='vendor':
        extra['linked_bids']=db.scalar(select(func.count(BidIndex.id)).where(BidIndex.vendor_id==who.user_id)) or 0
        extra['won']=contract_count
        extra['open_opportunities']=db.scalar(select(func.count(Tender.id)).where(phase=='open')) or 0
    if who.role=='admin':
        extra['active_users']=db.scalar(select(func.count(User.id)).where(User.is_active.is_(True))) or 0
        extra['failed_jobs']=(db.scalar(select(func.count(RelayJob.id)).where(RelayJob.status=='failed')) or 0)+(db.scalar(select(func.count(MidnightJob.id)).where(MidnightJob.status=='failed')) or 0)
    return {'phase_counts':counts,'contract_count':contract_count,'awarded_lovelace':int(award),'paid_lovelace':int(paid),'remaining_lovelace':max(0,int(award-paid)),'savings_lovelace':max(0,int(budget-award)),'pending_authorizations':review,'series':points,'extra':extra,'days':days,'as_of':now}

def collect(db,who):
    uid=account(who)
    rows=alerts(db,who)
    if who.role=='vendor':
        for m,t in db.execute(select(Milestone,Tender).join(Tender).where(Tender.winning_vendor_id==uid,Milestone.status=='released')):
            rows.append({'tender_id':t.id,'title':'Payment recorded','text':f'{t.title} · milestone {m.position+1} · {(m.amount_lovelace/1e6):g} ADA','href':f'/contracts/{t.id}#payments'})
    from app.services.outcomes import snapshot
    # Bounded historical refresh; only published/visible cancellations, or the owner's own draft.
    if who.role in ('buyer','vendor','auditor','admin'):
        condition = scope(who)
        for t in db.scalars(select(Tender).where(Tender.status=='cancelled',condition).order_by(Tender.updated_at.desc(),Tender.id.desc()).limit(100)):
            o=snapshot(db,t)
            title={'no_bids':'No bids submitted','no_reveals':'No bids revealed','no_valid_bids':'No eligible winning bid','no_winner':'No winning bid recorded','buyer_cancelled':'Cancelled by buyer','operator_cancelled':'Cancelled by operator','draft_cancelled':'Draft withdrawn'}.get(o['reason'],'Procurement cancelled')
            rows.append({'tender_id':t.id,'title':'Tender cancelled','text':f'{t.title} · {title}','href':f'/tenders/{t.id}','event_key':'cancellation'})
            if o['refund_state']=='recorded' and who.role in ('buyer','auditor','admin'):
                rows.append({'tender_id':t.id,'title':'Escrow refund recorded','text':f'{t.title} · Cardano refund reference available','href':f'/tenders/{t.id}#chain-history','event_key':o['refund_transaction']})
    # Stored per recipient, deduplicated across polls/worker runs. No secret or evidence content.
    ins=pg_insert if db.get_bind().dialect.name=='postgresql' else sqlite_insert
    for row in rows:
        key=sha256(f"{row['tender_id']}|{row['title']}|{row['text']}|{row.get('event_key','')}".encode()).hexdigest()
        q=ins(Notification).values(user_id=uid,event_key=key,title=row['title'],body=row['text'],href=row['href'],created_at=datetime.now(UTC))
        db.execute(q.on_conflict_do_nothing(index_elements=['user_id','event_key']))
    db.commit()

def out(n):
    return {'id':n.id,'title':n.title,'text':n.body,'href':n.href,'created_at':n.created_at,'read_at':n.read_at}

@router.get('/my/notifications')
def notifications(db:Db,who:Who,offset:int=Query(0,ge=0),limit:int=Query(30,ge=1,le=100)):
    uid=account(who);collect(db,who)
    q=Notification.user_id==uid
    unread=db.scalar(select(func.count(Notification.id)).where(q,Notification.read_at.is_(None))) or 0
    total=db.scalar(select(func.count(Notification.id)).where(q)) or 0
    rows=db.scalars(select(Notification).where(q).order_by(Notification.id.desc()).offset(offset).limit(limit)).all()
    return {'items':[out(n) for n in rows],'unread':unread,'total':total}

@router.post('/my/notifications/read-all')
def read_all(db:Db,who:Who):
    db.execute(update(Notification).where(Notification.user_id==account(who),Notification.read_at.is_(None)).values(read_at=datetime.now(UTC)));db.commit();return {'ok':True}

@router.post('/my/notifications/{nid}/read')
def read_one(nid:int,db:Db,who:Who):
    n=db.scalar(select(Notification).where(Notification.id==nid,Notification.user_id==account(who)))
    if not n: raise NotFoundError('Notification')
    if not n.read_at:n.read_at=datetime.now(UTC);db.commit()
    return out(n)

class ProfileIn(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    description:str=Field('',max_length=2000)
    registration:str=Field('',max_length=100)
    contact:str=Field('',max_length=180)
    specialty:str=Field('',max_length=180)
    website:str=Field('',max_length=300)

def profile_data(db,uid):
    p=db.get(BusinessProfile,uid) if uid else None
    return {k:getattr(p,k) if p else '' for k in ProfileIn.model_fields}

@router.get('/my/business-profile')
def get_profile(db:Db,user:Self):return profile_data(db,user.id)

@router.put('/my/business-profile')
def save_profile(body:ProfileIn,db:Db,user:Self):
    p=db.get(BusinessProfile,user.id)
    if not p:p=BusinessProfile(user_id=user.id);db.add(p)
    for k,v in body.model_dump().items():setattr(p,k,v)
    db.commit();return profile_data(db,user.id)

class MessageIn(BaseModel):
    model_config=ConfigDict(extra='forbid',str_strip_whitespace=True)
    body:str=Field(min_length=1,max_length=4000)

def message_out(m,u):return {'id':m.id,'body':m.body,'author':u.full_name,'role':u.role,'created_at':m.created_at}

@router.get('/contracts/{tid}/messages')
def messages(tid:int,db:Db,who:Who,before:int|None=None):
    authorized(db,tid,who)
    q=select(ContractMessage,User).join(User,User.id==ContractMessage.author_id).where(ContractMessage.tender_id==tid)
    if before:q=q.where(ContractMessage.id<before)
    return [message_out(m,u) for m,u in reversed(db.execute(q.order_by(ContractMessage.id.desc()).limit(50)).all())]

@router.post('/contracts/{tid}/messages',status_code=201)
def post_message(tid:int,body:MessageIn,db:Db,who:Who):
    authorized(db,tid,who);uid=account(who)
    m=ContractMessage(tender_id=tid,author_id=uid,body=body.body);db.add(m);db.commit();db.refresh(m);return message_out(m,db.get(User,uid))

@router.get('/admin/system-health')
def health(db:Db,who:Annotated[Principal,Depends(require_roles('admin'))]):
    account(who)
    midnight_status,midnight_detail=readiness.midnight_status()
    return {'profile':settings.profile,'services':[{'name':'API and database','status':'responding','detail':'Authenticated database request succeeded.'},{'name':'Worker','status':readiness.worker_status(),'detail':'Local heartbeat, not proof of chain finality.'},{'name':'Cardano Preprod','status':'configured' if settings.blockfrost_project_id else 'not configured','detail':'Live connectivity and balance not measured here.'},{'name':'Midnight','status':midnight_status,'detail':midnight_detail}],'relay_jobs':dict(db.execute(select(RelayJob.status,func.count(RelayJob.id)).group_by(RelayJob.status)).all()),'midnight_jobs':dict(db.execute(select(MidnightJob.status,func.count(MidnightJob.id)).group_by(MidnightJob.status)).all())}

@router.get('/admin/account-audit')
def audit_history(db:Db,who:Annotated[Principal,Depends(require_roles('admin'))],offset:int=Query(0,ge=0)):
    account(who)
    return [{'id':a.id,'target_id':a.target_id,'actor_id':a.actor_id,'action':a.action,'detail':a.detail,'created_at':a.created_at} for a in db.scalars(select(AccountAudit).order_by(AccountAudit.id.desc()).offset(offset).limit(50)).all()]


from fastapi.responses import Response
from urllib.parse import quote
from app.schemas.common import to_utc

@router.get('/contracts/{tid}/attachments/{aid}/download')
def download_attachment(tid:int,aid:int,db:Db,who:Who):
    authorized(db,tid,who)
    a=db.scalar(select(DeliveryAttachment).join(Delivery,Delivery.id==DeliveryAttachment.delivery_id).join(Milestone,Milestone.id==Delivery.milestone_id).where(DeliveryAttachment.id==aid,Milestone.tender_id==tid))
    if not a: raise NotFoundError('Attachment')
    return Response(a.content,media_type='application/octet-stream',headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(a.filename,safe=''),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})

class ScheduleIn(BaseModel):
    due_at:datetime

@router.put('/contracts/{tid}/milestones/{position}/schedule')
def plan_milestone(tid:int,position:int,body:ScheduleIn,db:Db,who:Who):
    t=authorized(db,tid,who,True)
    if who.role!='buyer' or t.status!='awarded': raise AppError(403,'buyer_required','Only the buyer can set an operational planning date.')
    m=db.scalar(select(Milestone).where(Milestone.tender_id==tid,Milestone.position==position))
    if not m:raise NotFoundError('Milestone')
    if m.status!='pending' or db.scalar(select(Delivery.id).where(Delivery.milestone_id==m.id).limit(1)):
        raise AppError(409,'schedule_locked','Planning date is locked after the first delivery.')
    if body.due_at.tzinfo is None or to_utc(body.due_at)<=datetime.now(UTC):raise AppError(422,'invalid_date','Provide a future date with a timezone.')
    p=db.get(MilestoneSchedule,m.id)
    if p: raise AppError(409,'schedule_locked','The first operational planning date is recorded; coordinate any changes in the conversation.')
    db.add(MilestoneSchedule(milestone_id=m.id,due_at=body.due_at));db.commit();return {'due_at':body.due_at}

@router.post('/admin/system-health/check-cardano')
def check_cardano(db:Db,who:Annotated[Principal,Depends(require_roles('admin'))]):
    account(who)
    from app.services.cardano import probe_auth
    return probe_auth()


@router.get('/public/award-summary')
def public_award_summary(db:Db):
    # Public aggregate only; no identities, drafts or private contract data.
    n, completed, budget, bid = db.execute(select(
        func.count(Tender.id),
        func.coalesce(func.sum(case((Tender.status=='completed',1),else_=0)),0),
        func.coalesce(func.sum(Tender.budget_lovelace),0),
        func.coalesce(func.sum(Tender.winning_bid),0),
    ).where(Tender.status.in_(['awarded','completed']),Tender.winning_bid.is_not(None))).one()
    return {'awards':n,'completed':int(completed),'budget_difference_lovelace':int(budget-bid)}
