// Project-local visual audit; requires an already installed Playwright and Edge.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs = require('node:fs');
const path = require('node:path');
const phase = process.argv[2] || 'before';
const screens = [
  ['dashboard','/dashboard','9:2'],['users','/security/users','9:8'],
  ['organizations','/security/organizations','36:187'],['businesses','/businesses','9:3'],
  ['interview','/businesses/new','9:9'],['designer','/businesses/biz1/designer','9:10'],
  ['builder','/agents/agent2/builder','28:343'],['knowledge','/resources/knowledge','9:5'],
  ['deployment','/releases','9:7'],['runtime','/runtime/instance1','28:795'],
  ['my-work','/my-work','365:190'],['conversation','/conversation/agent1','36:807'],
  ['portal','/portal','365:52'],['h5','/h5','150:953'],
];
async function main(){
  const output=path.resolve('.local/frontend-f8',phase);fs.mkdirSync(output,{recursive:true});
  const browser=await chromium.launch({channel:'msedge',headless:true});
  const report={phase,screens:[],errors:[],fonts:[]};
  try{
    const context=await browser.newContext({viewport:{width:1586,height:992}});
    const page=await context.newPage();page.on('pageerror',error=>report.errors.push(error.message));
    const cdp=await context.newCDPSession(page);await cdp.send('DOM.enable');await cdp.send('CSS.enable');
    const snapshot=async(name,route,node,width,height)=>{
      await page.setViewportSize({width,height});await page.goto('http://127.0.0.1:5173'+route);
      await page.waitForLoadState('networkidle');await page.evaluate(()=>document.fonts.ready);
      const metrics=await page.evaluate(()=>{
        const result={overflow:document.documentElement.scrollWidth>innerWidth+1,styles:{}};
        for(const selector of ['h1','.card-header h2','th','td','.field label','.button','.badge','.nav-item','.content-layout','.topbar','.card','.tabs','.input']){
          const element=document.querySelector(selector);if(!element)continue;
          const s=getComputedStyle(element),r=element.getBoundingClientRect();
          result.styles[selector]={family:s.fontFamily,size:s.fontSize,weight:s.fontWeight,lineHeight:s.lineHeight,spacing:s.letterSpacing,color:s.color,background:s.backgroundColor,padding:s.padding,radius:s.borderRadius,width:r.width,height:r.height,x:r.x,y:r.y,transition:s.transitionDuration};
        }
        return result;
      });
      const {root}=await cdp.send('DOM.getDocument');
      const {nodeId}=await cdp.send('DOM.querySelector',{nodeId:root.nodeId,selector:'h1'});
      const fonts=nodeId?(await cdp.send('CSS.getPlatformFontsForNode',{nodeId})).fonts:[];
      report.screens.push({name,route,node,viewport:{width,height},...metrics,renderedTitleFonts:fonts});
      await page.screenshot({path:path.join(output,name+'-'+width+'.png'),fullPage:true});
    };
    for(const [name,route,node] of screens)await snapshot(name,route,node,name==='h5'?390:1586,name==='h5'?844:992);
    for(const name of ['dashboard','designer','builder','deployment']){
      const [,route,node]=screens.find(item=>item[0]===name);await snapshot(name,route,node,1280,900);
    }
    for(const name of ['conversation','portal','my-work']){
      const [,route,node]=screens.find(item=>item[0]===name);await snapshot(name,route,node,390,844);
    }
    await page.setViewportSize({width:1280,height:900});await page.goto('http://127.0.0.1:5173/design-system');
    await page.getByRole('button',{name:'打开弹窗',exact:true}).click();
    await page.locator('dialog[open]').evaluate(el=>Promise.all(el.getAnimations().map(animation=>animation.finished.catch(()=>undefined))));
    await page.screenshot({path:path.join(output,'modal.png')});
    await page.keyboard.press('Escape');await page.getByRole('button',{name:'打开抽屉',exact:true}).click();
    await page.locator('dialog[open]').evaluate(el=>Promise.all(el.getAnimations().map(animation=>animation.finished.catch(()=>undefined))));
    await page.screenshot({path:path.join(output,'drawer.png')});
    fs.writeFileSync(path.join(output,'audit.json'),JSON.stringify(report,null,2));
    if(report.errors.length || report.screens.some(screen=>screen.overflow))throw new Error('Visual audit found browser errors or document overflow; see audit.json');
    console.log(JSON.stringify({phase,screens:report.screens.length,overflow:report.screens.filter(s=>s.overflow).map(s=>s.name),errors:report.errors,fonts:report.screens[0].renderedTitleFonts,output},null,2));
  }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
