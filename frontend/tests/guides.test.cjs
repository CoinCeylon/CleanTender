// Content and route consistency tests; not a substitute for a browser acceptance test.
const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const ts=require('typescript');
const root=path.join(__dirname,'..');
const source=fs.readFileSync(path.join(root,'lib/userGuides.ts'),'utf8');
const mod={exports:{}};
new Function('exports','module',ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText)(mod.exports,mod);
const {guides,roleOrder,publicRoles,isGuideRole,glossary}=mod.exports;
test('public manuals are complete and internal manuals are not bundled',()=>{assert.deepEqual(roleOrder,['buyer','vendor','auditor','admin','visitor']);assert.deepEqual(publicRoles,['buyer','vendor','visitor']);for(const role of ['admin','auditor'])assert.equal(guides[role].steps.length,0);for(const role of publicRoles){const g=guides[role];assert.ok(g.requires.length&&g.steps.length>=3&&g.finish&&g.boundaries);assert.ok(isGuideRole(role));}assert.equal(isGuideRole('constructor'),false);assert.equal(isGuideRole('unknown'),false);});
test('guide actions lead to real routes',()=>{for(const role of roleOrder){const g=guides[role];for(const href of [g.start,...g.steps.map(s=>s.href).filter(Boolean)]){const route=href.split('#')[0].replace(/^\/dashboard\/(buyer|vendor|admin|auditor)$/,'/dashboard/[role]');assert.ok(fs.existsSync(path.join(root,'app',route,'page.tsx')),href);}}});
test('vendor instructions preserve private receipts and disclose wallet limits',()=>{const copy=JSON.stringify(guides.vendor);assert.match(copy,/Preprod/);assert.match(copy,/download the JSON receipt/);assert.match(copy,/without a valid reveal cannot win/);assert.match(copy,/Never share recovery phrases/);});
test('buyer and auditor instructions keep financial decisions separate',()=>{assert.match(guides.buyer.boundaries,/cannot submit or reveal/);assert.equal(guides.auditor.steps.length,0);assert.equal(guides.admin.steps.length,0);});
test('glossary covers core unfamiliar concepts',()=>{for(const term of ['Escrow','Reveal','Bid receipt','Relayer','Preprod'])assert.ok(glossary.some(([t,d])=>t===term&&d.length>10));});
test('help and role guide routes exist',()=>{for(const route of ['guide','guide/[role]','help','privacy','accessibility'])assert.ok(fs.existsSync(path.join(root,'app',route,'page.tsx')));});
