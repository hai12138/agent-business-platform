import { DataError } from './contracts';
import { csvRows } from './admin';
import { readXlsxRows } from './xlsx-reader';
export interface ImportTable {name:string;headers:string[];rows:string[][];format:'csv'|'xlsx'}
export async function readImportTable(file:File):Promise<ImportTable>{
 if(file.size>1048576)throw new DataError('validation','导入文件最多 1 MB');
 if(!/\.(csv|xlsx)$/i.test(file.name))throw new DataError('validation','请选择 CSV 或普通 XLSX 文件');
 const xlsx=/\.xlsx$/i.test(file.name);const rows=xlsx?await readXlsxRows(file):csvRows((await file.text()).replace(/^\uFEFF/,''));const headers=rows.shift()?.map(value=>value.trim())??[];
 if(!headers.length||headers.some(value=>!value)||new Set(headers).size!==headers.length)throw new DataError('validation','列名不能为空或重复');
 if(headers.length>50||rows.length>500)throw new DataError('validation','导入最多 50 列、500 行');
 return {name:file.name,headers,rows:rows.filter(row=>row.some(value=>value.trim())),format:xlsx?'xlsx':'csv'};
}
export function mapImportColumns(table:ImportTable,mapping:Record<string,string>){
 const entries=Object.entries(mapping).filter(([,column])=>column);
 if(!entries.length||entries.some(([,column])=>!table.headers.includes(column)))throw new DataError('validation','字段映射必须选择文件内的明确列');
 const quote=(value:string)=>'"'+value.replaceAll('"','""')+'"';
 return [entries.map(([key])=>quote(key)).join(','),...table.rows.map(row=>entries.map(([,column])=>quote(row[table.headers.indexOf(column)]??'')).join(','))].join('\n');
}
