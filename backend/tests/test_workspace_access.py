"""HTTP-level role and private-draft checks with an isolated SQLite database."""
import os
from datetime import UTC, datetime, timedelta
os.environ.setdefault('DATABASE_URL', 'sqlite://')
os.environ.setdefault('JWT_SECRET', 'test-only-secret')
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.main import app
from app.db.session import Base, get_db
from app.core.security import create_access_token, hash_password
from app.models.user import User
from app.models.tender import Tender

@pytest.fixture
def api():
    engine=create_engine('sqlite://', connect_args={'check_same_thread':False},poolclass=StaticPool)
    Base.metadata.create_all(engine,tables=[Base.metadata.tables[n] for n in ("users","tenders","milestones","account_audit")])
    with Session(engine) as db:
        for i,role in enumerate(['buyer','vendor','auditor','admin','buyer'],1):
            db.add(User(id=i,email=f'{i}@example.test',full_name=f'Test {role}',role=role,password_hash=hash_password('test-password-only')))
        now=datetime.now(UTC)
        for i,status,owner in [(1,'draft',1),(2,'open',1),(3,'draft',5)]:
            db.add(Tender(id=i,title=f'Tender {i}',status=status,creator_id=owner,budget_lovelace=5000000,bidding_end=now+timedelta(days=1),reveal_end=now+timedelta(days=2)))
        db.commit()
    def override():
        with Session(engine) as db: yield db
    app.dependency_overrides[get_db]=override
    try:
        with TestClient(app) as client: yield client
    finally:
        app.dependency_overrides.pop(get_db,None)
        engine.dispose()

def auth(i,role):
    return {'Authorization':'Bearer '+create_access_token(i,role,f'{i}@example.test')}

@pytest.mark.parametrize('role,i,expected',[('buyer',1,403),('vendor',2,403),('auditor',3,403),('admin',4,200)])
def test_account_list_authorization(api,role,i,expected):
    assert api.get('/admin/users',headers=auth(i,role)).status_code==expected

def test_public_and_private_draft_lists(api):
    assert [x['id'] for x in api.get('/tenders?include_drafts=true').json()]==[2]
    assert {x['id'] for x in api.get('/tenders?creator_id=1',headers=auth(1,'buyer')).json()}=={1,2}
    assert {x['id'] for x in api.get('/tenders?creator_id=1',headers=auth(5,'buyer')).json()}=={2}
    assert {x['id'] for x in api.get('/tenders?include_drafts=true',headers=auth(4,'admin')).json()}=={1,2,3}
    assert api.get('/tenders/1',headers=auth(2,'vendor')).status_code==403
    assert api.get('/tenders/1',headers=auth(1,'buyer')).status_code==200

def test_signup_cannot_assign_privileged_role(api):
    for role in ('buyer','auditor','admin'):
        r=api.post('/auth/register',json={'email':'new@example.test','full_name':'New User','password':'test-password-only','role':role})
        assert r.status_code==403

def test_admin_provisions_account(api):
    body={'email':'new@example.test','full_name':'New Buyer','password':'test-password-only','role':'buyer'}
    assert api.post('/admin/users',headers=auth(2,'vendor'),json=body).status_code==403
    r=api.post('/admin/users',headers=auth(4,'admin'),json=body)
    assert r.status_code==201
    assert r.json()['role']=='buyer' and 'password_hash' not in r.json()
    assert api.post('/admin/users',headers=auth(4,'admin'),json=body).status_code==409

def test_audit_queue_separate_from_admin(api):
    assert api.get('/admin/audit-queue',headers=auth(4,'admin')).status_code==403
    assert api.get('/admin/audit-queue',headers=auth(3,'auditor')).status_code==200

def test_admin_cannot_authorize_payment(api):
    assert api.post('/tenders/1/milestones/0/audit',headers=auth(4,'admin')).status_code==403


def test_auditor_queue_is_filtered_to_assigned_tender(api):
    from app.models.milestone import Milestone
    with next(app.dependency_overrides[get_db]()) as db:
        tender = db.get(Tender, 2)
        tender.status = 'awarded'
        tender.escrow_version = 2
        tender.assigned_auditor_id = 3
        db.add(User(id=6,email='6@example.test',full_name='Other auditor',role='auditor',password_hash='unused'))
        db.add(Milestone(tender_id=2,position=0,amount_lovelace=5000000,status='approved'))
        db.commit()
    assert [x['id'] for x in api.get('/admin/audit-queue',headers=auth(3,'auditor')).json()['items']] == [2]
    assert api.get('/admin/audit-queue',headers=auth(6,'auditor')).json()['items'] == []
    assert api.post('/tenders/2/milestones/0/audit',headers=auth(6,'auditor')).status_code == 403
    assert api.post('/tenders/2/milestones/0/approve',headers=auth(4,'admin')).status_code == 403

# Management and workflow regressions, using an isolated database.
def test_directory_search_filters_and_no_secrets(api):
    for i,role in [(1,'buyer'),(2,'vendor'),(3,'auditor')]:
        assert api.get('/admin/account-directory',headers=auth(i,role)).status_code==403
        assert api.get('/admin/users/4',headers=auth(i,role)).status_code==403
    r=api.get('/admin/account-directory?q=Test%20vendor&role=vendor&state=active',headers=auth(4,'admin'))
    assert r.status_code==200
    assert r.json()['total']==1 and r.json()['items'][0]['id']==2
    assert 'password_hash' not in r.text and 'session_version' not in r.text
    assert api.get('/admin/account-directory?limit=101',headers=auth(4,'admin')).status_code==422

