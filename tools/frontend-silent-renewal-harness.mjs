import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
import {createRequire} from 'node:module';
import {fileURLToPath,pathToFileURL} from 'node:url';
import fixtureModule from './silent-renewal-api-fixture.cjs';

const {createSilentRenewalFixture,CONFIG,IDS,ROUTES}=fixtureModule;
const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..'),web=path.join(root,'apps/web');
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
const mime={'.html':'text/html','.js':'application/javascript','.css':'text/css','.svg':'image/svg+xml','.png':'image/png','.woff':'font/woff','.woff2':'font/woff2','.ttf':'font/ttf','.eot':'application/vnd.ms-fontobject'};
const publicAssets=['logo.png','avatar.png','search.svg','bell.svg','home.svg','grid.svg','agent.svg','db.svg','test.svg','send.svg','shield.svg','setting.svg'];
const spa=new Set(['/login',...Object.values(ROUTES).map(value=>value.split('?')[0])]);

/** Build the real production entry entirely in memory, with no dotenv/dev server. */
export async function buildSilentRenewalApp() {
  const {build}=await import(pathToFileURL(path.join(web,'node_modules/vite/dist/node/index.js')).href);
  const react=(await import(pathToFileURL(path.join(web,'node_modules/@vitejs/plugin-react/dist/index.js')).href)).default;
  const env={BASE_URL:'/',MODE:'production',DEV:false,PROD:true,SSR:false,VITE_DATA_MODE:'api',VITE_API_BASE_URL:'/api',VITE_OIDC_ISSUER:CONFIG.issuer,VITE_OIDC_CLIENT_ID:CONFIG.clientId};
  const result=await build({root:web,configFile:false,envDir:false,envPrefix:'UNUSED_SILENT_RENEWAL_',publicDir:false,mode:'production',logLevel:'silent',plugins:[react()],
    define:{'import.meta.env':JSON.stringify(env),...Object.fromEntries(Object.entries(env).map(([key,value])=>['import.meta.env.'+key,JSON.stringify(value)]))},
    build:{write:false,sourcemap:false}});
  assert(!Array.isArray(result)&&Array.isArray(result.output),'single client output required');
  const assets=new Map();
  function add(name,bytes){
    const type=mime[path.extname(name)];assert(type&&!name.includes('..')&&!name.startsWith('/'),'closed build asset');
    const url='/'+name;assert(!assets.has(url),'unique asset');
    assets.set(url,{body:Buffer.from(bytes),headers:{'content-type':type,'cache-control':'no-store'}});
  }
  for(const item of result.output)add(item.fileName,item.type==='chunk'?item.code:item.source);
  for(const name of publicAssets)add('assets/'+name,fs.readFileSync(path.join(web,'public/assets',name)));
  assert(assets.has('/index.html'),'production HTML required');
  const sources=['apps/web/index.html','apps/web/src/main.tsx','apps/web/src/App.tsx','apps/web/package.json','tools/silent-renewal-api-fixture.cjs'];
  return {assets,summary:{sources:Object.fromEntries(sources.map(name=>[name,sha(fs.readFileSync(path.join(root,name)))])),
    assets:[...assets].map(([name,value])=>({name,bytes:value.body.length,sha256:sha(value.body)}))}};
}

