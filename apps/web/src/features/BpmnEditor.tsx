import { useEffect, useRef, useState } from 'react';
import Modeler from 'bpmn-js/lib/Modeler';
import NavigatedViewer from 'bpmn-js/lib/NavigatedViewer';
import 'bpmn-js/dist/assets/diagram-js.css';
import 'bpmn-js/dist/assets/bpmn-font/css/bpmn.css';
import { Alert, Button } from '../ui/components';
import { withBpmnDiagram } from '../data/bpmn-layout';
import { translateBpmn } from './bpmn-translate';
type Box = { x: number; y: number; width: number; height: number };
type CanvasViewport = { zoom: (value?: string | number, center?: boolean) => number; resized: () => void; viewbox: (box?: Box) => Box & { inner: Box; outer: { width: number; height: number } } };
type LabelBounds = Box;
/** Fit beside the modeler palette, which otherwise covers the leftmost elements. */
function fitDiagram(canvas: CanvasViewport, container: HTMLElement | null) {
  const { inner, outer } = canvas.viewbox();
  const palette = container?.querySelector('.djs-palette')?.getBoundingClientRect();
  const left = palette && container ? palette.right - container.getBoundingClientRect().left + 16 : 0;
  const width = outer.width - left - 16, height = outer.height - 32;
  if (!inner.width || !inner.height || width <= 0 || height <= 0) { canvas.zoom(canvas.zoom('fit-viewport', true) * .9); return; }
  const scale = Math.min(2, Math.min(width / inner.width, height / inner.height) * .9);
  const x = left + (width - inner.width * scale) / 2, y = (outer.height - inner.height * scale) / 2;
  canvas.viewbox({ x: inner.x - x / scale, y: inner.y - y / scale, width: outer.width / scale, height: outer.height / scale });
}
class LabelBoundsPadding {
  static $inject = ['textRenderer'];
  constructor(textRenderer: { getExternalLabelBounds: (bounds: LabelBounds, text: string) => LabelBounds }) {
    const measure = textRenderer.getExternalLabelBounds.bind(textRenderer);
    // diagram-js 15.26.0 wraps at width >= box width. Integer-width CJK needs a 1px measurement gutter.
    textRenderer.getExternalLabelBounds = (bounds, text) => {
      const result = measure(bounds, text);
      return { ...result, x: result.x - .5, width: result.width + 1 };
    };
  }
}
export default function BpmnEditor({xml,readonly=false,onSave,onSelect}:{xml:string;readonly?:boolean;onSave:(xml:string)=>Promise<void>;onSelect?:(id:string)=>void}) {
  const container=useRef<HTMLDivElement>(null);const instance=useRef<Modeler|NavigatedViewer|null>(null);const [error,setError]=useState('');const [busy,setBusy]=useState(false);
  const [ready, setReady] = useState(false);
  const selectRef=useRef(onSelect);selectRef.current=onSelect;
  useEffect(() => {
    if (!container.current) return;
    const config = { container: container.current, additionalModules: [{ __init__: ['labelBoundsPadding'], labelBoundsPadding: ['type', LabelBoundsPadding] }, { translate: ['value', translateBpmn] }], textRenderer: { defaultStyle: { fontFamily: getComputedStyle(container.current).fontFamily, fontSize: 12 }, externalStyle: { fontSize: 12 } } };
    const model = readonly ? new NavigatedViewer(config) : new Modeler(config);
    model.get<{on:(event:string,callback:(event:{element?:{id?:string}})=>void)=>void}>('eventBus').on('element.click',event=>{if(event.element?.id)selectRef.current?.(event.element.id);});
    instance.current = model; let active = true; let resize: ResizeObserver | undefined;
    const load = async () => {
      await document.fonts.ready;
      if (!active) return;
      await model.importXML(withBpmnDiagram(xml));
      if (!active) return;
      const canvas = model.get<CanvasViewport>('canvas');
      fitDiagram(canvas, container.current);
      resize = new ResizeObserver(() => canvas.resized());
      if (container.current) resize.observe(container.current);
      setError(''); setReady(true);
    };
    void load().catch((reason: unknown) => { if (active) { setReady(false); setError(reason instanceof Error ? reason.message : '流程加载失败'); } });
    return () => { active = false; resize?.disconnect(); model.destroy(); instance.current = null; };
  }, [xml, readonly]);
  const zoom = (direction: 'in' | 'out' | 'fit') => {
    const canvas = instance.current?.get<CanvasViewport>('canvas'); if (!canvas || !ready) return;
    if (direction === 'fit') fitDiagram(canvas, container.current);
    else canvas.zoom(Math.min(2, Math.max(.2, canvas.zoom() * (direction === 'in' ? 1.2 : 1 / 1.2))), true);
  };
  return <>{error&&<Alert tone="red">{error}</Alert>}<div className="bpmn-workspace"><div className="bpmn-toolbar" role="group" aria-label="流程图视图"><Button variant="ghost" aria-label="缩小流程图" disabled={!ready} onClick={() => zoom('out')}>−</Button><Button variant="ghost" onClick={() => zoom('fit')} disabled={!ready}>适应画布</Button><Button variant="ghost" aria-label="放大流程图" disabled={!ready} onClick={() => zoom('in')}>＋</Button></div><div ref={container} className="bpmn-editor" aria-label="BPMN 流程设计器" /></div>{!readonly&&<Button variant="secondary" busy={busy} onClick={async()=>{setBusy(true);try{const result=await instance.current?.saveXML({format:true});if(result?.xml)await onSave(result.xml);}catch(reason){setError(reason instanceof Error?reason.message:'保存失败');}finally{setBusy(false);}}}>保存流程图</Button>}</>;
}
