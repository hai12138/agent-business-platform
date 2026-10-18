import ts from 'typescript';
import {expect,it} from 'vitest';

import glossary from '../../../../docs/frontend/ZH-CN-GLOSSARY.md?raw';
const sources=import.meta.glob<string>('../**/*.tsx',{query:'?raw',import:'default',eager:true});
const terms=[...new Set(glossary.split('\n').flatMap(line=>{
 const cell=/^\| ([A-Za-z][^|]+) \|/.exec(line)?.[1];
 return cell?cell.replace(/（[^）]*）/g,'').split('/').map(part=>part.trim()):[];
}))].sort((a,b)=>b.length-a.length);
const escaped=(term:string)=>term.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const forbidden=new RegExp('\\b(?:'+terms.map(escaped).join('|')+')\\b','gi');
type Hit={line:number;text:string;term:string};

function scan(text:string):Hit[]{
 const source=ts.createSourceFile('display.tsx',text,ts.ScriptTarget.Latest,true,ts.ScriptKind.TSX),hits:Hit[]=[];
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
  if(ts.isJsxText(node))check(node,node.text);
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
