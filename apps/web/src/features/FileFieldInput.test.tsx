import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { RuntimeField } from '../data/workflow-runtime-contract';
import { RuntimeFields } from './RuntimeInteraction';
import { TerminateTestInstance } from './TerminateTestInstances';

const validation = { minimum: null, maximum: null, min_length: null, max_length: null, choices: [] };
const field = (value: string | null): RuntimeField => ({ id: 'a9100000-0000-4000-8000-000000000001', label: '简历附件', section: '', field_type: 'file', required: true, readonly: false, validation, value }) as RuntimeField;

describe('file fields', () => {
  it('shows the start hint without an instance and never the raw id', () => {
    const html = renderToStaticMarkup(<RuntimeFields fields={[field(null)]} values={{}} onChange={() => undefined} />);
    expect(html).toContain('发起后在待办中上传');
    expect(html).not.toContain('需要已批准的附件能力');
  });

  it('renders the select and upload for an editable field with an instance', () => {
    const html = renderToStaticMarkup(<RuntimeFields instanceId="a9100000-0000-4000-8000-000000000002" fields={[field(null)]} values={{}} onChange={() => undefined} />);
    expect(html).toContain('请选择本流程已有附件');
    expect(html).toContain('上传文件 简历附件');
  });

  it('renders a read-only value as a name placeholder, not the attachment id', () => {
    const id = 'a9100000-0000-4000-8000-0000000000aa';
    const html = renderToStaticMarkup(<RuntimeFields instanceId="a9100000-0000-4000-8000-000000000002" fields={[{ ...field(id), readonly: true }]} values={{}} />);
    expect(html).toContain('已附加文件');
    expect(html).not.toContain(id);
  });
});

describe('terminate button', () => {
  it('is offered only for non-ended instances', () => {
    expect(renderToStaticMarkup(<TerminateTestInstance instance={{ id: 'i', revision: 1, workflow_state: 'running' }} />)).toContain('终止测试流程');
    expect(renderToStaticMarkup(<TerminateTestInstance instance={{ id: 'i', revision: 1, workflow_state: 'cancelled' }} />)).toBe('');
  });
});
