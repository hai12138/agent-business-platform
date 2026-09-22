import { expect,it } from 'vitest';
import { readImportTable,mapImportColumns } from './import-table';
import { zipFixture,workbookEntries } from './xlsx-fixture';
it('refuses encrypted Excel packages at the public file import boundary',async()=>{
 await expect(readImportTable(new File([zipFixture(workbookEntries(),{flags:1})],'encrypted.xlsx'))).rejects.toThrow('加密');
});
it.each([
 ['oversized archive',()=>new Uint8Array(1_048_577),'1 MB'],
 ['ZIP64 declared size',()=>zipFixture(workbookEntries(),{size:0xffffffff}),'ZIP64'],
 ['per-part decompression budget',()=>zipFixture(workbookEntries(),{size:2_097_153}),'解压上限'],
 ['total decompression budget',()=>zipFixture(workbookEntries(),{size:1_800_000}),'解压上限'],
 ['lying compressed length',()=>zipFixture([['part.xml','<x>'+('x'.repeat(500_000))+'</x>']],{size:10}),'实际解压'],
 ['duplicate names',()=>zipFixture([['a.xml','<x/>'],['A.xml','<x/>']]),'重复部件'],
 ['path traversal',()=>zipFixture([['../escape.xml','<x/>']]),'不安全'],
 ['macro payload',()=>zipFixture([['xl/vbaProject.bin','synthetic']]),'宏'],
 ['entry budget',()=>zipFixture(Array.from({length:129},(_,index)=>['p'+index+'.xml','<x/>'])),'条目数'],
 ['truncated archive',()=>zipFixture(workbookEntries()).slice(0,-1),'完整 ZIP'],
 ['CRC mismatch',()=>{const bytes=zipFixture([['a.xml','<x/>']],{stored:true});bytes[35]^=1;return bytes;},'CRC'],
])('fails closed for %s before exposing an import table',async(_name,build,message)=>{
 await expect(readImportTable(new File([build()],'unsafe.xlsx'))).rejects.toThrow(message);
});
it('maps explicit column choices, preserves quoted values and rejects ambiguous or missing columns before preview',async()=>{
 const file=new File(['姓名,电话,部门\n"测试,用户",13812345678,产品部'],'demo.csv',{type:'text/csv'});
 const table=await readImportTable(file);expect(table.rows).toEqual([['测试,用户','13812345678','产品部']]);
 const csv=mapImportColumns(table,{name:'姓名',phone:'电话',department:'部门'});expect(csv).toBe('"name","phone","department"\n"测试,用户","13812345678","产品部"');
 expect(()=>mapImportColumns(table,{name:'不存在'})).toThrow('映射');
 await expect(readImportTable(new File(['姓名,姓名\n甲,乙'],'duplicate.csv'))).rejects.toThrow('重复');
});
