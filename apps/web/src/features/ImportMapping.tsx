import type { ImportTable } from '../data/import-table';
import { Field,Select } from '../ui/components';
export interface ImportField {key:string;label:string;required?:boolean}
export function initialMapping(table:ImportTable,fields:ImportField[]){return Object.fromEntries(fields.map(field=>[field.key,table.headers.includes(field.key)?field.key:'']));}
export function ImportMapping({table,fields,value,onChange,disabled=false}:{table:ImportTable;fields:ImportField[];value:Record<string,string>;onChange:(value:Record<string,string>)=>void;disabled?:boolean}){
 return <div className="import-mapping">{fields.map(field=><Field key={field.key} label={field.label} required={field.required}><Select disabled={disabled} value={value[field.key]??''} onChange={event=>onChange({...value,[field.key]:event.target.value})}><option value="">{field.required?'选择文件列':'不导入此字段'}</option>{table.headers.map(header=><option key={header} value={header}>{header}</option>)}</Select></Field>)}</div>;
}
