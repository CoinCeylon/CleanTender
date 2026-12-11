"""Private, paginated participation history. Never infer ownership from public bidder keys."""
from datetime import UTC, datetime
from typing import Annotated, Literal
from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func, or_, and_, delete, union_all, literal
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session
from app.core.security import Principal, require_roles, ensure_can_view
from app.core.security import public_tender_clause, is_private_tender
from app.core.errors import AppError
from app.core.config import settings
from app.db.session import get_db
from app.models import Tender, BidIndex, TenderBookmark, TenderQuestion, TenderVisit, MidnightJob, RelayJob, Milestone, Delivery, ChainEvent
from app.services import midnight_jobs, tender_lifecycle, chain_actions
from app.schemas.common import to_utc
from app.routers.nexus import phase_expr
from app.routers.contracts import alerts

router = APIRouter(tags=['participation'])
Db = Annotated[Session, Depends(get_db)]
Member = Annotated[Principal, Depends(require_roles('buyer','vendor','auditor','admin'))]
Vendor = Annotated[Principal, Depends(require_roles('vendor'))]
QuestionRole = Annotated[Principal, Depends(require_roles('buyer','vendor'))]


def uid(who):
    if who.user_id is None:
        raise AppError(403,'account_required','Sign in with an individual account.')
    return who.user_id


def phase(t, now):
    if t.status in ('open','reveal'):
        if now >= to_utc(t.reveal_end): return 'waiting'
        if now >= to_utc(t.bidding_end): return 'reveal'
    return t.status


def own_bid_state(db, b, t, now):
    p = phase(t, now)
    if p == 'cancelled': return 'cancelled'
    if p in ('awarded','completed'):
        if t.winning_vendor_id == b.vendor_id and t.winner_bidder_key == b.bidder_key: return 'won'
        return 'identity unresolved' if t.winner_bidder_key in (None,b.bidder_key) else 'not selected'
    if b.revealed_amount is not None and b.revealed_at is not None and to_utc(t.bidding_end) <= to_utc(b.revealed_at) <= now:
        return 'awaiting outcome' if p == 'waiting' else 'revealed'
    bid = midnight_jobs.job_state(db,t.id,b.bidder_key,'bid')['state']
    reveal = midnight_jobs.job_state(db,t.id,b.bidder_key,'reveal')['state']
    if reveal in ('pending','running'): return 'reveal queued'
    if bid in ('pending','running'): return 'bid queued'
    if p == 'waiting': return 'reveal not recorded'
    if reveal == 'failed': return 'reveal failed'
    if bid == 'failed': return 'bid failed'
    if p == 'reveal':
        if settings.midnight_mode and now >= to_utc(t.reveal_end)-midnight_jobs.cutoff(): return 'online reveal closed'
        return 'reveal required'
    return 'sealed'


def participation_record(db,t,user_id,now):
    bids=list(db.scalars(select(BidIndex).where(BidIndex.tender_id==t.id,BidIndex.vendor_id==user_id).order_by(BidIndex.id)))
    qs=db.execute(select(func.count(TenderQuestion.id),func.count(TenderQuestion.answer)).where(TenderQuestion.tender_id==t.id,TenderQuestion.author_id==user_id)).one()
    visit=db.get(TenderVisit,(user_id,t.id))
    states=[own_bid_state(db,b,t,now) for b in bids]
    # No prices, keys, commitments, job payloads, or other supplier identities in this projection.
    from app.services.outcomes import snapshot
    outcome = snapshot(db,t,now) if t.status == 'cancelled' else None
    return {'id':t.id,'title':t.title,'category':t.category,'phase':phase(t,now),'outcome':outcome,
            'bidding_end':to_utc(t.bidding_end),'reveal_end':to_utc(t.reveal_end),
            'bid_states':states,'questions':qs[0],'unanswered':qs[0]-qs[1],
            'saved':db.get(TenderBookmark,(user_id,t.id)) is not None,
            'viewed_at':to_utc(visit.viewed_at) if visit else None,
            'won':t.status in ('awarded','completed') and t.winning_vendor_id==user_id}


@router.get('/my/participation')
def participation(db:Db,who:Vendor,kind:Literal['all','bid','question','saved','viewed','won']='all',stage:Literal['all','open','reveal','waiting','awarded','completed','cancelled']='all',q:str=Query('',max_length=200),offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100)):
    user_id=uid(who);now=datetime.now(UTC)
    conditions={
        'bid':Tender.id.in_(select(BidIndex.tender_id).where(BidIndex.vendor_id==user_id)),
        'question':Tender.id.in_(select(TenderQuestion.tender_id).where(TenderQuestion.author_id==user_id)),
        'saved':Tender.id.in_(select(TenderBookmark.tender_id).where(TenderBookmark.user_id==user_id)),
        'viewed':Tender.id.in_(select(TenderVisit.tender_id).where(TenderVisit.user_id==user_id)),
        'won':and_(Tender.winning_vendor_id==user_id,Tender.status.in_(['awarded','completed'])),
    }
    condition=and_(public_tender_clause(),or_(*conditions.values()) if kind=='all' else conditions[kind])
    if stage!='all': condition=and_(condition,phase_expr(now)==stage)
    if q.strip(): condition=and_(condition,or_(Tender.title.icontains(q.strip(),autoescape=True),Tender.category.icontains(q.strip(),autoescape=True),Tender.id==int(q) if q.isascii() and q.isdigit() and len(q)<10 else False))
    total=db.scalar(select(func.count(Tender.id)).where(condition)) or 0
    order=(TenderVisit.viewed_at.desc(),Tender.id.desc()) if kind=='viewed' else (Tender.id.desc(),)
    stmt=select(Tender).where(condition)
    if kind=='viewed': stmt=stmt.join(TenderVisit,and_(TenderVisit.tender_id==Tender.id,TenderVisit.user_id==user_id))
    rows=db.scalars(stmt.order_by(*order).offset(offset).limit(limit)).all()
    return {'items':[participation_record(db,t,user_id,now) for t in rows],'total':total,'as_of':now}


