import {useEffect,useRef,useState} from 'react';
import {AttachmentClient,type Attachment} from '../data/attachments';
import {ContentClient,type ContentCapabilities,type ContentFile} from '../data/content';
import {accessToken} from '../data/access';
import {platform} from '../data/service';
import {userError} from '../data/user-display';
import {Alert,Button,Field,Input,Modal,Table} from '../ui/components';
import {AttachmentPreview} from './AttachmentPreview';
import {saveBlob,sizeLimitText} from './attachment-files';

export function ConversationAttachments({conversation,actor,kind='conversation'}:{conversation:string;actor:string;kind?:'conversation'|'instance'}){
  const [open,setOpen]=useState(false);
  return <><Button variant="secondary" onClick={()=>setOpen(true)}>{kind==='instance'?'实例附件':'会话附件'}</Button>{open&&<AttachmentDialog kind={kind} key={kind+':'+conversation+':'+actor} conversation={conversation} actor={actor} close={()=>setOpen(false)}/>}</>;
}

function AttachmentDialog({conversation,actor,kind,close}:{conversation:string;actor:string;kind:'conversation'|'instance';close:()=>void}){
  const [client]=useState(()=>{try{return new AttachmentClient(platform.http,conversation,actor,window.sessionStorage,accessToken,kind);}catch{return null;}});
  const [rows,setRows]=useState<Attachment[]>([]),[caps,setCaps]=useState<ContentCapabilities|null>(null);
  const [file,setFile]=useState<File|null>(null),[ready,setReady]=useState<ContentFile|null>(null);
  const [purpose,setPurpose]=useState(''),[error,setError]=useState(client?'':'附件恢复存储不可用，未发送操作');
  const [notice,setNotice]=useState(''),[busy,setBusy]=useState(false),[tick,setTick]=useState(0);
  const [contextRevision,setContextRevision]=useState<number|null>(null);
  const [remove,setRemove]=useState<Attachment|null>(null);
  const [preview,setPreview]=useState<{blob:Blob|null;name:string}>({blob:null,name:''});
  const active=useRef(true);
  useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
  useEffect(()=>{if(!client)return;let current=true;setRows([]);setReady(null);setCaps(null);setContextRevision(null);
    Promise.all([client.currentRevision(),client.page(),new ContentClient(platform.http).capabilities().catch(()=>null),client.pending()==='ready'?client.readyFile():Promise.resolve(null)]).then(([currentRevision,items,cap,uploaded])=>{if(current){setContextRevision(currentRevision);setRows(items);setCaps(cap);setReady(uploaded);}}).catch(reason=>{if(current)setError(reason instanceof Error?reason.message:'附件读取失败');});
    return()=>{current=false;};
  },[client,tick]);
  async function run(action:()=>Promise<unknown>,success:string){if(busy||!client)return;const generation=accessToken.snapshot();setBusy(true);setError('');setNotice('');setRows([]);setReady(null);try{await action();if(active.current&&generation===accessToken.snapshot()){setNotice(success);setFile(null);setPurpose('');setRemove(null);}}catch(reason){if(active.current&&generation===accessToken.snapshot()){setError(reason instanceof Error?reason.message:'附件操作失败');setFile(null);setPurpose('');setRemove(null);}}finally{if(active.current&&generation===accessToken.snapshot()){setBusy(false);setTick(value=>value+1);}}}
  const pending=client?.pending(),contextLabel=kind==='instance'?'实例':'会话';
  return <Modal open title={contextLabel+'附件'} onClose={close} dismissible={!busy} footer={<Button variant="secondary" disabled={busy} onClick={close}>关闭</Button>}>
    <p>附件仅关联当前{contextLabel}。上传后需要单独确认关联；智能体可以读取本对话附件的文字内容；提交业务时会把所选文件关联到对应流程。</p>
    {error&&<Alert tone="red">{userError(error)}</Alert>}{notice&&<Alert tone="green">{notice}</Alert>}
    {pending&&pending!=='ready'&&<Alert tone="amber" title="附件结果待核实">已保留原{contextLabel}的回执标识，关闭或切换页面不会重发。<Button disabled={busy} onClick={()=>void run(()=>client!.recover(),'回执查询完成，请核对当前附件状态')}>核实附件回执</Button></Alert>}
    {pending==='ready'&&<Alert title="文件已保存，尚未关联">{ready?<><p>{ready.name} · {ready.byte_length} 字节</p><Field label="附件用途"><Input aria-label="附件用途" value={purpose} maxLength={500} disabled={busy} onChange={event=>setPurpose(event.target.value)}/></Field><Button disabled={busy||!purpose.trim()||contextRevision===null} onClick={()=>void run(()=>client!.attach(purpose),'附件已关联当前'+contextLabel)}>确认关联当前{contextLabel}</Button></>:<p>正在重新核验已保存文件与当前{contextLabel}权限。</p>}<Button variant="secondary" disabled={busy} onClick={()=>void run(async()=>client!.cancel(),'已取消关联；已保存文件保留')}>取消关联</Button></Alert>}
    {!pending&&<><Field label="选择文件"><Input aria-label={'选择'+contextLabel+'附件'} type="file" disabled={busy||!caps||!client||contextRevision===null} onChange={event=>setFile(event.target.files?.[0]??null)}/></Field><p className="muted">{caps?sizeLimitText(caps.file_max_bytes):''}</p><Button disabled={busy||!caps||!file||!client||contextRevision===null} onClick={()=>void run(()=>client!.upload(file!,caps!,contextRevision!),'文件已保存，请填写用途并确认关联')}>上传文件</Button></>}
    <Table rows={rows} rowKey={row=>row.id} columns={[
      {key:'purpose',title:'用途',render:row=>row.purpose},
      {key:'file',title:'文件',render:row=>row.file_id},
      {key:'state',title:'状态',render:row=>row.state==='attached'?'已关联':'已撤销'},
      {key:'remove',title:'操作',render:row=>row.state==='attached'?<><Button variant="ghost" disabled={busy} onClick={()=>void run(async()=>{const blob=await client!.download(row);if(!active.current)return;saveBlob(blob,row.file_id);},'原文件已下载')}>下载原文件</Button><Button variant="ghost" disabled={busy} onClick={()=>void run(async()=>{const blob=await client!.download(row);if(!active.current)return;setPreview({blob,name:row.file_id});},'')}>预览</Button><Button variant="ghost" disabled={busy||!!pending||contextRevision===null||!client?.canRemove(row)} onClick={()=>setRemove(row)}>撤销关联</Button></>:null},
    ]}/>
    <AttachmentPreview blob={preview.blob} fallbackName={preview.name} onClose={()=>setPreview({blob:null,name:''})}/>
    {remove&&<Alert tone="amber" title="确认撤销这条附件关联"><p>{remove.purpose}</p><p>原文件保留，当前关联不能恢复。</p><Button disabled={busy} onClick={()=>void run(()=>client!.remove(remove,contextRevision!),'附件关联已撤销')}>确认撤销关联</Button><Button variant="secondary" disabled={busy} onClick={()=>setRemove(null)}>取消</Button></Alert>}
  </Modal>;
}
