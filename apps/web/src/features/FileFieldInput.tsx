import {useCallback,useEffect,useState} from 'react';
import {access,accessToken} from '../data/access';
import {AttachmentClient,type Attachment} from '../data/attachments';
import {ContentClient} from '../data/content';
import {platform} from '../data/service';
import {userError} from '../data/user-display';
import {Alert,Button,Input,Select} from '../ui/components';
import {AttachmentPreview} from './AttachmentPreview';
import {saveBlob,sizeLimitText} from './attachment-files';

export const attachmentLabel=(row:Attachment)=>row.file_name||row.purpose;

/** A file field holds the id of an attachment of the same instance (CR 5e). */
export function FileFieldInput({fieldName,instanceId,value,disabled=false,readOnly=false,onChange}:{fieldName:string;instanceId:string;value:string|null;disabled?:boolean;readOnly?:boolean;onChange?:(value:string|null)=>void}){
  const [client,setClient]=useState<AttachmentClient|null>(null),[rows,setRows]=useState<Attachment[]>([]);
  const [error,setError]=useState(''),[busy,setBusy]=useState(false),[preview,setPreview]=useState<{blob:Blob|null;name:string}>({blob:null,name:''}),[limit,setLimit]=useState<number>();
  useEffect(()=>{let live=true;new ContentClient(platform.http).capabilities().then(caps=>{if(live)setLimit(caps.file_max_bytes);}).catch(()=>undefined);return()=>{live=false;};},[]);
  const reload=useCallback(async(c:AttachmentClient)=>{setRows((await c.page()).filter(row=>row.state==='attached'));},[]);
  useEffect(()=>{let live=true;
    access.session().then(async session=>{
      if(session.subject_type!=='human')return;
      const c=new AttachmentClient(platform.http,instanceId,session.subject_id,window.sessionStorage,accessToken,'instance');
      await reload(c);if(live)setClient(c);
    }).catch(reason=>{if(live)setError(userError(reason instanceof Error?reason.message:'附件读取失败'));});
    return()=>{live=false;};
  },[instanceId,reload]);
  const selected=rows.find(row=>row.id===value);
  async function upload(file:File){
    if(!client)return;setBusy(true);setError('');
    try{
      const caps=await new ContentClient(platform.http).capabilities();
      const revision=await client.currentRevision();
      if(revision===null)throw new Error('流程状态已变化，请刷新后重试');
      await client.upload(file,caps,revision);
      await client.attach(fieldName);
      const next=(await client.page()).filter(row=>row.state==='attached');setRows(next);
      const added=next.find(row=>row.purpose===fieldName&&!rows.some(old=>old.id===row.id))??next[next.length-1];
      if(added)onChange?.(added.id);
    }catch(reason){setError(userError(reason instanceof Error?reason.message:'上传失败'));}
    finally{setBusy(false);}
  }
  async function download(row:Attachment){
    if(!client)return;
    try{saveBlob(await client.download(row),row.purpose);}
    catch(reason){setError(userError(reason instanceof Error?reason.message:'下载失败'));}
  }
  async function show(row:Attachment){
    if(!client)return;
    try{setPreview({blob:await client.download(row),name:row.purpose});}
    catch(reason){setError(userError(reason instanceof Error?reason.message:'预览失败'));}
  }
  const dialog=<AttachmentPreview blob={preview.blob} fallbackName={preview.name} onClose={()=>setPreview({blob:null,name:''})}/>;
  if(readOnly||!onChange)return <div className="stack">{error&&<Alert tone="red">{error}</Alert>}<Input readOnly value={value?selected?attachmentLabel(selected):'已附加文件':'—'}/>{selected&&<><Button variant="ghost" onClick={()=>void download(selected)}>下载</Button><Button variant="ghost" onClick={()=>void show(selected)}>预览</Button></>}{dialog}</div>;
  return <div className="stack">{error&&<Alert tone="red">{error}</Alert>}
    <Select aria-label={fieldName} disabled={disabled||busy} value={value??''} onChange={event=>onChange(event.target.value||null)}><option value="">请选择本流程已有附件</option>{rows.map(row=><option key={row.id} value={row.id}>{attachmentLabel(row)}</option>)}</Select>
    <Input aria-label={'上传文件 '+fieldName} type="file" disabled={disabled||busy||!client} onChange={event=>{const file=event.target.files?.[0];if(file)void upload(file);event.target.value='';}}/>{limit&&<p className="muted">{sizeLimitText(limit)}</p>}{selected&&<><Button variant="ghost" onClick={()=>void download(selected)}>下载</Button><Button variant="ghost" onClick={()=>void show(selected)}>预览</Button></>}{dialog}</div>;
}
