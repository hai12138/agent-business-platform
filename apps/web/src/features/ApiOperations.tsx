import { useState } from 'react';
import { adminError } from '../data/admin-display';
import { platform } from '../data/service';
import { Alert, Button, Checkbox, Field, Input, Modal, Select } from '../ui/components';
const operations=[['resolve','解析身份签发方与外部主体'],['create-user','创建平台用户'],['provider','注册身份提供方'],['bind','绑定身份'],['unbind','解绑身份'],['user-enabled','启用平台用户'],['user-disabled','停用平台用户'],['org','创建组织'],['unit','创建组织单元'],['move','移动组织单元'],['org-enabled','启用组织'],['org-disabled','停用组织'],['unit-enabled','启用组织单元'],['unit-disabled','停用组织单元'],['delete','删除无引用叶节点'],['membership','创建成员关系'],['memberships','查询用户成员关系'],['path','查询组织路径'],['ancestors','查询祖先'],['descendants','查询后代'],['external-org','绑定外部组织'],['external-unit','绑定外部组织单元']];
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
  return <><Button variant="secondary" onClick={()=>setOpen(true)}>现有 API 操作</Button><Modal open={open} onClose={()=>setOpen(false)} title="平台 API · 明确操作"><div className="stack"><Alert>直接调用现有 API。输入实际平台 ID；预览资料不会自动上传。错误不会回退为模拟成功。</Alert><form className="form-layout" onSubmit={async e=>{e.preventDefault();if(destructive&&!confirmed)return;setBusy(true);setError('');setResult('');try{setResult(JSON.stringify(await execute(),null,2));}catch(reason){setError(String(reason));}finally{setBusy(false);}}}><Field label="操作"><Select value={operation} onChange={e=>{setOperation(e.target.value);setConfirmed(false);setError('');setResult('');}}>{operations.map(([value,label])=><option key={value} value={value}>{label}</option>)}</Select></Field>{needsId&&field('id',operation==='unit'?'组织 ID':operation==='unbind'?'身份绑定 ID':operation==='membership'||operation==='memberships'||operation==='bind'||operation.startsWith('user')?'平台用户 ID':'目标平台 ID')}{['provider','org','unit'].includes(operation)&&field('name','名称')}{['org','unit'].includes(operation)&&field('code','编码')}{identity&&field('issuer','身份签发方')}{['resolve','bind'].includes(operation)&&field('subject','外部主体标识')}{['unit','move'].includes(operation)&&field('parent_id','上级组织单元 ID（根节点留空）',false)}{operation==='membership'&&<>{field('unit_id','组织单元 ID')}{field('type','成员关系类型',false)}<Checkbox label="主归属" checked={primary} onChange={e=>setPrimary(e.target.checked)}/></>}{operation.startsWith('external')&&<>{field('source','外部来源')}{field('external_id','外部标识')}</>}{destructive&&<Checkbox label="确认对上述实际平台资源执行操作" checked={confirmed} onChange={e=>setConfirmed(e.target.checked)}/>}<Button type="submit" busy={busy} disabled={destructive&&!confirmed}>执行 API 操作</Button>{error&&<Alert tone="red">{adminError(error)}</Alert>}{result&&<pre className="code-block">{result}</pre>}</form></div></Modal></>;
}
