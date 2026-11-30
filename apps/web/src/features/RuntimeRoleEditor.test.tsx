import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {fixture,id} from '../data/runtime-role-authoring.fixture';
import {emptyRuntimeRoleInput} from '../data/runtime-role-authoring';
import {RuntimeRoleEditor,RuntimeRoleScopeForm} from './RuntimeRoleEditor';
it('renders the bounded existing node modal with separate proposal action and no Analyst entry',()=>{const f=fixture(),html=renderToStaticMarkup(<RuntimeRoleEditor business={f.record} nodeId="handle" onClose={()=>{}} onSaved={()=>{}}/>);for(const label of ['节点处理人与目标人员','生成处理人变更提案','读取当前草稿与修订历史','处理人员 / 部门 / 部门负责人'])expect(html).toContain(label);expect(html).not.toContain('确认处理人变更');expect(html).not.toContain('Analyst');});
it('shows legacy roles read-only with organizations and offers only people / department pickers',()=>{const f=fixture(),html=renderToStaticMarkup(<RuntimeRoleScopeForm record={f.record} nodeId="handle" roles={f.roles} input={emptyRuntimeRoleInput(f.record,'handle')} onChange={()=>{}} disabled={false}/>);for(const value of [f.roles[0].name,id(17),id(18),'候选人员范围','目标人员范围','旧版业务角色（业务角色已下线）','目标人员 / 部门'])expect(html).toContain(value);for(const absent of ['新的已有角色',id(16),'checked=""','<textarea'])expect(html).not.toContain(absent);});
it('does not invent scope controls on unsupported nodes',()=>{const f=fixture(),html=renderToStaticMarkup(<RuntimeRoleScopeForm record={f.record} nodeId="missing" roles={f.roles} input={{nodeId:'missing',scopes:[]}} onChange={()=>{}} disabled={false}/>);expect(html).toContain('本入口不能新增范围');expect(html).not.toContain('checkbox');});
