import type { AnalystQuestionItem,AnalystQuestionOption,AnalystQuestionSet } from './analyst-contract';
import { DataError } from './contracts';

function invalid():never{throw new DataError('validation','业务分析响应或请求无效，请保留输入并重新读取');}
function fields(value:unknown,required:string[],optional:string[]=[]):Record<string,unknown>{
 if(value===null||typeof value!=='object'||Array.isArray(value))return invalid();
 const row=value as Record<string,unknown>;
 if(required.some(key=>!Object.hasOwn(row,key))||Object.keys(row).some(key=>!required.includes(key)&&!optional.includes(key)))return invalid();
 return row;
}
function text(value:unknown,max:number,blank=false):string{
 // Match the metadata schema's Unicode White_Space; never trim retained evidence.
 if(typeof value!=='string'||[...value].length>max||(!blank&&!/[^\p{White_Space}]/u.test(value)))return invalid();
 return value;
}
function unique(values:string[]):void{if(new Set(values).size!==values.length)invalid();}
function option(value:unknown):AnalystQuestionOption{
 const row=fields(value,['id','label'],['description']);
 return {id:text(row.id,64),label:text(row.label,160),...(Object.hasOwn(row,'description')?{description:text(row.description,500,true)}:{})};
}
function item(value:unknown):AnalystQuestionItem{
 const row=fields(value,['id','question','options']);
 if(!Array.isArray(row.options)||row.options.length===1||row.options.length>5)return invalid();
 const options=row.options.map(option);unique(options.map(value=>value.id));unique(options.map(value=>value.label));
 return {id:text(row.id,64),question:text(row.question,1000),options};
}
export function decodeAnalystQuestionSet(value:unknown,questions:readonly string[]):AnalystQuestionSet{
 const row=fields(value,['schema_version','items']);
 if(row.schema_version!=='analyst-question-set/1'||!Array.isArray(row.items)||!row.items.length||row.items.length>12)return invalid();
 const items=row.items.map(item);unique(items.map(value=>value.id));
 if(items.length!==questions.length||items.some((value,index)=>value.question!==questions[index]))return invalid();
 return {schema_version:'analyst-question-set/1',items};
}