def edit_body(role='auditor',active=True,email='3@example.test'):
    return {'full_name':'Updated name','organization':'Test org','role':role,'is_active':active,'email':email,'reason':'Testing account management'}

def test_account_edit_suspend_reactivate_invalidates_old_token(api):
    old=auth(3,'auditor'); admin=auth(4,'admin')
    assert api.patch('/admin/users/3',headers=old,json=edit_body()).status_code==403
    r=api.patch('/admin/users/3',headers=admin,json=edit_body(active=False))
    assert r.status_code==200 and not r.json()['is_active']
    assert api.get('/auth/me',headers=old).status_code==401
    assert api.post('/auth/login',json={'email':'3@example.test','password':'test-password-only'}).status_code==401
    assert api.patch('/admin/users/3',headers=admin,json=edit_body()).status_code==200
    assert api.get('/auth/me',headers=old).status_code==401
    r=api.post('/auth/login',json={'email':'3@example.test','password':'test-password-only'})
    assert r.status_code==200 and r.json()['user']['last_login_at']
    assert api.get('/auth/me',headers={'Authorization':'Bearer '+r.json()['access_token']}).status_code==200
    detail=api.get('/admin/users/3',headers=admin).json()
    assert len(detail['history'])==2 and 'password_hash' not in detail['user']

def test_prevent_self_lockout_and_active_buyer_role_changes(api):
    admin=auth(4,'admin')
    assert api.patch('/admin/users/4',headers=admin,json=edit_body('admin',False,'4@example.test')).status_code==409
    assert api.patch('/admin/users/1',headers=admin,json=edit_body('vendor',True,'1@example.test')).status_code==409
    assert api.patch('/admin/users/1',headers=admin,json=edit_body('buyer',False,'1@example.test')).status_code==409
    assert api.patch('/admin/users/2',headers=admin,json=edit_body('vendor',False,'2@example.test')).status_code==409

def test_password_reset_and_self_change(api):
    admin=auth(4,'admin');old=auth(3,'auditor')
    body={'new_password':'replacement-test-password','reason':'Account recovery'}
    assert api.post('/admin/users/3/reset-password',headers=old,json=body).status_code==403
    assert api.post('/admin/users/3/reset-password',headers=admin,json=body).status_code==200
    assert api.get('/auth/me',headers=old).status_code==401
    login=api.post('/auth/login',json={'email':'3@example.test','password':body['new_password']})
    assert login.status_code==200
    new={'Authorization':'Bearer '+login.json()['access_token']}
    assert api.post('/auth/change-password',headers=new,json={'current_password':'incorrect','new_password':'another-test-password'}).status_code==400
    assert api.post('/auth/change-password',headers=new,json={'current_password':body['new_password'],'new_password':'another-test-password'}).status_code==200
    assert api.get('/auth/me',headers=new).status_code==401
    assert body['new_password'] not in api.get('/admin/users/3',headers=admin).text

def test_self_profile_cannot_escalate_and_logout_revokes(api):
    h=auth(2,'vendor')
    assert api.patch('/auth/me',headers=h,json={'full_name':'Vendor updated','role':'admin'}).status_code==422
    assert api.patch('/auth/me',headers=h,json={'full_name':'Vendor updated','organization':'Supplier'}).status_code==200
    assert api.get('/auth/me',headers=h).json()['role']=='vendor'
    assert api.post('/auth/logout-all',headers=h).status_code==200
    assert api.get('/auth/me',headers=h).status_code==401
    assert api.get('/auth/me',headers=auth(1,'buyer')).status_code==200

def test_auditor_assignments_and_request_changes(api):
    from app.models.milestone import Milestone
    with next(app.dependency_overrides[get_db]()) as db:
        tender=db.get(Tender,2);tender.status='awarded';tender.escrow_version=2;tender.assigned_auditor_id=3
        db.add(Milestone(tender_id=2,position=0,amount_lovelace=5000000,status='approved'))
        db.commit()
    h=auth(3,'auditor');admin=auth(4,'admin');buyer=auth(1,'buyer')
    assert [t['id'] for t in api.get('/tenders?assigned_auditor_id=3',headers=h).json()]==[2]
    assert api.get('/tenders?assigned_auditor_id=3',headers=buyer).status_code==403
    assert api.patch('/admin/users/3',headers=admin,json=edit_body(active=False)).status_code==409
    route='/tenders/2/milestones/0/request-changes';body={'reason':'Verify completed delivery before payment.'}
    assert api.post(route,headers=admin,json=body).status_code==403
    assert api.post(route,headers=buyer,json=body).status_code==403
    r=api.post(route,headers=h,json=body)
    assert r.status_code==200 and r.json()['status']=='pending' and r.json()['review_note']==body['reason']
    assert api.get('/admin/audit-queue',headers=h).json()['items']==[]
    assert api.post('/tenders/2/milestones/0/audit',headers=h).status_code==409
    assert api.post('/tenders/2/milestones/0/pay',headers=admin).status_code==403
    assert api.post('/tenders/2/milestones/0/approve',headers=buyer).status_code==200
    assert len(api.get('/admin/audit-queue',headers=h).json()['items'])==1

def test_admin_cannot_create_ownerless_tender(api):
    now=datetime.now(UTC)
    body={'title':'Valid tender','description':'Scope of work','category':'General','budget_lovelace':5000000,'bidding_end':(now+timedelta(days=1)).isoformat(),'reveal_end':(now+timedelta(days=2)).isoformat(),'milestones':[{'amount_lovelace':5000000}]}
    assert api.post('/tenders',headers=auth(4,'admin'),json=body).status_code==403
