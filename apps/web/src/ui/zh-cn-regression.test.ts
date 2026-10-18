import ts from 'typescript';
import {expect,it} from 'vitest';

import glossary from '../../../../docs/frontend/ZH-CN-GLOSSARY.md?raw';
const sources=import.meta.glob<string>('../**/*.tsx',{query:'?raw',import:'default',eager:true});
const dataSources=import.meta.glob<string>('../data/**/*.ts',{query:'?raw',import:'default',eager:true});
const terms=[...new Set(glossary.split('\n').flatMap(line=>{
 const cell=/^\| ([A-Za-z][^|]+) \|/.exec(line)?.[1];
 return cell?cell.replace(/（[^）]*）/g,'').split('/').map(part=>part.trim()):[];
}))].sort((a,b)=>b.length-a.length);
const escaped=(term:string)=>term.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const forbidden=new RegExp('\\b(?:'+terms.map(escaped).join('|')+')\\b','gi');
type Hit={line:number;text:string;term:string};

function scan(text:string,data=false):Hit[]{
 const source=ts.createSourceFile(data?'data.ts':'display.tsx',text,ts.ScriptTarget.Latest,true,data?ts.ScriptKind.TS:ts.ScriptKind.TSX),hits:Hit[]=[];
 function check(node:ts.Node,value:string){
  // Only exact branding and syntactically namespaced identifiers (e.g. role.manage).
  // This is not a per-file exception or an exemption for prose containing an English term.
  const prose=value.replaceAll('Agent业务产出平台','').replace(/\b[a-z][a-z0-9_-]*(?:[.:/][a-z0-9_-]+)+\b/gi,'');
  for(const match of prose.matchAll(forbidden))hits.push({line:source.getLineAndCharacterOfPosition(node.getStart(source)).line+1,text:value,term:match[0]});
 }
 function displayExpression(node:ts.Expression|undefined){
  if(!node)return;
  if(ts.isStringLiteral(node)||ts.isNoSubstitutionTemplateLiteral(node))check(node,node.text);
  else if(ts.isParenthesizedExpression(node)||ts.isAsExpression(node)||ts.isNonNullExpression(node))displayExpression(node.expression);
  else if(ts.isConditionalExpression(node)){displayExpression(node.whenTrue);displayExpression(node.whenFalse);}
  else if(ts.isTemplateExpression(node)){check(node.head,node.head.text);for(const span of node.templateSpans)check(span.literal,span.literal.text);}
  else if(ts.isBinaryExpression(node)){
   if(node.operatorToken.kind===ts.SyntaxKind.PlusToken){displayExpression(node.left);displayExpression(node.right);}
   else if(node.operatorToken.kind===ts.SyntaxKind.AmpersandAmpersandToken)displayExpression(node.right);
   else if([ts.SyntaxKind.BarBarToken,ts.SyntaxKind.QuestionQuestionToken].includes(node.operatorToken.kind)){displayExpression(node.left);displayExpression(node.right);}
  }
 }
 function visit(node:ts.Node){
  if(data){
   if((ts.isStringLiteral(node)||ts.isNoSubstitutionTemplateLiteral(node))&&/\p{Script=Han}/u.test(node.text))check(node,node.text);
   else if(ts.isTemplateExpression(node)){
    const parts=[node.head,...node.templateSpans.map(span=>span.literal)];
    if(parts.some(part=>/\p{Script=Han}/u.test(part.text)))for(const part of parts)check(part,part.text);
   }
  }else if(ts.isJsxText(node))check(node,node.text);
  else if(ts.isJsxAttribute(node)&&['placeholder','aria-label','title'].includes(node.name.getText(source))){
   if(node.initializer&&ts.isStringLiteral(node.initializer))check(node.initializer,node.initializer.text);
   else if(node.initializer&&ts.isJsxExpression(node.initializer))displayExpression(node.initializer.expression);
  }else if(ts.isJsxExpression(node)&&(ts.isJsxElement(node.parent)||ts.isJsxFragment(node.parent)))displayExpression(node.expression);
  ts.forEachChild(node,visit);
 }
 visit(source);return hits;
}
it('covers each approved glossary term and cannot exempt prose by mentioning the brand or an identifier',()=>{
 expect(terms).toEqual(expect.arrayContaining(['Agent','Business','Query','Action','TEST','PROD','Human User','Draft','Frozen','Published']));
 for(const term of terms)expect(scan('<p>'+term+'</p>').map(hit=>hit.term)).toEqual([term]);
 expect(scan('<p>Agent业务产出平台 · Agent · role.manage · Role</p>').map(hit=>hit.term)).toEqual(['Agent','Role']);
});
it('detects JSX text, display attributes, conditional branches and template static portions',()=>{
 const text='<><p>Agent</p><input placeholder="Business" aria-label={ok ? "Human" : "人员"} title={`Draft ${user.name}`}/><p>{state === "Published" ? "Frozen" : "已发布"}</p><span>{ok && "Workflow"}</span><p>{"My Work" + user.name}</p></>';
 expect(scan(text).map(hit=>hit.term)).toEqual(['Agent','Business','Human','Draft','Frozen','Workflow','My Work']);
 expect(scan('<p>\nAgent\n</p>')[0].line).toBe(2);
 expect(scan('<p title={"Agent" || name}>{name ?? "Business"}</p>').map(hit=>hit.term)).toEqual(['Agent','Business']);
});
it('does not interpret protocol values, routes, conditions, dynamic user content or approved technical text as prose',()=>{
 const text='<><option value="TEST" data-testid="Agent" className="Business">测试环境</option><a href="/agents/Agent">智能体</a><p>{status === "Published" ? user.name : "未发布"}</p><input onChange={()=>save("Action")} value={user.description}/><p title="Agent业务产出平台">OpenAI DeepSeek PostgreSQL BPMN API ID v1.0 role.manage integration.binding:stale</p></>';
 expect(scan(text)).toEqual([]);
});
it('keeps all non-test TSX direct display positions free of untranslated glossary terms',()=>{
 const files=Object.keys(sources).filter(file=>!/\.(test|spec)\.tsx$/.test(file)).sort();expect(files).toContain('../App.tsx');
 const hits=files.flatMap(file=>scan(sources[file]).map(hit=>({file,...hit})));
 expect(hits).toEqual([]);
});

