import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {fixture,id} from '../data/runtime-role-authoring.fixture';
import {emptyRuntimeRoleInput} from '../data/runtime-role-authoring';
import {RuntimeRoleEditor,RuntimeRoleScopeForm} from './RuntimeRoleEditor';
it('renders the bounded existing node modal with separate proposal action and no Analyst entry',()=>{const f=fixture(),html=renderToStaticMarkup(<RuntimeRoleEditor business={f.record} nodeId="handle" onClose={()=>{}} onSaved={()=>{}}/>);for(const label of ['节点运行候选与目标角色','生成运行角色提案','读取当前草稿、角色与修订历史','明确选择变更后的角色'])expect(html).toContain(label);expect(html).not.toContain('确认运行角色变更');expect(html).not.toContain('Analyst');});
it('shows exact current IDs and organizations while new role checkboxes start empty',()=>{const f=fixture(),html=renderToStaticMarkup(<RuntimeRoleScopeForm record={f.record} nodeId="handle" roles={f.roles} input={emptyRuntimeRoleInput(f.record,'handle')} onChange={()=>{}} disabled={false}/>);for(const value of [id(2),id(16),id(17),id(18),'候选人员范围','目标人员范围'])expect(html).toContain(value);expect(html).not.toContain('checked=""');expect(html).not.toContain('<textarea');});
it('does not invent scope controls on unsupported nodes',()=>{const f=fixture(),html=renderToStaticMarkup(<RuntimeRoleScopeForm record={f.record} nodeId="missing" roles={f.roles} input={{nodeId:'missing',scopes:[]}} onChange={()=>{}} disabled={false}/>);expect(html).toContain('本入口不能新增范围');expect(html).not.toContain('checkbox');});
