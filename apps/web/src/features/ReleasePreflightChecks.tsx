import type { ReleaseCheck } from '../data/release';
import { Skeleton } from '../ui/components';
export function ReleasePreflightChecks({checks,confirmed=false,canPublish=false}:{checks:ReleaseCheck[];confirmed?:boolean;canPublish?:boolean}){
  if(!checks.length)return <Skeleton/>;
  const displayed=[...checks,{id:'approval',label:'发布审批',passed:confirmed&&canPublish,detail:!canPublish?'缺少独立发布授权':confirmed?'高影响能力及生产发布已明确确认；提交时原子记录确认':'请在下方明确确认高影响能力及生产发布影响'}];
  const groups=[
    {label:'Business / Capability Version',ids:['immutable','business-capability']},
    {label:'角色与权限引用',ids:['roles']},
    {label:'Dependency Snapshot / PROD Binding',ids:['snapshot','knowledge','providers','binding','health']},
    {label:'模型能力与健康',ids:['model']},
    {label:'同版本回归验证',ids:['regression']},
    {label:'发布审批',ids:['approval']},
  ];
  return <div className="release-preflight-checks">{groups.map(group=>{const rows=displayed.filter(row=>group.ids.includes(row.id));const passed=rows.length===group.ids.length&&rows.every(row=>row.passed);return <div className="release-check" key={group.label}><strong className={passed?'release-check-pass':'release-check-blocked'}>{passed?'✓':'!'} {group.label}</strong><div><p>{rows.length===1?rows[0].detail:passed?'固定来源、依赖版本与绑定均通过':'存在缺失、变更或未验证证据'}</p>{(rows.length>1||rows.some(row=>row.evidence?.length))&&<details><summary>查看分类检查与固定证据</summary>{rows.map(row=><section key={row.id}><strong>{row.passed?'✓':'!'} {row.label}</strong><p>{row.detail}</p>{row.evidence&&<ul>{row.evidence.map((value,index)=><li key={index}>{value}</li>)}</ul>}</section>)}</details>}</div></div>;})}</div>;
}