@router.get('/my/participation/{tid}')
def participation_one(tid:int,db:Db,who:Vendor):
    t=tender_lifecycle.get_tender(db,tid);ensure_can_view(who,t)
    return participation_record(db,t,uid(who),datetime.now(UTC))


@router.put('/my/tender-visits/{tid}')
def record_visit(tid:int,db:Db,who:Vendor):
    t=tender_lifecycle.get_tender(db,tid);ensure_can_view(who,t)
    if is_private_tender(t): return {'recorded':False}
    insert=pg_insert if db.get_bind().dialect.name=='postgresql' else sqlite_insert
    stmt=insert(TenderVisit).values(user_id=uid(who),tender_id=tid,viewed_at=datetime.now(UTC))
    db.execute(stmt.on_conflict_do_update(index_elements=['user_id','tender_id'],set_={'viewed_at':stmt.excluded.viewed_at}));db.commit()
    return {'recorded':True}


@router.delete('/my/tender-visits')
def clear_visits(db:Db,who:Vendor):
    db.execute(delete(TenderVisit).where(TenderVisit.user_id==uid(who)));db.commit();return {'ok':True}


@router.get('/my/clarifications')
def clarification_history(db:Db,who:QuestionRole,state:Literal['all','unanswered','answered']='all',offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100)):
    user_id=uid(who);now=datetime.now(UTC)
    condition=and_(public_tender_clause(),Tender.creator_id==user_id if who.role=='buyer' else TenderQuestion.author_id==user_id)
    if state!='all': condition=and_(condition,TenderQuestion.answer.is_(None) if state=='unanswered' else TenderQuestion.answer.is_not(None))
    stmt=select(TenderQuestion,Tender).join(Tender,Tender.id==TenderQuestion.tender_id).where(condition)
    total=db.scalar(select(func.count(TenderQuestion.id)).join(Tender,Tender.id==TenderQuestion.tender_id).where(condition)) or 0
    return {'total':total,'items':[{'id':question.id,'tender_id':t.id,'title':t.title,'question':question.question,'answer':question.answer,'created_at':to_utc(question.created_at),'answered_at':to_utc(question.answered_at) if question.answered_at else None,'open':phase(t,now)=='open'} for question,t in db.execute(stmt.order_by(TenderQuestion.id.desc()).offset(offset).limit(limit))]}


