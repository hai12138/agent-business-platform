import type { RecordModel } from '../data/contracts';
import { businessWorkspace } from '../data/business-workspace';
import { Alert, Button, Modal } from '../ui/components';
import { navigate } from '../ui/router';

/** Business-supplied context; the independent Resource Center never infers a requirement. */
export function BusinessResourceGap({record,open,onClose}:{record:RecordModel|undefined;open:boolean;onClose:()=>void}) {
  const blueprint=record?businessWorkspace.blueprint(record):undefined;
  const node=blueprint?.nodes.find(item=>(item.kind==='action'||item.kind==='query')&&!item.capabilityRef)??blueprint?.nodes[0];
  const gap=String(record?.fields.gap_name??blueprint?.extraDependencies[0]??'能力契约待确认');
  const sourceNode=String(record?.fields.gap_node??node?.id??'');
  const parameters=new URLSearchParams({business:record?.id??'',node:sourceNode,gap});
  return <Modal open={open} title={(record?.name??'业务')+'缺口补充'} onClose={onClose} footer={<><Button onClick={()=>navigate('/resources/capabilities?'+parameters.toString())}>查看已有候选能力</Button><Button variant="secondary" onClick={()=>navigate('/resources/capabilities?import=api&'+parameters.toString())}>导入补充API文档</Button></>}>
    <Alert tone="amber" title={'来源：'+(record?.name??'当前业务')+' / '+String(record?.fields.gap_node_name??node?.name??'待确认节点')+' · Missing Dependency'}>此入口携带 Business 的明确缺口；独立数据接入入口不会自行推断业务需求。</Alert>
    <p className="spaced">所需输入：{String(record?.fields.gap_input??'需由业务负责人确认输入契约')}</p>
    <p className="spaced">标准输出：{String(record?.fields.gap_output??'需由业务负责人确认输出契约')}</p>
    <p className="spaced">{gap} · 候选接口验证前不满足生产要求。</p>
    <p className="spaced">新增或修改资源需确认契约、测试、发布后，再返回业务显式绑定；不自动创建或授权。</p>
  </Modal>;
}
