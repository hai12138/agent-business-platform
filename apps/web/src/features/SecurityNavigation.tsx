import { Link } from '../ui/router';
import './runtime-security.css';
const tabs=[['users','用户'],['organizations','组织架构'],['platform-roles','平台角色'],['business-roles','业务角色'],['identity-bindings','身份映射'],['audit','审计']];
export function SecurityNavigation({active}:{active:string}){return <nav className="security-module-tabs" aria-label="组织与安全">{tabs.map(([id,label])=><Link key={id} href={'/security/'+id} className={active===id?'active':''}>{label}</Link>)}</nav>;}