it('detects glossary terms in Chinese data literals and every static portion of a Chinese template',()=>{
 for(const term of terms)expect(scan('const message='+JSON.stringify('提示 '+term+' 待核对'),true).map(hit=>hit.term)).toEqual([term]);
 const text='const message="已验证的 Human 会话"; const template=`业务 ${name} Business`; const literal=`Draft 草稿`; const escaped="\\u4eba员 Permission";';
 expect(scan(text,true).map(hit=>hit.term)).toEqual(['Human','Business','Draft','Permission']);
 expect(scan('const message=\n"Human 会话";',true)[0].line).toBe(2);
 expect(scan('const message="Agent业务产出平台 · role.manage · Human 会话";',true).map(hit=>hit.term)).toEqual(['Human']);
});
it('preserves raw data protocols, identifiers, comments and approved technical text without a new exemption list',()=>{
 const text='// 中文注释中的 Human 不属于字符串\nconst raw="Human"; const state="TEST"; const route="/agents/Agent"; const text="人员会话 · Agent业务产出平台 · OpenAI · API · BPMN · ID · v1.0 · role.manage";';
 expect(scan(text,true)).toEqual([]);
});
it('keeps Chinese strings in all non-test data TS files free of untranslated glossary terms',()=>{
 const files=Object.keys(dataSources).filter(file=>!/\.(test|spec)\.ts$/.test(file)).sort();expect(files).toContain('../data/real-requirements.ts');
 const hits=files.flatMap(file=>scan(dataSources[file],true).map(hit=>({file,...hit})));
 expect(hits).toEqual([]);
});
