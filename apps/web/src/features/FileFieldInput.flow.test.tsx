import { Children, isValidElement, type ReactElement, type ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { Button, Input, Select } from '../ui/components';
import { FileFieldInput } from './FileFieldInput';

const h = vi.hoisted(() => ({
  slots: [] as unknown[], cursor: 0, effects: [] as (() => void | (() => void))[],
  client: {} as Record<string, ReturnType<typeof vi.fn>>,
}));
vi.mock('react', async original => {
  const actual = await original<typeof import('react')>();
  return {
    ...actual,
    useState: (initial: unknown) => {
      const index = h.cursor++;
      if (!(index in h.slots)) h.slots[index] = typeof initial === 'function' ? (initial as () => unknown)() : initial;
      return [h.slots[index], (value: unknown) => { h.slots[index] = typeof value === 'function' ? (value as (old: unknown) => unknown)(h.slots[index]) : value; }];
    },
    useEffect: (effect: () => void | (() => void)) => { h.effects.push(effect); },
    useCallback: (callback: unknown) => callback,
  };
});
vi.mock('../data/access', () => ({ access: { session: vi.fn(async () => ({ subject_type: 'human', subject_id: 'user-1' })) }, accessToken: {} }));
vi.mock('../data/service', () => ({ platform: { http: {} } }));
vi.mock('../data/content', () => ({ ContentClient: class { capabilities = async () => ({ media_types: ['text/plain'] }); } }));
vi.mock('../data/attachments', () => ({ AttachmentClient: class { constructor() { return h.client; } } }));

type Props = Record<string, unknown>;
function elements(node: ReactNode): ReactElement<Props>[] {
  return Children.toArray(node).flatMap(child => isValidElement<Props>(child) ? [child, ...elements(child.props.children as ReactNode)] : []);
}
const flush = async () => { for (let i = 0; i < 30; i++) await Promise.resolve(); };
const row = (id: string, purpose: string) => ({ id, purpose, state: 'attached' });
async function mount(props: { value: string | null; readOnly?: boolean; onChange?: (value: string | null) => void }) {
  const render = () => { h.cursor = 0; h.effects = []; return FileFieldInput({ fieldName: '简历附件', instanceId: 'instance-1', ...props }); };
  render(); h.effects.forEach(effect => effect()); await flush();
  return render();
}

beforeEach(() => {
  vi.stubGlobal('window', { sessionStorage: {} });
  h.slots = []; h.cursor = 0; h.effects = [];
  h.client = {
    page: vi.fn(async () => [row('att-1', '简历附件'), row('att-2', '作品集')]),
    currentRevision: vi.fn(async () => 4),
    upload: vi.fn(async () => undefined),
    attach: vi.fn(async () => undefined),
    download: vi.fn(async () => new Blob(['x'])),
  };
});

describe('FileFieldInput flows', () => {
  it('lists this instance\'s attached files by purpose and selects one', async () => {
    const onChange = vi.fn();
    const tree = await mount({ value: null, onChange });
    const select = elements(tree).find(item => item.type === Select)!;
    const options = elements(select.props.children as ReactNode).map(item => String(item.props.children));
    expect(options).toEqual(['请选择本流程已有附件', '简历附件', '作品集']);
    (select.props.onChange as (event: unknown) => void)({ target: { value: 'att-2' } });
    expect(onChange).toHaveBeenCalledWith('att-2');
  });

  it('uploads a new file with the field name as purpose, attaches it and selects it', async () => {
    const onChange = vi.fn();
    const tree = await mount({ value: null, onChange });
    h.client.page.mockResolvedValue([row('att-1', '简历附件'), row('att-3', '简历附件')]);
    const file = new File(['hello'], 'cv.txt', { type: 'text/plain' });
    const input = elements(tree).find(item => item.type === Input && item.props.type === 'file')!;
    (input.props.onChange as (event: unknown) => void)({ target: { files: [file] } });
    await flush();
    expect(h.client.currentRevision).toHaveBeenCalled();
    expect(h.client.upload).toHaveBeenCalledWith(file, expect.objectContaining({ media_types: ['text/plain'] }), 4);
    expect(h.client.attach).toHaveBeenCalledWith('简历附件');
    expect(onChange).toHaveBeenCalledWith('att-3');
  });

  it('shows the attachment purpose, not the id, when read only and downloads it', async () => {
    vi.stubGlobal('URL', { createObjectURL: () => 'blob:x', revokeObjectURL: () => undefined });
    const click = vi.fn();
    vi.stubGlobal('document', { createElement: () => ({ click }) });
    const tree = await mount({ value: 'att-1', readOnly: true });
    const shown = elements(tree).find(item => item.type === Input)!;
    expect(shown.props.value).toBe('简历附件');
    expect(JSON.stringify(shown.props)).not.toContain('att-1');
    const button = elements(tree).find(item => item.type === Button)!;
    (button.props.onClick as () => void)();
    await flush();
    expect(h.client.download).toHaveBeenCalledWith(expect.objectContaining({ id: 'att-1' }));
    expect(click).toHaveBeenCalled();
    vi.stubGlobal('window', { sessionStorage: {} });
  });

  it('reports an upload failure without selecting anything', async () => {
    const onChange = vi.fn();
    const tree = await mount({ value: null, onChange });
    h.client.upload.mockRejectedValue(new Error('文件类型不允许'));
    const input = elements(tree).find(item => item.type === Input && item.props.type === 'file')!;
    (input.props.onChange as (event: unknown) => void)({ target: { files: [new File(['x'], 'a.txt')] } });
    await flush();
    expect(onChange).not.toHaveBeenCalled();
    expect(h.client.attach).not.toHaveBeenCalled();
  });
});
