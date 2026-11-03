import {afterEach,expect,it,vi} from 'vitest';
import {ResourceTabs} from './ResourceTabs';

const h=vi.hoisted(()=>({location:'/resources/knowledge',navigate:vi.fn()}));
vi.mock('../ui/router',()=>({useLocation:()=>h.location,navigate:h.navigate}));
afterEach(()=>vi.clearAllMocks());

it.each([
 ['/resources/knowledge/knowledge-id','/resources/knowledge'],
 ['/resources/data-sources?selected=source-id','/resources/data-sources'],
 ['/resources/data-sources?type=rest','/resources/data-sources?type=rest'],
 ['/resources/data-sources/source-id','/resources/data-sources'],
 ['/resources/events','/resources/events'],
 ['/resources/dependencies','/resources/dependencies'],
 ['/resources/assets/asset-id',''],
])('keeps the page-level selection for %s and navigates directly to API configuration', (location,active)=>{
 h.location=location;
 const node=ResourceTabs();
 expect(node.props.value).toBe(active);
 expect(node.props.tabs.map((tab:{label:string})=>tab.label)).toEqual(['知识库','知识需求','检索测试','数据源','API 接口','能力与契约','事件接入','依赖影响']);
 node.props.onChange('/resources/data-sources?type=rest');
 expect(h.navigate).toHaveBeenCalledExactlyOnceWith('/resources/data-sources?type=rest');
});
