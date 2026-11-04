import {renderToStaticMarkup} from 'react-dom/server';
import {expect,it} from 'vitest';
import {ObservationDetails} from './RealOperations';
import type {Observation} from '../data/operations-observation';
const id='00000000-0000-4000-8000-000000000001';
it('links actual business, Agent, instance, command and audit correlation without task execution',()=>{
 const row:Observation={id,source:'command',occurred_at:'2026-11-04T00:00:00Z',actor_id:null,action:'task',resource_type:'human_task',resource_id:id,outcome:'failed',trace_id:id,business_id:id,instance_id:id,command_id:id,agent_id:id,task_id:id,error_code:'target_human_not_eligible'};
 const html=renderToStaticMarkup(<ObservationDetails row={row}/>);
 for(const path of ['/businesses/','/agents/','/runtime/','/runtime/traces?q=','/security/audit?q='])expect(html).toContain(path+id);
 expect(html).toContain('target_human_not_eligible');expect(html).toContain('未记录');expect(html).not.toContain('<button');
});
