import { useState } from 'react';
import { access, type PolicyInput, type RolePolicies } from '../data/access';
import { DataError, type RecordModel } from '../data/contracts';
import { Alert, Button, Field, Input, Modal, Select } from '../ui/components';

function kept(policies: RolePolicies): PolicyInput[] {
  return policies.policies.map(rule => ({
    action: rule.action, resource_type: rule.resource_type, effect: rule.effect, scope: rule.scope,
    resource_ids: [...rule.resource_ids], environment: rule.environment,
    business_id: rule.business_id, business_version_id: rule.business_version_id,
  }));
}

/** Adds one business-capability grant without dropping the role's other saved rules. */
export function BusinessRoleCapabilityGrant({ role, onClose }: { role: RecordModel; onClose: () => void }) {
  const [action, setAction] = useState<'query' | 'action'>('query');
  const [businessId, setBusinessId] = useState('');
  const [versionId, setVersionId] = useState('');
  const [capabilityId, setCapabilityId] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  async function save() {
    if (busy) return;
    setBusy(true);
    setNotice('');
    try {
      const current = await access.rolePolicies('business', role.id);
      const rule: PolicyInput = {
        action, resource_type: 'business_capability', effect: 'allow', scope: 'explicit_resources',
        resource_ids: [capabilityId], environment: 'TEST', business_id: businessId, business_version_id: versionId,
      };
      const saved = await access.replaceRolePolicies('business', role.id, current.policy_version, [...kept(current), rule]);
      setNotice('业务能力权限已保存 · 策略版本 ' + saved.policy_version + '。角色名称和成员关系不会自动授权。');
    } catch (error) {
      setNotice(error instanceof DataError ? error.message : '保存未完成，当前输入保留。');
    } finally { setBusy(false); }
  }
  return <Modal open title="业务能力权限" onClose={onClose} footer={<><Button variant="secondary" disabled={busy} onClick={onClose}>关闭</Button><Button busy={busy} onClick={() => void save()}>保存能力权限</Button></>}>
    <Alert>只追加这一条查询或操作许可。其余已保存规则会原样提交，服务端仍会整组校验。</Alert>
    <div className="form-layout">
      <Field label="动作"><Select value={action} onChange={event => setAction(event.target.value as 'query' | 'action')}><option value="query">查询</option><option value="action">操作</option></Select></Field>
      <Field label="业务"><Input value={businessId} onChange={event => setBusinessId(event.target.value)} /></Field>
      <Field label="业务版本"><Input value={versionId} onChange={event => setVersionId(event.target.value)} /></Field>
      <Field label="业务能力"><Input value={capabilityId} onChange={event => setCapabilityId(event.target.value)} /></Field>
    </div>
    {notice && <Alert>{notice}</Alert>}
  </Modal>;
}
