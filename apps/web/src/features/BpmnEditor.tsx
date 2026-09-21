import { useEffect, useRef, useState } from 'react';
import Modeler from 'bpmn-js/lib/Modeler';
import NavigatedViewer from 'bpmn-js/lib/NavigatedViewer';
import 'bpmn-js/dist/assets/diagram-js.css';
import 'bpmn-js/dist/assets/bpmn-font/css/bpmn.css';
import { Alert, Button } from '../ui/components';
export default function BpmnEditor({xml,readonly=false,onSave}:{xml:string;readonly?:boolean;onSave:(xml:string)=>Promise<void>}) {
  const container=useRef<HTMLDivElement>(null);const instance=useRef<Modeler|NavigatedViewer|null>(null);const [error,setError]=useState('');const [busy,setBusy]=useState(false);
  useEffect(()=>{if(!container.current)return;const model=readonly?new NavigatedViewer({container:container.current}):new Modeler({container:container.current});instance.current=model;let active=true;model.importXML(xml).then(()=>{if(active){const canvas=model.get<{zoom:(value:string|number,center?:boolean)=>number}>('canvas');canvas.zoom(canvas.zoom('fit-viewport',true)*.9);}}).catch((reason:unknown)=>{if(active)setError(reason instanceof Error?reason.message:'流程加载失败');});return()=>{active=false;model.destroy();instance.current=null;};},[xml,readonly]);
  return <>{error&&<Alert tone="red">{error}</Alert>}<div ref={container} className="bpmn-editor" aria-label="BPMN 流程设计器" />{!readonly&&<Button variant="secondary" busy={busy} onClick={async()=>{setBusy(true);try{const result=await instance.current?.saveXML({format:true});if(result?.xml)await onSave(result.xml);}catch(reason){setError(reason instanceof Error?reason.message:'保存失败');}finally{setBusy(false);}}}>保存流程图</Button>}</>;
}
