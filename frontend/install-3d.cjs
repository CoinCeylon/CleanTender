const {spawnSync}=require('node:child_process');
const fs=require('node:fs');const path=require('node:path');
const root=__dirname;const pkg=JSON.parse(fs.readFileSync(path.join(root,'package.json'),'utf8'));
// Preserve an existing resolved lock and install deterministically if already prepared.
const lock=JSON.parse(fs.readFileSync(path.join(root,'package-lock.json'),'utf8'));
const matches=pkg.dependencies?.three==='0.180.0'&&pkg.devDependencies?.['@types/three']==='0.180.0'&&lock.packages?.['node_modules/three']?.version==='0.180.0'&&lock.packages?.['node_modules/@types/three']?.version==='0.180.0';
function run(args){const r=spawnSync(process.platform==='win32'?'npm.cmd':'npm',args,{cwd:root,stdio:'inherit',shell:process.platform==='win32'});if(r.status!==0)process.exit(r.status||1);}
if(matches)run(['ci','--include=dev']);else{run(['install','--save-exact','three@0.180.0']);run(['install','--save-dev','--save-exact','@types/three@0.180.0']);}
console.log('Frontend dependencies ready. Commit package.json and package-lock.json together.');
