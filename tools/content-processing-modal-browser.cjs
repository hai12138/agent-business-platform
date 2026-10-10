/** Actual React/client/native dialog regression; synthetic loopback HTTP only. */
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const {createHash,randomUUID}=require('node:crypto');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const root=path.resolve(__dirname,'..'),web=path.join(root,'apps/web');
const evidence=path.join(root,'.local','content-processing-modal-browser',Date.now()+'-'+randomUUID().slice(0,8));
const files=['apps/web/src/features/ContentProcessingStatus.tsx','apps/web/src/data/content-processing.ts','apps/web/src/data/http.ts','apps/web/src/ui/components.tsx','apps/web/tests/content-processing-modal-fixture.tsx','tools/content-processing-modal-browser.cjs'];
const hashes=()=>Object.fromEntries(files.map(file=>[file,createHash('sha256').update(fs.readFileSync(path.join(root,file))).digest('hex')]));
const report={boundary:'ACTUAL_CHROME_NATIVE_DIALOG_SYNTHETIC_HTTP',sourceHashes:hashes(),checks:[]};
const asset='11111111-1111-4111-8111-111111111111',intent='22222222-2222-4222-8222-222222222222';
const state={asset_id:asset,intent_id:intent,generation_id:'33333333-3333-4333-8333-333333333333',source_revision:1,state_revision:1,state:'blocked',attempt:0,cancel_requested:false,source_matches_current:true,execution_allowed:false,evidence_origin:'platform_journal'};
const api='/api/v1/knowledge-assets/'+asset+'/ingestions/'+intent+'/processing';
const calls=[],errors=[],outside=[],unexpected=[];
let vite,browser,release;
async function main(){
  fs.mkdirSync(evidence,{recursive:true});
  try{
    const {createServer}=await import(pathToFileURL(path.join(web,'node_modules/vite/dist/node/index.js')).href);
    const react=(await import(pathToFileURL(path.join(web,'node_modules/@vitejs/plugin-react/dist/index.js')).href)).default;
    vite=await createServer({root:web,configFile:false,envDir:false,envPrefix:'UNUSED_',cacheDir:path.join(evidence,'vite-cache'),plugins:[react(),{name:'processing-modal-fixture',configureServer(server){server.middlewares.use(async(req,res,next)=>{
      if(req.url!=='/fixture'){next();return;}
      res.setHeader('Content-Type','text/html');res.end(await server.transformIndexHtml('/','<!doctype html><meta charset="UTF-8"><div id="root"></div><script type="module" src="/tests/content-processing-modal-fixture.tsx"></script>'));
    });}}],define:{'import.meta.env.VITE_DATA_MODE':JSON.stringify('api'),'import.meta.env.VITE_API_BASE_URL':JSON.stringify('/api')},server:{host:'127.0.0.1',port:0,strictPort:true}});
    await vite.listen();const origin='http://127.0.0.1:'+vite.httpServer.address().port;
    browser=await chromium.launch({executablePath:process.env.CHROME_EXECUTABLE,headless:true});report.browserVersion=browser.version();
    const context=await browser.newContext({viewport:{width:760,height:600},reducedMotion:'reduce',serviceWorkers:'block'});
    await context.route('**/*',async route=>{
      const request=route.request(),url=new URL(request.url());
      if(url.origin!==origin){outside.push(url.origin);await route.abort();return;}
      if(!url.pathname.startsWith('/api/')){await route.continue();return;}
      const method=request.method(),body=request.postDataJSON();calls.push({path:url.pathname,method,body});
      const reply=(value,status=200)=>route.fulfill({status,contentType:'application/json',body:JSON.stringify(value)});
      if(url.pathname==='/api/v1/access/session'&&method==='GET'){await reply({subject_id:asset,subject_type:'human'});return;}
      if(url.pathname===api&&method==='GET'){await reply(state);return;}
      if(url.pathname===api+'/cancel'&&method==='POST'){
        assert.deepEqual(Object.keys(body).sort(),['expected_revision','idempotency_key']);assert.equal(body.expected_revision,1);
        await new Promise(done=>{release=done;});release=undefined;await reply({code:'conflict'},409);return;
      }
      unexpected.push(method+' '+url.pathname);await reply({},500);
    });
    const page=await context.newPage();page.setDefaultTimeout(10000);page.on('pageerror',error=>errors.push(error.message));
    await page.goto(origin+'/fixture');const trigger=page.getByRole('button',{name:'取消处理请求',exact:true});await trigger.waitFor();
    for(const attempt of ['escape','backdrop']){
      await trigger.click();const dialog=page.getByRole('dialog',{name:'取消此处理请求',exact:true});await dialog.waitFor();
      await dialog.getByRole('button',{name:'确认取消处理',exact:true}).click();
      await page.waitForFunction(()=>document.querySelector('dialog[open] button[aria-busy="true"]')!==null);
      for(let n=0;!release&&n<100;n++)await new Promise(done=>setTimeout(done,10));assert(release,'POST reached synthetic server');
      assert.equal(await dialog.getByRole('button',{name:'关闭',exact:true}).count(),0);
      assert(await dialog.getByRole('button',{name:'返回',exact:true}).isDisabled());
      if(attempt==='escape')await page.keyboard.press('Escape');else{
        const box=await dialog.boundingBox();assert(box&&box.x>1&&box.y>1);await page.mouse.click(1,1);
      }
      // Wait two frames to include the native cancel/click handler and reduced-motion exit callback.
      await page.evaluate(()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done))));
      assert(await dialog.evaluate(node=>node.open),'pending native dialog must remain open');
      release();await dialog.getByRole('alert').filter({hasText:'409'}).waitFor();
      assert(await dialog.evaluate(node=>node.open));assert(await dialog.getByRole('button',{name:'关闭',exact:true}).isVisible());
      await dialog.getByRole('button',{name:'关闭',exact:true}).click();await dialog.waitFor({state:'hidden'});
      await trigger.click();await dialog.waitFor();assert(await dialog.evaluate(node=>node.open),'React confirmation and native dialog must reopen together');
      await page.screenshot({path:path.join(evidence,attempt+'-409-reopen.png'),fullPage:true});
      await page.keyboard.press('Escape');await dialog.waitFor({state:'hidden'});
      report.checks.push(attempt+': pending close rejected; 409 remains visible; settled close and reopen succeed without automatic POST');
    }
    assert.equal(calls.filter(call=>call.method==='POST').length,2);
    assert.deepEqual(errors,[]);assert.deepEqual(outside,[]);assert.deepEqual(unexpected,[]);
    assert.deepEqual(hashes(),report.sourceHashes);report.result='PASS_WITH_LIMITATIONS';
  }catch(error){report.result='FAIL';report.error=String(error.stack||error);throw error;}
  finally{
    release?.();await browser?.close();await vite?.close();
    Object.assign(report,{calls,errors,outside,unexpected});fs.writeFileSync(path.join(evidence,'result.json'),JSON.stringify(report,null,2));console.log(JSON.stringify({result:report.result,evidence,checks:report.checks.length}));
  }
}
main().catch(error=>{console.error(error);process.exitCode=1;});
