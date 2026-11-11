import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { ReadinessPanel } from '../features/BusinessAgentShared';
import {
  READINESS_DEPENDENCY_KINDS, READINESS_DETAIL_FALLBACK, READINESS_DETAIL_STRINGS, readinessDetail, readinessDetailText,
} from './readiness-text';
import type { BusinessReadiness } from './business-workspace';
import readinessSource from '../../../api/agent_platform_api/business/readiness.py?raw';
import executableSource from '../../../api/agent_platform_api/business/executable.py?raw';
import pluginSource from '../../../api/agent_platform_api/plugin_runtime/qualification.py?raw';
import automationSource from '../../../api/agent_platform_api/automation/qualification.py?raw';
import triggerSource from '../../../api/agent_platform_api/automation/trigger_qualification.py?raw';

const chinese = /[\u4e00-\u9fff]/;
function backendStrings(): string[] {
  const found = new Set<string>();
  const readinessPatterns = [/detail=\s*"([^"{]*)"/g, /\bfact\(\s*[^,]+,\s*[^,]+,\s*"([^"]+)"/g, /^\s+"([A-Z][^"]*(?:requirement|confirmation|reference))",?$/gm, /or "([^"]+)"/g, /fact\(\s*"[^"]*",\s*[^"]*"([^"]+)"/g];
  const guardPatterns = [/(?:DeploymentNotReady|Error)\(\s*"([^"{]+)"/g, /^PROFILE = "([^"]+)"/gm];
  for (const [source, patterns] of [[readinessSource, readinessPatterns], [executableSource, guardPatterns], [pluginSource, guardPatterns], [automationSource, guardPatterns], [triggerSource, guardPatterns]] as const) {
    for (const pattern of patterns) for (const match of source.matchAll(pattern)) found.add(match[1]);
  }
  return [...found];
}

describe('readiness detail text', () => {
  it('maps every enumerated backend detail string to Chinese', () => {
    expect(READINESS_DETAIL_STRINGS.length).toBeGreaterThanOrEqual(90);
    for (const detail of READINESS_DETAIL_STRINGS) {
      const text = readinessDetailText('workflow', detail);
      expect(text, detail).toMatch(chinese);
      expect(text, detail).not.toBe(detail);
      expect(readinessDetail('workflow', detail).title, detail).toBeUndefined();
    }
  });

  it('covers every detail string the backend source can emit', () => {
    const emitted = backendStrings().filter(value => value !== 'plugin_runtime/profile' && !value.includes('{'));
    expect(emitted.length).toBeGreaterThan(60);
    const missing = emitted.filter(value => !READINESS_DETAIL_STRINGS.includes(value) && !/^Exact .* version reference$/.test(value));
    expect(missing).toEqual([]);
  });

  it('maps exact dependency reference details for every resource kind', () => {
    for (const kind of READINESS_DEPENDENCY_KINDS) {
      const text = readinessDetailText('fields/x/egress', `Exact ${kind} version reference`);
      expect(text).toMatch(/^已固定的.+版本引用$/);
      expect(text).toMatch(chinese);
    }
    expect(readinessDetailText('fields/x/egress', 'Exact future_kind version reference')).toBe('已固定的资源版本引用');
  });

  it('passes requirement descriptions and Chinese text through and falls back with a tooltip otherwise', () => {
    expect(readinessDetail('requirement/abc', 'Original English requirement')).toEqual({ text: 'Original English requirement' });
    expect(readinessDetail('data_schema', '已有中文说明')).toEqual({ text: '已有中文说明' });
    expect(readinessDetail('x', 'mismatched tag: line 3, column 5')).toEqual({ text: READINESS_DETAIL_FALLBACK, title: 'mismatched tag: line 3, column 5' });
    expect(READINESS_DETAIL_FALLBACK).toBe('检查项未通过（原因见业务设计器）');
  });

  it('renders Chinese in the readiness panel and keeps the original in a tooltip for unknown text', () => {
    const value: BusinessReadiness = {
      facts: [
        { label: 'workflow', state: 'Confirmed', detail: 'Connected, typed BPMN definition' },
        { label: 'workflow/executable', state: 'Conflict', detail: 'explicit outcome routing required' },
        { label: 'node/x/role', state: 'Needs Confirmation', detail: 'Human task needs an existing global Business Role requirement' },
        { label: 'production_evidence', state: 'Needs Confirmation', detail: 'Testing and production approval are outside S2' },
        { label: 'odd', state: 'Needs Confirmation', detail: 'Totally unknown English' },
      ],
      confirmed: 1, total: 5, design: false, test: false, production: false,
    };
    const html = renderToStaticMarkup(<ReadinessPanel value={value} />);
    expect(html).toContain('流程图完整连通，各步骤类型明确');
    expect(html).toContain('需要明确按办理结果走向');
    expect(html).toContain('人工步骤需要指定一个已有的业务角色');
    expect(html).toContain('测试与生产环境审批不在本阶段范围内');
    expect(html).toContain('检查项未通过（原因见业务设计器）');
    expect(html).toContain('title="Totally unknown English"');
    expect(html).not.toContain('>Connected');
    expect(html).not.toContain('>Human task');
  });
});

describe('file field readiness fact', () => {
  const detail = 'File field cannot be required at start; collect it in a human task';
  it('has a Chinese text, is enumerated, and is emitted by the backend source', () => {
    expect(READINESS_DETAIL_STRINGS).toContain(detail);
    expect(readinessDetailText('field/a/file-start', detail)).toBe('附件字段不能在发起时必填，请在人工步骤中收集');
    expect(readinessSource).toContain(detail);
  });
});
