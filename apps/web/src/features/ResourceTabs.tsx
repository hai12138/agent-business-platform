import {Tabs} from '../ui/components';
import {navigation,resourceNavigationActive} from '../ui/navigation';
import {navigate,useLocation} from '../ui/router';

const tabs=navigation.find(item=>item.label==='资源中心')!.children.map(([label,id])=>({id,label}));

/** Shared page-level destinations; resource detail tabs remain inside their own cards. */
export function ResourceTabs({value='knowledge'}:{value?:string;detail?:boolean}={}){
 const location=useLocation();
 const active=tabs.find(tab=>resourceNavigationActive(tab.id,location))?.id??(location.startsWith('/resources/')?'':'/resources/'+value);
 return <Tabs tabs={tabs} value={active} onChange={navigate} revealSelection/>;
}
