const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const ts=require('typescript');
const read=p=>fs.readFileSync(path.join(__dirname,'..',p),'utf8');
const m={exports:{}};
new Function('exports','module',ts.transpileModule(read('content/ledgerScene.ts'),{compilerOptions:{module:ts.ModuleKind.CommonJS}}).outputText)(m.exports,m);
const {ledgerScene,ledgerCameraDistance}=m.exports;
test('3D camera fits portrait desktop area and caps device-pixel cost',()=>{
 assert.equal(ledgerCameraDistance(2),10.8);
 assert.ok(ledgerCameraDistance(.65)>ledgerCameraDistance(1.2));
 assert.ok(Number.isFinite(ledgerCameraDistance(0)));
 assert.ok(ledgerScene.maxPixelRatio<=1.5);
 assert.equal(ledgerScene.plates.length,3);
});
test('homepage keeps the original SVG, loads 3D dynamically, and exposes a pause control',()=>{
 const p=read('app/page.tsx'),c=read('app/components/LedgerArtwork.tsx'),css=read('app/ledger-3d.css');
 assert.match(p,/\/art\/ledger\.svg/);
 assert.match(p,/<LedgerArtwork paused=\{artPaused\}/);
 assert.match(p,/Pause 3D motion/);
 assert.match(c,/await import\('@\/lib\/visuals\/ledgerScene'\)/);
 assert.match(c,/prefers-reduced-motion: no-preference/);
 assert.match(c,/NEXT_PUBLIC_ENABLE_3D/);
 assert.match(css,/data-ready="true"/);
 assert.match(css,/prefers-reduced-motion: reduce/);
 assert.match(read('app/layout.tsx'),/ledger-3d\.css/);
});
test('scene includes visibility, context-loss and GPU disposal safeguards',()=>{
 const s=read('lib/visuals/ledgerScene.ts');
 for(const pattern of [/IntersectionObserver/,/ResizeObserver/,/document\.hidden/,/webglcontextlost/,/cancelAnimationFrame/,/g\.dispose\(\)/,/m\.dispose\(\)/,/renderer\.dispose\(\)/,/renderer\.forceContextLoss\(\)/])assert.match(s,pattern);
 assert.doesNotMatch(s,/\bfetch\s*\(/);
});
