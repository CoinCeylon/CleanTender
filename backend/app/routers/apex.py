"""Public, equally available clarifications and private, account-scoped bookmarks."""
from datetime import UTC, datetime
from typing import Annotated
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import select, delete, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.security import public_tender_clause, is_private_tender
from app.core.errors import AppError
from app.core.security import Principal, get_principal, require_roles, ensure_can_view
from app.db.session import get_db
from app.models.apex import TenderBookmark, TenderQuestion
from app.models.tender import Tender
from app.schemas.tender import TenderOut
from app.schemas.common import to_utc
from app.services.tender_lifecycle import get_tender

router = APIRouter(tags=['discovery'])
Db = Annotated[Session, Depends(get_db)]
Viewer = Annotated[Principal, Depends(get_principal)]
Member = Annotated[Principal, Depends(require_roles('buyer','vendor','auditor','admin'))]
Vendor = Annotated[Principal, Depends(require_roles('vendor'))]
Buyer = Annotated[Principal, Depends(require_roles('buyer'))]

class TextBody(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=5, max_length=3000)]

class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    question: str
    answer: str | None
    created_at: datetime
    answered_at: datetime | None


def account(who):
    if who.user_id is None:
        raise AppError(403,'account_required','Sign in with an individual account.')
    return who.user_id


def published(db, tender_id, who, *, lock=False):
    tender = get_tender(db,tender_id,lock=lock)
    ensure_can_view(who,tender)
    if is_private_tender(tender):
        raise AppError(409,'not_published','Available after publication.')
    return tender


def before_deadline(tender):
    if tender.status != 'open' or datetime.now(UTC) >= to_utc(tender.bidding_end):
        raise AppError(409,'clarifications_closed','Clarifications close at the bidding deadline.')


@router.get('/public/tender-categories')
def categories(db: Db):
    return [{'name':name,'count':count} for name,count in db.execute(select(Tender.category,func.count(Tender.id)).where(public_tender_clause()).group_by(Tender.category).order_by(Tender.category))]


@router.get('/tenders/{tender_id}/clarifications', response_model=list[QuestionOut])
def questions(tender_id:int,db:Db,who:Viewer,offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100)):
    published(db,tender_id,who)
    return list(db.scalars(select(TenderQuestion).where(TenderQuestion.tender_id==tender_id).order_by(TenderQuestion.id.desc()).offset(offset).limit(limit)))


@router.get('/tenders/{tender_id}/clarifications/{question_id}', response_model=QuestionOut)
def question_detail(tender_id:int,question_id:int,db:Db,who:Viewer):
    published(db,tender_id,who)
    item=db.scalar(select(TenderQuestion).where(TenderQuestion.tender_id==tender_id,TenderQuestion.id==question_id))
    if item is None: raise AppError(404,'not_found','Question not found.')
    return item


@router.post('/tenders/{tender_id}/clarifications', response_model=QuestionOut,status_code=201)
def ask(tender_id:int,body:TextBody,db:Db,who:Vendor):
    uid=account(who)
    tender=published(db,tender_id,who,lock=True)
    before_deadline(tender)
    count=db.scalar(select(func.count(TenderQuestion.id)).where(TenderQuestion.tender_id==tender_id,TenderQuestion.author_id==uid))
    if count>=20:
        raise AppError(429,'question_limit','Maximum 20 clarification questions per supplier and tender.')
    item=TenderQuestion(tender_id=tender_id,author_id=uid,question=body.text)
    db.add(item);db.commit();db.refresh(item)
    return item


@router.post('/tenders/{tender_id}/clarifications/{question_id}/answer', response_model=QuestionOut)
def answer(tender_id:int,question_id:int,body:TextBody,db:Db,who:Buyer):
    tender=published(db,tender_id,who,lock=True)
    if tender.creator_id!=account(who):
        raise AppError(403,'owner_required','Only the tender owner may answer.')
    before_deadline(tender)
    item=db.scalar(select(TenderQuestion).where(TenderQuestion.id==question_id,TenderQuestion.tender_id==tender_id).with_for_update())
    if item is None: raise AppError(404,'not_found','Question not found.')
    if item.answer is not None: raise AppError(409,'already_answered','Published answers cannot be silently changed.')
    item.answer=body.text;item.answered_at=datetime.now(UTC);db.commit();db.refresh(item)
    return item


@router.get('/my/bookmarks',response_model=list[TenderOut])
def bookmarks(db:Db,who:Member,offset:int=Query(0,ge=0),limit:int=Query(24,ge=1,le=100)):
    return list(db.scalars(select(Tender).join(TenderBookmark,Tender.id==TenderBookmark.tender_id).where(TenderBookmark.user_id==account(who),public_tender_clause()).order_by(TenderBookmark.created_at.desc(),Tender.id.desc()).offset(offset).limit(limit)))


@router.get('/my/bookmarks/{tender_id}')
def bookmark_state(tender_id:int,db:Db,who:Member):
    published(db,tender_id,who)
    return {'saved':db.get(TenderBookmark,(account(who),tender_id)) is not None}


@router.put('/my/bookmarks/{tender_id}')
def save(tender_id:int,db:Db,who:Member):
    published(db,tender_id,who)
    uid=account(who)
    if not db.get(TenderBookmark,(uid,tender_id)):
        try:
            with db.begin_nested():
                db.add(TenderBookmark(user_id=uid,tender_id=tender_id));db.flush()
        except IntegrityError: pass
    db.commit();return {'saved':True}


@router.delete('/my/bookmarks/{tender_id}')
def unsave(tender_id:int,db:Db,who:Member):
    db.execute(delete(TenderBookmark).where(TenderBookmark.user_id==account(who),TenderBookmark.tender_id==tender_id));db.commit();return {'saved':False}
