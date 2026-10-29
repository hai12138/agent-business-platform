import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it,vi} from 'vitest';
import {AnalystQuestionCard} from './AnalystQuestionCard';
import type {AnalystQuestionDraft} from './useAnalystQuestions';
const draft:AnalystQuestionDraft={source:{turnId:'synthetic-turn',revision:3,items:[
 {id:'q1',question:'谁可以申请？',options:[{id:'custom',label:'所有员工',description:'合成说明'},{id:'b',label:'指定员工'}]},
 {id:'q2',question:'长问题\n'+'问'.repeat(990),options:[]},
]},answers:{},page:0,retired:false};
function render(value=draft,extra={}){
 const onSubmit=vi.fn();
 const html=renderToStaticMarkup(<AnalystQuestionCard draft={value} readOnly={false} submitBlocked={false} busy={false} onAnswer={vi.fn()} onShow={vi.fn()} onSubmit={onSubmit} {...extra}/>);
 expect(onSubmit).not.toHaveBeenCalled();return html;
}
it('adds every catalog role that the five suggestions left out',()=>{
 const names=['申请员工（虚构）','资料审核员（虚构）','财务（虚构）','行政专员（虚构）','申请人（虚构）','设备管理员（虚构）'];
 const html=render({...draft,source:{...draft.source,items:[{id:'q1',question:'请选择用于调度员的已有角色。',options:[{id:'a',label:names[0]},{id:'b',label:names[1]}]},draft.source.items[1]]}},{catalogRoles:names});
 for(const name of names)expect(html).toContain(name);
 expect(html).toContain('其他（自行填写）');
});
it('shows one question, no preselection, and custom input after the suggestions',()=>{
 const html=render();expect(html).toContain('第 1 / 2 题');expect(html).toContain('已答 0 / 2');
 expect(html).toContain('谁可以申请？');expect(html).not.toContain('长问题');
 expect(html.match(/type="radio"/g)).toHaveLength(3);expect(html).not.toContain('checked=""');
 expect(html.indexOf('其他（自行填写）')).toBeGreaterThan(html.indexOf('指定员工'));
 expect(html).toContain('合成说明');expect(html).not.toContain('<textarea');expect(html).not.toContain('提交全部回答');
});
it('offers legacy/free text and never attaches an implicit submit action',()=>{
 const html=render({...draft,page:1});expect(html).toContain('<textarea');expect(html).not.toContain('type="radio"');
 expect(html).toContain('回车可换行');expect(html).toContain('查看汇总');expect(html).not.toContain('<form');
 const buttons=html.match(/<button[^>]+>/g)??[];expect(buttons.length).toBeGreaterThan(0);
 expect(buttons.every(tag=>tag.includes('type="button"'))).toBe(true);
});
it('renders a selected custom answer without confusing the provider custom ID',()=>{
 const html=render({...draft,answers:{q1:{kind:'custom',text:'另一个范围'}}});
 expect(html).toContain('另一个范围</textarea>');expect(html.match(/checked=""/g)).toHaveLength(1);
 expect(render({...draft,answers:{q1:{kind:'option',id:'custom'}}})).not.toContain('<textarea');
});
it('reviews full original questions and actual answers, with a deliberate final submit',()=>{
 const html=render({...draft,page:2,answers:{q1:{kind:'option',id:'custom'},q2:{kind:'custom',text:'保留原文\n还有一行'}}});
 expect(html).toContain('已答 2 / 2');expect(html).toContain('问'.repeat(990));expect(html).toContain('保留原文\n还有一行');
 expect(html).toContain('修改第 1 题');expect(html).toContain('修改第 2 题');expect(html).toContain('提交全部回答');
 expect(html).not.toContain('disabled=""');
});
it.each([{readOnly:true},{submitBlocked:true}])('preserves review text but disables final submission for %j',extra=>{
 const html=render({...draft,page:2,answers:{q1:{kind:'custom',text:'待处理'},q2:{kind:'custom',text:'保留'}}},extra);
 expect(html).toContain('待处理');expect(html).toMatch(/<button[^>]*disabled=""[^>]*>提交全部回答/);
});
it('blocks incomplete/oversized answers and keeps retired answers visible without replay',()=>{
 expect(render({...draft,page:2})).toContain('请先完成第 1 题');
 expect(render({...draft,page:2,answers:{q1:{kind:'custom',text:'超'.repeat(8001)},q2:{kind:'custom',text:'答'}}})).toContain('超过 8000 字');
 const html=render({...draft,page:2,retired:true,answers:{q1:{kind:'custom',text:'已提交的回答'}}});
 expect(html).toContain('已提交的回答');expect(html).toContain('仅供查看');expect(html).not.toContain('提交全部回答');
 expect(html).toContain('查看第 1 题');
});
