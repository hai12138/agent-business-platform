import { Children, isValidElement, type ReactNode } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import BpmnEditor from './BpmnEditor';
import { translateBpmn } from './bpmn-translate';
import { withBpmnDiagram } from '../data/bpmn-layout';

type Box = { x: number; y: number; width: number; height: number };
type TextRenderer = { getExternalLabelBounds: (bounds: Box, text: string) => Box };
type Options = {
  container: unknown;
  additionalModules: {
    __init__?: string[];
    labelBoundsPadding?: [string, new (renderer: TextRenderer) => unknown];
    translate?: [string, typeof translateBpmn];
  }[];
};
const h = vi.hoisted(() => {
  const canvas = {
    viewbox: vi.fn(() => ({ inner: { x: 0, y: 0, width: 500, height: 300 }, outer: { width: 800, height: 600 } })),
    resized: vi.fn(), zoom: vi.fn(),
  };
  const eventBus = { on: vi.fn() };
  return {
    refs: [] as { current: unknown }[], effects: [] as (() => void | (() => void))[],
    modeler: vi.fn<(options: Options) => void>(), viewer: vi.fn<(options: Options) => void>(),
    model: { get: vi.fn((name: string) => name === 'canvas' ? canvas : eventBus), importXML: vi.fn(), saveXML: vi.fn(), destroy: vi.fn() },
    canvas, eventBus, observe: vi.fn(), disconnect: vi.fn(),
  };
});
vi.mock('react', async original => ({ ...await original<typeof import('react')>(),
  useRef: (initial: unknown) => { const ref = { current: initial }; h.refs.push(ref); return ref; },
  useState: (initial: unknown) => [initial, vi.fn()],
  useEffect: (effect: () => void | (() => void)) => { h.effects.push(effect); },
}));
vi.mock('bpmn-js/lib/Modeler', () => ({ default: class { constructor(options: Options) { h.modeler(options); return h.model; } } }));
vi.mock('bpmn-js/lib/NavigatedViewer', () => ({ default: class { constructor(options: Options) { h.viewer(options); return h.model; } } }));

function buttons(node: ReactNode): { children?: ReactNode; onClick?: () => Promise<void> }[] {
  return Children.toArray(node).flatMap(child => {
    if (!isValidElement<{ children?: ReactNode; onClick?: () => Promise<void> }>(child)) return [];
    return [...(child.props.onClick ? [child.props] : []), ...buttons(child.props.children)];
  });
}
beforeEach(() => {
  h.refs = []; h.effects = []; vi.clearAllMocks();
  vi.stubGlobal('document', { fonts: { ready: Promise.resolve() } });
  vi.stubGlobal('getComputedStyle', () => ({ fontFamily: 'Synthetic font' }));
  vi.stubGlobal('ResizeObserver', class { observe = h.observe; disconnect = h.disconnect; });
  h.model.importXML.mockResolvedValue({ warnings: [] });
  h.model.saveXML.mockResolvedValue({ xml: '<retained name="User task" id="raw-node-id"/>' });
});
afterEach(() => { vi.unstubAllGlobals(); });

it.each([false, true])('injects translation into readonly=%s without replacing diagram behavior', async readonly => {
  const xml = '<bpmn:definitions><bpmn:process id="raw-process"><bpmn:task id="raw-node-id" name="User task"/></bpmn:process></bpmn:definitions>';
  const onSave = vi.fn().mockResolvedValue(undefined), onSelect = vi.fn();
  const tree = BpmnEditor({ xml, readonly, onSave, onSelect });
  const container = { querySelector: () => null };
  h.refs[0].current = container;
  const cleanup = h.effects[0]();
  try {
    const constructor = readonly ? h.viewer : h.modeler;
    expect(constructor).toHaveBeenCalledTimes(1);
    expect(readonly ? h.modeler : h.viewer).not.toHaveBeenCalled();
    const options = constructor.mock.calls[0][0];
    expect(options.container).toBe(container);
    const translation = options.additionalModules.find(module => module.translate)?.translate;
    expect(translation).toEqual(['value', translateBpmn]);
    const padding = options.additionalModules.find(module => module.labelBoundsPadding);
    expect(padding?.__init__).toContain('labelBoundsPadding');
    expect(padding?.labelBoundsPadding?.[0]).toBe('type');
    const Padding = padding!.labelBoundsPadding![1];
    const bounds = { x: 4, y: 8, width: 40, height: 20 };
    const textRenderer: TextRenderer = { getExternalLabelBounds: vi.fn(() => bounds) };
    new Padding(textRenderer);
    expect(textRenderer.getExternalLabelBounds(bounds, '原始标签')).toEqual({ ...bounds, x: 3.5, width: 41 });
    for (let i = 0; i < 5; i++) await Promise.resolve();
    expect(h.model.importXML).toHaveBeenCalledExactlyOnceWith(withBpmnDiagram(xml));
    expect(h.model.importXML.mock.calls[0][0]).toContain('name="User task"');
    expect(h.observe).toHaveBeenCalledExactlyOnceWith(container);
    expect(h.canvas.viewbox).toHaveBeenCalledTimes(2);
    expect(h.eventBus.on.mock.calls[0][0]).toBe('element.click');
    h.eventBus.on.mock.calls[0][1]({ element: { id: 'raw-node-id' } });
    expect(onSelect).toHaveBeenCalledExactlyOnceWith('raw-node-id');
    const save = buttons(tree).find(button => button.children === '保存流程图');
    if (readonly) {
      expect(save).toBeUndefined();
      expect(h.model.saveXML).not.toHaveBeenCalled();
      expect(onSave).not.toHaveBeenCalled();
    } else {
      await save!.onClick!();
      expect(h.model.saveXML).toHaveBeenCalledExactlyOnceWith({ format: true });
      expect(onSave).toHaveBeenCalledExactlyOnceWith('<retained name="User task" id="raw-node-id"/>');
    }
  } finally { if (cleanup) cleanup(); }
  expect(h.disconnect).toHaveBeenCalledTimes(1);
  expect(h.model.destroy).toHaveBeenCalledTimes(1);
});
