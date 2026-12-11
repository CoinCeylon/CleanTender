import { test } from 'node:test';
import assert from 'node:assert/strict';
import { minimumBid, settlementPlan, MIN_PAYOUT } from './settlement.mjs';
const plan=[2_000_000n,3_000_000n,5_000_000n];
test('lower winning bid and exact rounding',()=>{assert.deepEqual(settlementPlan(plan,7_000_000n),[1_400_000n,2_100_000n,3_500_000n]);assert.deepEqual(settlementPlan(plan,7_000_001n),[1_400_000n,2_100_000n,3_500_001n]);});
test('minimum and maximum accepted price',()=>{assert.equal(minimumBid(plan),5_000_000n);assert.deepEqual(settlementPlan(plan,5_000_000n),[1_000_000n,1_500_000n,2_500_000n]);assert.deepEqual(settlementPlan(plan,10_000_000n),plan);});
test('rejects invalid payment plans and prices',()=>{assert.throws(()=>settlementPlan(plan,4_999_999n));assert.throws(()=>settlementPlan(plan,10_000_001n));assert.throws(()=>minimumBid([MIN_PAYOUT-1n]));});
test('integer precision for random feasible plans',()=>{for(let i=1n;i<=100n;i++){const p=[2_000_000n*i,3_000_000n*i,5_000_000n*i];const min=minimumBid(p);const price=min+i;const actual=settlementPlan(p,price);assert.equal(actual.reduce((a,b)=>a+b,0n),price);assert.ok(actual.every(x=>x>=MIN_PAYOUT));}});
