import { DataError } from './contracts';
import { csvRowsWithLines } from './admin';
import { readXlsxRows } from './xlsx-reader';
export interface ImportTable {name:string;headers:string[];rows:string[][];lineNumbers:number[];rowErrors:string[];format:'csv'|'xlsx'}
export async function readImportTable(file:File):Promise<ImportTable>{
 if(file.size>1048576)throw new DataError('validation','导入文件最多 1 MB');
 if(!/\.(csv|xlsx)$/i.test(file.name))throw new DataError('validation','请选择 CSV 或普通 XLSX 文件');
 const xlsx=/\.xlsx$/i.test(file.name);const parsed=xlsx?(await readXlsxRows(file)).map((cells,index)=>({cells,line:index+1})):csvRowsWithLines((await file.text()).replace(/^\uFEFF/,''));const headers=parsed.shift()?.cells.map(value=>value.trim())??[];
 if(!headers.length||headers.some(value=>!value)||new Set(headers).size!==headers.length)throw new DataError('validation','列名不能为空或重复');
 if(headers.length>50||parsed.length>500)throw new DataError('validation','导入最多 50 列、500 行');
 const data=parsed.filter(row=>row.cells.some(value=>value.trim()));
 return {name:file.name,headers,rows:data.map(row=>row.cells),lineNumbers:data.map(row=>row.line),rowErrors:data.map(row=>row.cells.length>headers.length?'数据列超过表头':!xlsx&&row.cells.length<headers.length?'数据列少于表头':''),format:xlsx?'xlsx':'csv'};
}
export function mapImportColumns(table:ImportTable,mapping:Record<string,string>){
 const entries=Object.entries(mapping).filter(([,column])=>column);
 if(!entries.length||entries.some(([,column])=>!table.headers.includes(column)))throw new DataError('validation','字段映射必须选择文件内的明确列');
 const quote=(value:string)=>'"'+value.replaceAll('"','""')+'"';
 return [entries.map(([key])=>quote(key)).join(','),...table.rows.map(row=>entries.map(([,column])=>quote(row[table.headers.indexOf(column)]??'')).join(','))].join('\n');
}