@router.get('/my/action-centre')
def action_centre(db:Db,who:Member):
    user_id=uid(who);now=datetime.now(UTC);result=[]
    def add(t,title,href,deadline=None,detail=None):
        result.append({'tender_id':t.id,'title':title,'text':detail or t.title,'href':href,'deadline':deadline})
    # Existing contract tasks, but not historical awards or losing outcomes.
    for a in alerts(db,who):
        if a['title'] in ('Award recorded','Bid not selected','Reveal your bid','Supplier clarification pending','Clarification answered','Supplier eligibility approved','Supplier eligibility rejected'): continue
        if a['title']=='Open contract concern': a['href']=f"/contracts/{a['tender_id']}#issues"
        result.append({**a,'deadline':None})
    if who.role=='buyer':
        for t in db.scalars(select(Tender).where(Tender.creator_id==user_id,Tender.status=='reveal',Tender.reveal_end<=now)):
            if chain_actions.escrow_is_real(db,t) and chain_actions.no_winner(db,t) and not chain_actions.finality_pending(db,t):
                state=chain_actions.state_of(db,t,'refund').state
                if state=='idle': add(t,'Review no-winner escrow',f'/tenders/{t.id}#tender-actions',detail=t.title+' · confirm finality and refund eligibility')
                if state=='failed': add(t,'Refund needs operator review',f'/tenders/{t.id}#tender-actions')
        for t in db.scalars(select(Tender).where(Tender.creator_id==user_id,Tender.status=='draft')):
            add(t,'Review / publish draft',f'/tenders/{t.id}#tender-actions')
        for t in db.scalars(select(Tender).where(Tender.creator_id==user_id,Tender.status=='open',Tender.bidding_end>now,Tender.id.in_(select(TenderQuestion.tender_id).where(TenderQuestion.answer.is_(None))))):
            add(t,'Answer supplier questions',f'/tenders/{t.id}#clarifications',to_utc(t.bidding_end))
    if who.role=='vendor':
        for b,t in db.execute(select(BidIndex,Tender).join(Tender,Tender.id==BidIndex.tender_id).where(BidIndex.vendor_id==user_id,Tender.status.in_(['open','reveal']))):
            state=own_bid_state(db,b,t,now)
            if state in ('reveal required','reveal failed','bid failed'):
                deadline=to_utc(t.bidding_end if state=='bid failed' else t.reveal_end)
                if settings.midnight_mode: deadline-=midnight_jobs.cutoff()
                if now<deadline: add(t,{'reveal required':'Reveal your bid','reveal failed':'Review failed reveal','bid failed':'Review failed submission'}[state],f'/tenders/{t.id}#tender-actions',deadline)
        for m,t in db.execute(select(Milestone,Tender).join(Tender,Tender.id==Milestone.tender_id).where(Tender.winning_vendor_id==user_id,Tender.status=='awarded',Milestone.status=='pending',~Milestone.id.in_(select(Delivery.milestone_id)))):
            add(t,'Submit milestone deliverable',f'/contracts/{t.id}#milestone-{m.position}',detail=f'{t.title} · milestone {m.position+1}')
    if who.role=='auditor' and settings.auditor_user_id==user_id:
        for m,t in db.execute(select(Milestone,Tender).join(Tender,Tender.id==Milestone.tender_id).where(Tender.status=='awarded',Tender.escrow_version==2,Tender.assigned_auditor_id.is_(None),Tender.creator_id!=user_id,Milestone.status=='approved',Milestone.auditor_approved_at.is_(None))):
            add(t,'Independent review required',f'/tenders/{t.id}#milestones',detail=f'{t.title} · milestone {m.position+1}')
    if who.role=='admin':
        for t in db.scalars(select(Tender).where(or_(Tender.id.in_(select(RelayJob.tender_id).where(RelayJob.status=='failed')),Tender.id.in_(select(MidnightJob.tender_id).where(MidnightJob.status=='failed'))))):
            add(t,'Inspect recorded failed job',f'/dashboard/admin#automation',detail=t.title+' · reconcile before retry')
    # Preserve distinct milestone tasks, deduplicate repeated bid tasks for the same tender.
    unique={ (x['tender_id'],x['title'],x['text'],x['href']):x for x in result }
    rows=sorted(unique.values(),key=lambda x:(x['deadline'] is None,x['deadline'] or now,x['tender_id']))
    return {'items':rows,'total':len(rows)}


@router.get('/admin/job-directory')
def job_directory(db:Db,who:Annotated[Principal,Depends(require_roles('admin'))],state:Literal['all','pending','running','done','failed']='all',tender_id:int|None=Query(None,ge=1),offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100)):
    uid(who)
    combined=union_all(select(RelayJob.id.label('id'),RelayJob.tender_id,literal('Cardano relay').label('kind'),RelayJob.status,RelayJob.attempts,RelayJob.updated_at),select(MidnightJob.id,MidnightJob.tender_id,MidnightJob.kind,MidnightJob.status,MidnightJob.attempts,MidnightJob.updated_at)).subquery()
    stmt=select(combined,Tender.title).join(Tender,Tender.id==combined.c.tender_id)
    if state!='all': stmt=stmt.where(combined.c.status==state)
    if tender_id: stmt=stmt.where(combined.c.tender_id==tender_id)
    total=db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows=db.execute(stmt.order_by(combined.c.updated_at.desc(),combined.c.kind,combined.c.id.desc()).offset(offset).limit(limit)).mappings()
    return {'total':total,'items':[dict(r) for r in rows]}


@router.get('/my/chain-activity')
def chain_activity(db:Db,who:Annotated[Principal,Depends(require_roles('admin','auditor'))],offset:int=Query(0,ge=0),limit:int=Query(20,ge=1,le=100)):
    user_id=uid(who);now=datetime.now(UTC)
    condition=True if who.role=='admin' else and_(public_tender_clause(),or_(Tender.assigned_auditor_id==user_id,and_(Tender.assigned_auditor_id.is_(None),Tender.escrow_version==2,settings.auditor_user_id==user_id)))
    # Never surface prematurely observed reveal events or internal payloads.
    safe=or_(ChainEvent.event_type!='bid_revealed',and_(Tender.bidding_end<=now,ChainEvent.observed_at>=Tender.bidding_end))
    stmt=select(ChainEvent,Tender).join(Tender,Tender.id==ChainEvent.tender_id).where(condition,safe)
    total=db.scalar(select(func.count(ChainEvent.id)).join(Tender,Tender.id==ChainEvent.tender_id).where(condition,safe)) or 0
    return {'total':total,'items':[{'id':e.id,'tender_id':t.id,'title':t.title,'chain':e.chain,'event_type':e.event_type,'observed_at':to_utc(e.observed_at),'reference':e.tx_hash,'published':not is_private_tender(t)} for e,t in db.execute(stmt.order_by(ChainEvent.observed_at.desc(),ChainEvent.id.desc()).offset(offset).limit(limit))]}