/** Only synthetic transport controls are exposed; no bearer/body/header accessors. */
export async function createSilentRenewalHarness(app,{expiresIn=300,includeIdToken=false,scenario}={}) {
  const modulePath=process.env.PLAYWRIGHT_MODULE,executablePath=process.env.CHROME_EXECUTABLE;
  assert(modulePath&&path.isAbsolute(modulePath)&&executablePath&&path.isAbsolute(executablePath),'explicit installed runtimes required');
  fs.accessSync(executablePath,fs.constants.X_OK);
  const require=createRequire(import.meta.url),{chromium}=require(modulePath),version=require(path.join(modulePath,'package.json')).version;
  assert.equal(version,'1.62.1','verified Playwright source');
  const fixture=createSilentRenewalFixture({expiresIn,includeIdToken,scenario});
  const scenarioSpa=new Set(scenario?.spaPaths??[]);
  assert([...scenarioSpa].every(p=>/^\/businesses\/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\/designer$/.test(p)),'explicit Designer scenario routes only');
  const browser=await chromium.launch({executablePath,headless:true,args:['--disable-background-networking','--disable-component-update','--disable-default-apps','--disable-domain-reliability','--no-first-run']});
  let context,closing=false;
  const blocked={external:0,unknown:0,websocket:0},errors={page:0,console:0,route:0,clock:0},samples=[],active=new Set();
  try {
    context=await browser.newContext({viewport:{width:1448,height:1086},reducedMotion:'reduce',serviceWorkers:'block'});
    await context.routeWebSocket('**/*',socket=>{blocked.websocket++;socket.close();});
    await context.route('**/*',route=>{
      const job=(async()=>{
        const request=route.request(),url=new URL(request.url()),method=request.method();
        const abort=()=>route.abort('blockedbyclient').catch(()=>{});
        if(url.origin!==CONFIG.origin||url.username||url.password){blocked.external++;await abort();return;}
        const asset=app.assets.get(url.pathname);
        if(method==='GET'&&!url.search&&asset){await route.fulfill({status:200,...asset});return;}
        if(method==='GET'&&url.pathname==='/favicon.ico'&&!url.search){await route.fulfill({status:204,body:''});return;}
        if(method==='GET'&&(spa.has(url.pathname)||scenarioSpa.has(url.pathname))){await route.fulfill({status:200,...app.assets.get('/index.html')});return;}
        if(!url.pathname.startsWith('/api/v1/')&&!url.pathname.startsWith('/oidc/protocol/openid-connect/')){blocked.unknown++;await abort();return;}
        const input={method,url:request.url(),headers:request.headers(),body:request.postData()};
        await fixture.wait('before',input);
        if(closing){await abort();return;}
        let at;
        const frame=request.frame(),navigation=request.isNavigationRequest();
        try {
          if(navigation){
            // An intercepted navigation cannot execute its old frame. Commit a
            // secret-free synthetic IdP page before sampling that same frame.
            if(frame!==frame.page().mainFrame()||!['/oidc/protocol/openid-connect/auth','/oidc/protocol/openid-connect/logout'].includes(url.pathname))throw new Error('unsupported navigation');
            const committed=frame.waitForURL(url.href,{waitUntil:'domcontentloaded'});
            await route.fulfill({status:200,contentType:'text/html',body:'<!doctype html><html><head><title>Synthetic identity provider</title></head><body></body></html>'});
            await committed;
          }
          at=await frame.evaluate(()=>Date.now());
          if(!Number.isSafeInteger(at)||at<0||at>8640000000000000-3600000)throw new Error('invalid clock');
        } catch {if(!closing)errors.clock++;await abort();return;}
        const response=fixture.handle(input,at),last=fixture.snapshot().requests.at(-1);
        if(samples.length<512)samples.push({...last,at});
        await fixture.wait('after',input);
        if(closing||response.networkError){await abort();return;}
        if(navigation){
          const target=new URL(response.headers?.location??'',CONFIG.origin);
          if(response.status!==302||target.origin!==CONFIG.origin||target.pathname!=='/login'||target.hash||target.username||target.password)throw new Error('invalid fixture callback');
          await frame.goto(target.href,{waitUntil:'domcontentloaded'});
        }else await route.fulfill(response);
      })().catch(async()=>{if(!closing)errors.route++;await route.abort('failed').catch(()=>{});});
      active.add(job);void job.finally(()=>active.delete(job));return job;
    });
    const newPage=async()=>{
      const page=await context.newPage();page.setDefaultTimeout(12000);
      page.on('pageerror',()=>{if(!closing)errors.page++;});
      page.on('console',message=>{if(!closing&&message.type()==='error')errors.console++;});
      return page;
    };
    const page=await newPage();
    await page.clock.install({time:new Date('2026-10-20T00:00:00Z')});
    const until=async(predicate)=>{
      const deadline=performance.now()+15000;
      while(!predicate()){if(performance.now()>=deadline)throw new Error('bounded wait failed');await new Promise(resolve=>setTimeout(resolve,10));}
    };
    const open=async(kind,{target=page,editor=true}={})=>{
      assert(Object.hasOwn(ROUTES,kind),'known product route');
      await target.goto(CONFIG.origin+ROUTES[kind],{waitUntil:'domcontentloaded'});
      if(kind==='business')await target.getByRole('textbox',{name:'补充说明',exact:true}).waitFor();
      if(kind==='models'){
        await target.getByRole('button',{name:'编辑配置',exact:true}).waitFor();
        if(editor){
          await target.getByRole('button',{name:'编辑配置',exact:true}).click();
          const dialog=target.getByRole('dialog',{name:'编辑模型配置',exact:true});await dialog.waitFor();
          await dialog.getByRole('textbox',{name:'已保存密钥的只读显示',exact:true}).waitFor();
        }
      }
      if(kind==='approvals'){
        await target.getByRole('button',{name:'批准',exact:true}).waitFor();
        if(editor){
          await target.getByRole('button',{name:'批准',exact:true}).click();
          await target.getByRole('dialog',{name:'批准 · 审核（虚构）',exact:true}).waitFor();
        }
      }
      await target.locator('.topbar-profile').getByText('fixture-user-one',{exact:true}).waitFor();
      return target;
    };
    const close=async()=>{
      if(closing)return;closing=true;fixture.close();
      await context.close();await Promise.allSettled([...active]);await browser.close();
    };
    return {
      page,context,clock:page.clock,origin:CONFIG.origin,ids:IDS,routes:ROUTES,newPage,open,until,close,
      // Bounded steps yield to actual request handlers instead of assigning Node time.
      async advance(ms){assert(Number.isSafeInteger(ms)&&ms>=0);for(let left=ms;left>0;left-=Math.min(1000,left)){await page.clock.runFor(Math.min(1000,left));await page.evaluate(()=>document.readyState);}},
      control:Object.freeze(Object.fromEntries(['nextLogin','nextRefresh','failNext','holdNext'].map(key=>[key,fixture[key]]))),
      snapshot:()=>({browser:browser.version(),playwright:version,blocked:{...blocked},errors:{...errors},samples:samples.map(row=>({...row})),fixture:fixture.snapshot()}),
    };
  } catch {closing=true;fixture.close();if(context)await context.close();await browser.close();throw new Error('isolated harness startup failed');}
}
