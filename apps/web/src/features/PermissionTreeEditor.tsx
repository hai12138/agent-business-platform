import { useState } from 'react';
import { permissionMenu,type PermissionMenuNode } from '../data/security-config';
import { Checkbox } from '../ui/components';
export function PermissionTreeEditor({permissions,onChange,disabled=false}:{permissions:Record<string,boolean>;onChange:(key:string,value:boolean)=>void;disabled?:boolean}){
  const [collapsed,setCollapsed]=useState<string[]>([]);
  function row(node:PermissionMenuNode,depth=0):React.ReactNode{return <div key={node.id}><div className="security-matrix"><div style={{paddingLeft:depth*16}}>{node.children?<button type="button" className="link-button" aria-expanded={!collapsed.includes(node.id)} onClick={()=>setCollapsed(collapsed.includes(node.id)?collapsed.filter(id=>id!==node.id):[...collapsed,node.id])}>{collapsed.includes(node.id)?'▸':'▾'} {node.label}</button>:node.label}</div>{(['view','edit','publish'] as const).map(action=>action==='publish'&&!node.publish?<span key={action} className="muted">—</span>:<Checkbox key={action} disabled={disabled} label="" aria-label={node.label+' '+({view:'查看',edit:'编辑',publish:'发布'}[action])} checked={permissions[node.id+'.'+action]??false} onChange={event=>onChange(node.id+'.'+action,event.target.checked)}/>)}</div>{!collapsed.includes(node.id)&&node.children?.map(child=>row(child,depth+1))}</div>;}
  return <div className="stack"><div className="security-matrix"><strong>菜单 / 层级</strong><small>查看</small><small>编辑</small><small>发布</small></div>{permissionMenu.map(node=>row(node))}<small className="muted">展开和收起不改变设置；上级可见不自动授予后代动作。</small></div>;
}
