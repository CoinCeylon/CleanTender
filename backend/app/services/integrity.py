"""Application-level integrity rules. Caller holds the tender row lock for writes."""
from sqlalchemy import select, exists
from app.core.errors import ConflictError
from app.models.delivery import ContractIssue
from app.models.integrity import Qualification
from app.models.bid_index import BidIndex

def payment_held(db, tender_id):
    return db.scalar(select(exists().where(ContractIssue.tender_id==tender_id,ContractIssue.formal_dispute.is_(True),ContractIssue.status=='open'))) is True

def require_payment_clear(db,tender_id):
    if payment_held(db,tender_id):
        raise ConflictError('payment_disputed','New payments are suspended until all formal disputes are resolved.')

def qualification_required(tender):
    return bool(tender.integrity_policy and (tender.qualification_requirements or '').strip())

def qualification_for(db,tender_id,vendor_id):
    return db.scalar(select(Qualification).where(Qualification.tender_id==tender_id,Qualification.vendor_id==vendor_id))

def require_new_bid(db,tender,vendor_id,bidder_key):
    # Historical duplicate rows are preserved; existing receipts may still reveal.
    if db.scalar(select(exists().where(BidIndex.tender_id==tender.id,BidIndex.vendor_id==vendor_id,BidIndex.bidder_key!=bidder_key))) is True:
        raise ConflictError('one_bid_per_supplier','This supplier account already has a bid. Use its original receipt; a second bidder key is not permitted.')
    if qualification_required(tender):
        q=qualification_for(db,tender.id,vendor_id)
        if q is None or q.status!='approved':
            raise ConflictError('qualification_required','Submit a qualification declaration and obtain assigned auditor approval before bidding.')
