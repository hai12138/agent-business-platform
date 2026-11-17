import { describe, expect, it } from 'vitest';
import overviewSource from './AgentReleaseOverview.tsx?raw';
import portalSource from './RealOrdinaryConversation.tsx?raw';
import centerSource from './RealReleaseCenter.tsx?raw';
import wizardSource from './ReleaseWizard.tsx?raw';

describe('release wizard and overview wiring', () => {
  it('opens the wizard for ?configuration= and keeps the old technical cards in a collapsed advanced section', () => {
    expect(centerSource).toContain('{preselectedId && <ReleaseWizard');
    expect(centerSource).toContain('<details className="advanced-section spaced"><summary>高级（发布记录）</summary>');
    expect(centerSource).not.toContain('<details className="advanced-section spaced" open');
    expect(centerSource.indexOf('<AgentReleaseOverview')).toBeLessThan(centerSource.indexOf('高级（发布记录）'));
  });
  it('runs every step through the existing release-center commands and keeps production unavailable', () => {
    for (const op of ["'capture'", "'preflight'", "'promote'", "'channel_create'", "'channel_update'", "'channel_verify'", "'channel_bind'"]) expect(wizardSource).toContain(op);
    expect(wizardSource).toContain('晋升到正式环境将在后续步骤开放');
    expect(wizardSource).toContain('runReleaseCommand');
    expect(wizardSource).not.toMatch(/fetch\(/);
  });
  it('offers copy and open for the addresses with the LAN note and no QR code', () => {
    expect(wizardSource).toContain('ADDRESS_NOTE');
    expect(wizardSource).toContain('H5 二维码需要获准的二维码依赖，当前只提供链接');
    expect(wizardSource).toContain("'已复制' : '复制'");
    expect(wizardSource).not.toMatch(/qrcode|QRCode|qr-code/i);
  });
  it('offers pause, resume and disable per agent through the lifecycle commands', () => {
    expect(overviewSource).toContain("pause: '暂停', resume: '恢复', disable: '停用'");
    expect(overviewSource).toContain('ask.deployment.id, { expected_revision: ask.deployment.revision }');
  });
  it('opens /portal?agent= directly: reuse the newest conversation, else create one, else explain the denial', () => {
    expect(portalSource).toContain("params.get('agent')");
    expect(portalSource).toContain('reusableConversation(all, agentParam, channel)');
    expect(portalSource).toContain('runtime.listAll()');
    expect(portalSource).toContain('void openConversation(entry)');
    expect(portalSource).toContain('missingEntryText()');
    expect(portalSource).toContain('openDenialText(reason)');
  });
});

import sessionCards from './SessionTurnCards.tsx?raw';
describe('session failure reasons', () => {
  it('explains the idle-timeout failure in Chinese next to the generic failure text', () => {
    expect(sessionCards).toContain("agent_session_host_idle_timeout: '模型响应时间过长，会话连接已中断；可能已保存部分回复，请重新发送'");
    expect(sessionCards).toContain('SESSION_FAILURE_REASONS[view.errorCode]');
  });
});
