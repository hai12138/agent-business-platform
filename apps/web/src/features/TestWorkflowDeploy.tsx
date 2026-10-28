import { useState } from 'react';
import { DataError } from '../data/contracts';
import { platform } from '../data/service';
import { RuntimeRepository } from '../data/workflow-runtime';
import { useAccessGrant } from '../ui/access';
import { Alert, Button } from '../ui/components';

const runtime = new RuntimeRepository(platform.http);

/** One TEST workflow deployment for the exact Frozen version. A lost response is not posted again. */
export function TestWorkflowDeploy({ businessId, versionId }: { businessId: string; versionId: string }) {
  const allowed = useAccessGrant({ resource_type: 'workflow_deployment', action: 'deploy' });
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  const [pending, setPending] = useState(false);
  if (!allowed) return null;
  async function deploy() {
    if (busy || pending) return;
    setBusy(true);
    const storageKey = 'abp.test-deploy.' + versionId;
    const key = sessionStorage.getItem(storageKey) ?? crypto.randomUUID();
    sessionStorage.setItem(storageKey, key);
    try {
      const receipt = await runtime.deploy(businessId, versionId, key);
      setPending(receipt.state === 'pending' || receipt.state === 'outcome_unknown');
      setNotice('TEST 部署命令 ' + receipt.id + ' · ' + receipt.state + '。这不是发布，也不代表生产环境就绪。');
    } catch (error) {
      if (error instanceof DataError && error.code === 'network') {
        setPending(true);
        setNotice('部署结果待核对。请稍后读取同一命令，不要再次发起。');
      } else setNotice(error instanceof Error ? error.message : '部署未完成，请重新读取。');
    } finally { setBusy(false); }
  }
  return <div className="stack spaced"><Button variant="secondary" busy={busy} disabled={pending} onClick={() => void deploy()}>部署到 TEST</Button>{notice && <Alert>{notice}</Alert>}</div>;
}
