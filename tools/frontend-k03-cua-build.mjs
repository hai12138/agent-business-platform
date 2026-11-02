/** Build the real Web for a fresh localhost CUA fixture; never controls a browser. */
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {fileURLToPath,pathToFileURL} from 'node:url';

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const web=path.join(root,'apps/web');
const [origin,output]=process.argv.slice(2),url=new URL(origin);
assert.equal(process.version,'v24.13.0');
assert.equal(url.protocol,'http:');assert.equal(url.hostname,'localhost');
assert.equal(url.origin,origin);assert(Number(url.port)>1024);
assert(![5173,8000,19443,19444,19445,19446,55432,55433,55434].includes(Number(url.port)));
assert(path.isAbsolute(output)&&!fs.existsSync(output));
const sha=data=>createHash('sha256').update(data).digest('hex');
const sources={};
for(const base of ['apps/web/src','apps/web/public']){
  for(const name of fs.readdirSync(path.join(root,base),{recursive:true})){
    const full=path.join(root,base,name);
    if(fs.lstatSync(full).isFile())sources[path.relative(root,full)]=sha(fs.readFileSync(full));
  }
}
for(const name of ['apps/web/index.html','apps/web/package.json','pnpm-lock.yaml','tools/frontend-k03-cua-build.mjs'])sources[name]=sha(fs.readFileSync(path.join(root,name)));
const {build}=await import(pathToFileURL(path.join(web,'node_modules/vite/dist/node/index.js')).href);
const react=(await import(pathToFileURL(path.join(web,'node_modules/@vitejs/plugin-react/dist/index.js')).href)).default;
const env={BASE_URL:'/',MODE:'production',DEV:false,PROD:true,SSR:false,VITE_DATA_MODE:'api',
  VITE_API_BASE_URL:'/api',VITE_OIDC_ISSUER:origin+'/oidc',VITE_OIDC_CLIENT_ID:'k03-cua-owned',VITE_OIDC_ALLOW_LOOPBACK:'true'};
const built=await build({root:web,configFile:false,envDir:false,envPrefix:'UNUSED_K03_',
  publicDir:false,mode:'production',logLevel:'silent',plugins:[react()],
  define:{'import.meta.env':JSON.stringify(env),...Object.fromEntries(Object.entries(env).map(([key,value])=>['import.meta.env.'+key,JSON.stringify(value)]))},
  build:{write:false,sourcemap:false}});
assert(!Array.isArray(built)&&Array.isArray(built.output));
const assets=new Map();
for(const item of built.output)assets.set(item.fileName,Buffer.from(item.type==='chunk'?item.code:item.source));
for(const name of ['logo.png','avatar.png','search.svg','bell.svg','home.svg','grid.svg','agent.svg','db.svg','test.svg','send.svg','shield.svg','setting.svg'])assets.set('assets/'+name,fs.readFileSync(path.join(web,'public/assets',name)));
assert(assets.has('index.html'));
fs.mkdirSync(output,{mode:0o700});
for(const [name,bytes] of assets){
  assert(!name.startsWith('/')&&!name.split('/').includes('..'));
  const destination=path.join(output,name);
  fs.mkdirSync(path.dirname(destination),{recursive:true,mode:0o700});
  fs.writeFileSync(destination,bytes,{flag:'wx',mode:0o600});
}
for(const [name,digest] of Object.entries(sources))assert.equal(sha(fs.readFileSync(path.join(root,name))),digest,'source changed during build: '+name);
fs.writeFileSync(path.join(output,'build-manifest.json'),JSON.stringify({node:process.version,origin,sources,
  assets:Object.fromEntries([...assets].map(([name,bytes])=>[name,sha(bytes)])),browserControlled:false},null,2),{flag:'wx',mode:0o600});
console.log(JSON.stringify({assets:assets.size,sourceCount:Object.keys(sources).length,browserControlled:false}));
