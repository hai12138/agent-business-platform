import { useState } from 'react';
import { platform } from '../data/service';
import { Alert, Button, Checkbox, Field, Input, Modal, Select } from '../ui/components';
const operations=[['resolve','解析 issuer + subject'],['create-user','创建 Platform User'],['provider','注册 Identity Provider'],['bind','绑定 Identity'],['unbind','解绑 Identity'],['user-enabled','启用 Platform User'],['user-disabled','停用 Platform User'],['org','创建 Organization'],['unit','创建 Organization Unit'],['move','移动 Organization Unit'],['org-enabled','启用 Organization'],['org-disabled','停用 Organization'],['unit-enabled','启用 Organization Unit'],['unit-disabled','停用 Organization Unit'],['delete','删除无引用叶节点'],['membership','创建 Membership'],['memberships','查询用户 Membership'],['path','查询组织路径'],['ancestors','查询祖先'],['descendants','查询后代'],['external-org','绑定外部 Organization'],['external-unit','绑定外部 Organization Unit']];
export function ApiOperations(){
  const [open,setOpen]=useState(false);const [operation,setOperation]=useState('resolve');const [values,setValues]=useState<Record<string,string>>({});const [primary,setPrimary]=useState(false);const [confirmed,setConfirmed]=useState(false);const [result,setResult]=useState('');const [error,setError]=useState('');const [busy,setBusy]=useState(false);
  const identity=['resolve','provider','bind'].includes(operation);
  const needsId=!['resolve','create-user','provider','org'].includes(operation);
  const destructive=['unbind','delete','user-disabled','org-disabled','unit-disabled'].includes(operation);
  const field=(key:string,label:string,required=true)=><Field label={label} required={required} key={key}><Input value={values[key]??''} required={required} onChange={e=>setValues({...values,[key]:e.target.value})}/></Field>;
  async function execute(){
    const v=values;switch(operation){
      case 'resolve':return platform.apiResolve(v.issuer,v.subject);
      case 'create-user':return platform.apiCreate('users',{name:'',description:'',fields:{}});
      case 'provider':return platform.apiCreate('providers',{name:v.name,description:'',fields:{issuer:v.issuer}});
      case 'bind':return platform.apiCreate('bindings',{name:'',description:'',fields:{platform_user_id:v.id,issuer:v.issuer,subject:v.subject}});
      case 'unbind':await platform.apiRemove('bindings',v.id);return {unbound:true};
      case 'org':return platform.apiCreate('organizations',{name:v.name,description:'',fields:{code:v.code}});
      case 'unit':return platform.apiCreate('units',{name:v.name,description:'',fields:{organization_id:v.id,code:v.code,parent_id:v.parent_id??'',sort_order:Number(v.order??0)}});
      case 'move':return platform.apiMoveUnit(v.id,v.parent_id||null);
      case 'membership':return platform.apiCreate('memberships',{name:'',description:'',fields:{platform_user_id:v.id,organization_unit_id:v.unit_id,membership_type:v.type||'employee',is_primary:primary}});
      case 'memberships':return platform.apiMemberships(v.id);
      case 'path':case 'ancestors':case 'descendants':return platform.apiHierarchy(v.id,operation);
      case 'delete':await platform.apiRemove('units',v.id);return {deleted:true};
      case 'external-org':case 'external-unit':return platform.apiExternalBinding(v.source,v.external_id,v.id,operation==='external-unit');
      default:return platform.apiLifecycle(operation.startsWith('user')?'users':operation.startsWith('org')?'organizations':'units',v.id,operation.endsWith('-enabled')?'enabled':'disabled');
    }
  }
  return <><Button variant="secondary" onClick={()=>setOpen(true)}>现有 API 操作</Button><Modal open={open} onClose={()=>setOpen(false)} title="Platform API · 明确操作"><div className="stack"><Alert>直接调用现有 S1 API。输入实际平台 UUID；预览资料不会自动上传。错误不会回退为 Mock 成功。</Alert><form className="form-layout" onSubmit={async e=>{e.preventDefault();if(destructive&&!confirmed)return;setBusy(true);setError('');setResult('');try{setResult(JSON.stringify(await execute(),null,2));}catch(reason){setError(String(reason));}finally{setBusy(false);}}}><Field label="操作"><Select value={operation} onChange={e=>{setOperation(e.target.value);setConfirmed(false);setError('');setResult('');}}>{operations.map(([value,label])=><option key={value} value={value}>{label}</option>)}</Select></Field>{needsId&&field('id',operation==='unit'?'Organization UUID':operation==='unbind'?'Identity Binding UUID':operation==='membership'||operation==='memberships'||operation==='bind'||operation.startsWith('user')?'Platform User UUID':'目标平台 UUID')}{['provider','org','unit'].includes(operation)&&field('name','名称')}{['org','unit'].includes(operation)&&field('code','编码')}{identity&&field('issuer','Issuer')}{['resolve','bind'].includes(operation)&&field('subject','Subject')}{['unit','move'].includes(operation)&&field('parent_id','Parent UUID（根节点留空）',false)}{operation==='membership'&&<>{field('unit_id','Organization Unit UUID')}{field('type','Membership type',false)}<Checkbox label="主归属" checked={primary} onChange={e=>setPrimary(e.target.checked)}/></>}{operation.startsWith('external')&&<>{field('source','外部 Source')}{field('external_id','External ID')}</>}{destructive&&<Checkbox label="确认对上述实际平台资源执行操作" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>}<Button type="submit" busy={busy} disabled={destructive&&!confirmed}>执行 API 操作</Button>{error&&<Alert tone="red">{error}</Alert>}{result&&<pre className="code-block">{result}</pre>}</form></div></Modal></>;
}
