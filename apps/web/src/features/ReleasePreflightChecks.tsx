import type { ReleaseCheck } from '../data/release';
import { Skeleton } from '../ui/components';
export function ReleasePreflightChecks({checks}:{checks:ReleaseCheck[]}){
  if(!checks.length)return <Skeleton/>;
  const groups=[
    {label:'Business / Capability Version',ids:['immutable','business-capability']},
    {label:'角色与权限引用',ids:['roles']},
    {label:'Dependency Snapshot / PROD Binding',ids:['snapshot','knowledge','providers','binding','health']},
    {label:'模型能力与健康',ids:['model']},
    {label:'同版本回归验证',ids:['regression']},
    {label:'发布审批',ids:['approval']},
  ];
  return <div className="release-preflight-checks">{groups.map(group=>{const rows=checks.filter(row=>group.ids.includes(row.id));const passed=rows.length===group.ids.length&&rows.every(row=>row.passed);return <div className="release-check" key={group.label}><strong className={passed?'release-check-pass':'release-check-blocked'}>{passed?'✓':'!'} {group.label}</strong><div><p>{rows.length===1?rows[0].detail:passed?'固定来源、依赖版本与绑定均通过':'存在缺失、变更或未验证证据'}</p>{(rows.length>1||rows.some(row=>row.evidence?.length))&&<details><summary>查看分类检查与固定证据</summary>{rows.map(row=><section key={row.id}><strong>{row.passed?'✓':'!'} {row.label}</strong><p>{row.detail}</p>{row.evidence&&<ul>{row.evidence.map((value,index)=><li key={index}>{value}</li>)}</ul>}</section>)}</details>}</div></div>;})}</div>;
}
