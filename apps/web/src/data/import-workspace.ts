import { DataError } from './contracts';
import { previewUserImport } from './admin';
import { mapImportColumns,type ImportTable } from './import-table';
import { platform,type PlatformService } from './service';
/** Column selection is only a projection; source + external ID never becomes a platform key. */
export async function previewMappedUsers(table:ImportTable,mapping:Record<string,string>,source:string,service:PlatformService=platform){
 if(!source.trim())throw new DataError('validation','请指定外部来源');
 if(!mapping.external_id)throw new DataError('validation','请选择来源内唯一用户标识列');
 let sourceColumn='__import_source';while(table.headers.includes(sourceColumn))sourceColumn+='_';
 const augmented={...table,headers:[...table.headers,sourceColumn],rows:table.rows.map(row=>[...table.headers.map((_,index)=>row[index]??''),source.trim()])};
 const rows=await previewUserImport(mapImportColumns(augmented,{...mapping,source_system:sourceColumn}),service);
 return rows.map((row,index)=>({...row,line:table.lineNumbers[index],error:table.rowErrors[index]||row.error}));
}
