// Offline tests for the presentation rules; no blockchain calls or private keys.
// Run after npm install: node --test tests/presentation.test.cjs
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const ts=require('typescript');
const file=path.join(__dirname,'../lib/tenderPresentation.ts');
const compiled=ts.transpileModule(fs.readFileSync(file,'utf8'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText;
const mod={exports:{}};new Function('exports','module',compiled)(mod.exports,mod);
const {phaseOf,visibleBidAmount}=mod.exports;
const tender={status:'open',bidding_end:'2026-11-27T12:00:00Z',reveal_end:'2026-11-27T13:00:00Z'};
const at=(s)=>Date.parse(`2026-11-27T${s}:00Z`);
test('bidding phase follows time without inventing an award',()=>{assert.equal(phaseOf(tender,at('11:30')),'open');assert.equal(phaseOf(tender,at('12:30')),'reveal');assert.equal(phaseOf(tender,at('13:00')),'waiting');});
test('recorded awards and closed statuses take precedence',()=>{for(const status of ['draft','awarded','completed','cancelled'])assert.equal(phaseOf({...tender,status},at('14:00')),status);});
test('bid amounts remain sealed before a valid reveal',()=>{const bid={revealed_amount:7000000,revealed_at:'2026-11-27T12:20:00Z'};assert.equal(visibleBidAmount(bid,tender,at('11:30')),null);assert.equal(visibleBidAmount(bid,tender,at('12:10')),null);assert.equal(visibleBidAmount(bid,tender,at('12:30')),7000000);});
test('missing, premature or invalid timestamps cannot expose an amount',()=>{for(const revealed_at of [null,'bad','2026-11-27T11:59:00Z'])assert.equal(visibleBidAmount({revealed_amount:7000000,revealed_at},tender,at('14:00')),null);});
test('invalid tender timestamps and drafts cannot expose prices',()=>{const bid={revealed_amount:7000000,revealed_at:'2026-11-27T12:20:00Z'};assert.equal(visibleBidAmount(bid,{...tender,status:'draft'},at('12:30')),null);assert.equal(visibleBidAmount(bid,{...tender,bidding_end:'bad'},at('12:30')),null);});

test("valid API reveal observations may be indexed after the deadline",()=>{assert.equal(visibleBidAmount({revealed_amount:7000000,revealed_at:"2026-11-27T13:05:00Z"},tender,at("14:00")),7000000);});
