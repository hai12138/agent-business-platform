import {expect,it,vi} from 'vitest';
import {assetLocation,parseAsset,parseAssetGraph,parseAssetPage,ResourceGovernanceClient} from './resource-governance';
const id='00000000-0000-4000-8000-000000000001';
const asset={key:'knowledge/'+id+'/2',kind:'knowledge',id,version:'2',name:'<script>知识',state:'Published',current:true,owner_id:null,href:'/resources/knowledge/'+id};
const page={items:[asset],total:1,next_offset:null,observed_at:'2026-11-06T00:00:00Z',scope:'authorized_resources'};
it('preserves exact identity/version and refuses remote owner links or fabricated counts',()=>{
 expect(parseAssetPage(page).items[0]).toEqual(asset);
 expect(assetLocation(parseAsset(asset))).toContain('kind=knowledge&version=2');
 for(const href of ['https://evil.test','//evil.test','javascript:alert(1)','/resources\\evil'])expect(()=>parseAsset({...asset,href})).toThrow();
 expect(()=>parseAssetPage({...page,total:-1})).toThrow();
 expect(()=>parseAsset({...asset,key:'knowledge/'+id+'/3'})).toThrow();
});
it('validates all graph edge endpoints and never accepts a mutation grant',()=>{
 const g={asset,versions:[asset],dependencies:[],dependents:[],impacted:[],edges:[],scope:'authorized_resources',observed_at:page.observed_at,mutation_authorized:false};
 expect(parseAssetGraph(g).asset.version).toBe('2');
 expect(()=>parseAssetGraph({...g,mutation_authorized:true})).toThrow();
 expect(()=>parseAssetGraph({...g,edges:[{source:asset.key,target:'hidden',relation:'binding',path:''}]})).toThrow();
});
it('uses bounded GET projection and forwards cancellation without any write',async()=>{
 const request=vi.fn().mockResolvedValue(page),client=new ResourceGovernanceClient({request}),abort=new AbortController();
 await client.list({query:'设备 & ?',offset:25,limit:25,history:true},abort.signal);
 expect(request).toHaveBeenCalledWith('/resources/catalog?query=%E8%AE%BE%E5%A4%87+%26+%3F&offset=25&limit=25&history=true','GET',undefined,'json',abort.signal);
});
