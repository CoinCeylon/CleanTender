from test_contract_workspaces import api, auth
from sqlalchemy.orm import Session
from datetime import datetime,UTC,timedelta
from app.models.tender import Tender
from app.models.milestone import Milestone
from app.models.nexus import LoginLimit
from app.core.config import Settings
from app.core.profiles import validate_profile
from app.services.login_limits import enforce
from app.core.errors import AppError
import pytest

def test_analytics_scopes_and_actual_totals(api):
    c,engine=api
    assert c.get('/my/analytics').status_code==401
    buyer=c.get('/my/analytics',headers=auth(1));assert buyer.status_code==200,buyer.text
    assert buyer.json()['contract_count']==1 and buyer.json()['awarded_lovelace']==7000000
    assert c.get('/my/analytics',headers=auth(5)).json()['contract_count']==0
    assert c.get('/my/analytics',headers=auth(6)).json()['phase_counts']=={}
    assert c.get('/my/analytics',headers=auth(7)).json()['phase_counts']=={}
    with Session(engine) as db:
        t=db.get(Tender,2);t.bidding_end=datetime.now(UTC)-timedelta(minutes=1);db.commit()
    assert c.get('/my/analytics',headers=auth(1)).json()['phase_counts']['reveal']==1

def test_notifications_durable_private_and_idempotent(api):
    c,engine=api
    r=c.get('/my/notifications',headers=auth(2));assert r.status_code==200,r.text
    rows=r.json(); assert rows['unread']==1
    nid=rows['items'][0]['id']; assert c.post(f'/my/notifications/{nid}/read',headers=auth(5)).status_code==404
    assert c.post(f'/my/notifications/{nid}/read',headers=auth(2)).status_code==200
    r=c.get('/my/notifications',headers=auth(2)).json();assert r['unread']==0 and r['total']==1
    with Session(engine) as db:
        m=db.query(Milestone).filter_by(tender_id=1).one();m.status='released';m.released_at=datetime.now(UTC);db.commit()
    r=c.get('/my/notifications',headers=auth(2)).json();assert r['unread']==1 and r['total']==2
    assert c.post('/my/notifications/read-all',headers=auth(2)).status_code==200
    assert c.get('/my/notifications',headers=auth(2)).json()['unread']==0

def test_business_profiles_private_and_contract_conversation(api):
    c,_=api;assert c.put('/my/business-profile',headers=auth(2),json={'description':'Supplies equipment','registration':'REG-1'}).status_code==200
    assert c.get('/contracts/1',headers=auth(1)).json()['supplier_profile']['registration']=='REG-1'
    assert c.get('/contracts/1',headers=auth(5)).status_code==403
    r=c.post('/contracts/1/messages',headers=auth(2),json={'body':'Delivery scheduled.'});assert r.status_code==201,r.text
    assert c.get('/contracts/1/messages',headers=auth(1)).json()[0]['body']=='Delivery scheduled.'
    assert c.get('/contracts/1/messages',headers=auth(6)).status_code==403
    assert c.post('/contracts/1/messages',headers=auth(5),json={'body':'Unauthorized'}).status_code==403

def test_profile_constraints_and_rate_limit(api):
    s=Settings(database_url='postgresql://u:p@localhost/cleantender_test',jwt_secret='a'*40,admin_api_key='b'*40,app_env='development',auto_settle=False,storage_dir='./storage-test')
    validate_profile(s,'test')
    s.midnight_bid_command='node bad.js'
    with pytest.raises(RuntimeError):validate_profile(s,'test')
    with pytest.raises(RuntimeError):validate_profile(s,'demo')
    _,engine=api
    with Session(engine) as db:
        for i in range(10):enforce(db,'127.0.0.1','test@example.test')
        with pytest.raises(AppError) as e:enforce(db,'127.0.0.1','test@example.test')
        assert e.value.status_code==429

def test_admin_internal_and_demo_profiles(api,monkeypatch):
    from app.core.config import settings
    c,_=api
    assert c.get('/admin/system-health',headers=auth(1)).status_code==403
    assert c.get('/admin/system-health',headers=auth(4)).status_code==200
    monkeypatch.setattr(settings,'app_env','production');monkeypatch.setattr(settings,'enable_demo_accounts',False)
    assert c.get('/auth/demo-profiles').status_code==404
    assert c.post('/auth/demo-login',json={'email':'admin@example.test'}).status_code==404
    monkeypatch.setattr(settings,'app_env','development');monkeypatch.setattr(settings,'enable_demo_accounts',True)
    assert any(p['role']=='admin' for p in c.get('/auth/demo-profiles').json())

def test_multiple_evidence_and_planning_date(api):
    c,_=api; schedule='/contracts/1/milestones/0/schedule'
    due=(datetime.now(UTC)+timedelta(days=1)).isoformat()
    assert c.put(schedule,headers=auth(2),json={'due_at':due}).status_code==403
    assert c.put(schedule,headers=auth(1),json={'due_at':due}).status_code==200
    assert c.put(schedule,headers=auth(1),json={'due_at':due}).status_code==409
    r=c.post('/contracts/1/milestones/0/deliveries',headers=auth(2),data={'summary':'Delivery files'},files=[('files',('a.txt',b'first')),('files',('b.txt',b'second'))]);assert r.status_code==201,r.text
    a=r.json()['attachments'][0];assert len(r.json()['attachments'])==2
    path=f"/contracts/1/attachments/{a['id']}/download"
    assert c.get(path,headers=auth(5)).status_code==403
    assert c.get(path,headers=auth(1)).content==b'first'
    assert c.get('/contracts/1',headers=auth(3)).json()['milestones'][0]['due_at'] is not None

def test_public_award_summary_excludes_non_awards(api):
    c,_=api
    r=c.get('/public/award-summary');assert r.status_code==200
    assert r.json()['awards']==1 and r.json()['completed']==0
    assert r.json()['budget_difference_lovelace']==2000000
