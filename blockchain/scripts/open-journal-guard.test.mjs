import test from 'node:test';
import assert from 'node:assert/strict';
import { requireSafeOpeningJournal as guard } from './open-journal-guard.mjs';
const terms='terms';
test('fresh or recorded pre-deployment state can proceed',()=>{guard({terms,deploySubmitting:false},terms,null,true,false);guard({terms,deploySubmitting:false},terms,null,true,true);});
test('legacy and interrupted deployment require reconciliation',()=>{for(const state of [{terms,contract:null},{terms,deploySubmitting:true}]) assert.throws(()=>guard(state,terms,null,true,true),/uncertain/);});
test('known contract can be reused but never changed',()=>{guard({terms,contract:'a'},terms,null,true,true);assert.throws(()=>guard({terms,contract:'a'},terms,'b',true,true),/differs/);});
test('changed terms and uncertain lock remain blocked',()=>{assert.throws(()=>guard({terms},'other',null,true,true),/terms changed/);assert.throws(()=>guard({terms,lockSubmitting:true},terms,null,true,true),/uncertain/);});
test('published or escrow without contract remain blocked',()=>{assert.throws(()=>guard({terms,published:true},terms,null,true,true),/publication/);assert.throws(()=>guard({terms,escrowTx:'b'},terms,null,true,true),/escrow/);});
