import { DataError } from './contracts';

const MAX_FILE=1_048_576,MAX_ENTRY=2_097_152,MAX_TOTAL=8_388_608,MAX_ENTRIES=128;
const invalid=(message:string):never=>{throw new DataError('validation','Excel：'+message);};
const decode=(bytes:Uint8Array)=>{try{return new TextDecoder('utf-8',{fatal:true}).decode(bytes);}catch{return invalid('仅支持有效 UTF-8 XML');}};
function crc32(bytes:Uint8Array){let crc=0xffffffff;for(const byte of bytes){crc^=byte;for(let bit=0;bit<8;bit++)crc=(crc>>>1)^((crc&1)?0xedb88320:0);}return (crc^0xffffffff)>>>0;}
interface Entry{name:string;flags:number;method:number;crc:number;size:number;compressed:number;start:number;data:number;end:number}

/** Narrow ZIP reader: no extraction, paths on disk, passwords, or executable parts. */
async function packageParts(file:File){
 if(file.size>MAX_FILE)invalid('文件最多 1 MB');
 const bytes=new Uint8Array(await file.arrayBuffer());const view=new DataView(bytes.buffer);
 const range=(offset:number,length:number)=>{if(offset<0||length<0||offset+length>bytes.length)invalid('ZIP 结构已截断');};
 const u16=(offset:number)=>{range(offset,2);return view.getUint16(offset,true);};
 const u32=(offset:number)=>{range(offset,4);return view.getUint32(offset,true);};
 if(bytes.length<22||u32(0)!==0x04034b50)invalid('不是普通 XLSX ZIP，或文件已加密');
 let eocd=-1;for(let position=bytes.length-22;position>=Math.max(0,bytes.length-65557);position--){if(u32(position)===0x06054b50&&position+22+u16(position+20)===bytes.length){eocd=position;break;}}
 if(eocd<0)invalid('缺少完整 ZIP 目录');
 const count=u16(eocd+10),directorySize=u32(eocd+12),directoryOffset=u32(eocd+16);
 if(count===65535||directorySize===0xffffffff||directoryOffset===0xffffffff)invalid('不支持 ZIP64');
 if(u16(eocd+4)||u16(eocd+6)||u16(eocd+8)!==count)invalid('不支持分卷 ZIP');
 if(!count||count>MAX_ENTRIES||directoryOffset+directorySize!==eocd)invalid('ZIP 条目数或目录范围无效');
 const entries:Entry[]=[];const names=new Set<string>();let position=directoryOffset,total=0;
 const extra=(offset:number,length:number)=>{range(offset,length);for(let cursor=offset;cursor<offset+length;){if(cursor+4>offset+length)invalid('附加字段无效');const id=u16(cursor),size=u16(cursor+2);if(cursor+4+size>offset+length)invalid('附加字段已截断');if(id===1)invalid('不支持 ZIP64');if([0x0017,0x0019,0x9901].includes(id))invalid('不支持加密 ZIP');cursor+=4+size;}};
 for(let index=0;index<count;index++){
  range(position,46);if(u32(position)!==0x02014b50)invalid('ZIP 目录签名无效');
  const flags=u16(position+8),method=u16(position+10),crc=u32(position+16),compressed=u32(position+20),size=u32(position+24),nameLength=u16(position+28),extraLength=u16(position+30),commentLength=u16(position+32),start=u32(position+42);
  if(flags&(1|64|8192))invalid('不支持加密 ZIP');
  if(u16(position+6)>=45||[compressed,size,start].includes(0xffffffff))invalid('不支持 ZIP64 或高级 ZIP 功能');
  if((flags&~0x080e)||![0,8].includes(method)||u16(position+34))invalid('不支持该 ZIP 编码或压缩方式');
  if(((u32(position+38)>>>16)&0xf000)===0xa000)invalid('不接受符号链接');
  range(position+46,nameLength+extraLength+commentLength);const name=decode(bytes.subarray(position+46,position+46+nameLength));
  if(!name||name.length>200||!/^[A-Za-z0-9_[\]./-]+$/.test(name)||name.startsWith('/')||name.split('/').some(part=>part==='..'||part==='.')||name.includes('//'))invalid('不安全的部件路径');
  const key=name.toLowerCase();if(names.has(key))invalid('重复部件路径');names.add(key);
  if(/(?:vba|macro|externallinks|activex|embeddings|connections|querytables)/i.test(name)||(!name.endsWith('/')&&!/\.(?:xml|rels)$/i.test(name)))invalid('不支持宏、外链或非 XML 部件');
  if(size>MAX_ENTRY||(total+=size)>MAX_TOTAL)invalid('解压上限：单部件 2 MB、总量 8 MB');
  extra(position+46+nameLength,extraLength);range(start,30);
  if(u32(start)!==0x04034b50||u16(start+6)!==flags||u16(start+8)!==method||u16(start+4)>=45)invalid('本地 ZIP 头与目录不一致');
  const localNameLength=u16(start+26),localExtraLength=u16(start+28);range(start+30,localNameLength+localExtraLength);
  if(decode(bytes.subarray(start+30,start+30+localNameLength))!==name)invalid('部件路径不一致');extra(start+30+localNameLength,localExtraLength);
  const data=start+30+localNameLength+localExtraLength;let end=data+compressed;range(data,compressed);
  if(flags&8){for(const [offset,expected] of [[14,crc],[18,compressed],[22,size]])if(u32(start+offset)!==0&&u32(start+offset)!==expected)invalid('流式 ZIP 头不一致');const descriptor=u32(end)===0x08074b50?end+4:end;if(u32(descriptor)!==crc||u32(descriptor+4)!==compressed||u32(descriptor+8)!==size)invalid('流式 ZIP 数据描述无效');end=descriptor+12;}
  else if(u32(start+14)!==crc||u32(start+18)!==compressed||u32(start+22)!==size)invalid('ZIP 长度或校验元数据不一致');
  if(end>directoryOffset||position+46+nameLength+extraLength+commentLength>eocd)invalid('ZIP 部件覆盖目录');
  entries.push({name,flags,method,crc,size,compressed,start,data,end});position+=46+nameLength+extraLength+commentLength;
 }
 if(position!==eocd)invalid('ZIP 目录长度不一致');
 let previous=0;for(const entry of [...entries].sort((a,b)=>a.start-b.start)){if(entry.start!==previous)invalid('ZIP 重叠、未登记或额外数据');previous=entry.end;}if(previous!==directoryOffset)invalid('ZIP 存在未登记数据');
 const parts=new Map<string,string>();
 for(const entry of entries){
  let output:Uint8Array;
  if(entry.method===0){if(entry.size!==entry.compressed)invalid('存储部件长度不一致');output=bytes.slice(entry.data,entry.data+entry.compressed);}
  else{
   let decompressor:DecompressionStream;try{decompressor=new DecompressionStream('deflate-raw');}catch{throw new DataError('unsupported','当前浏览器不支持安全 Excel 解压，请使用 CSV');}
   let offset=entry.data;const source=new ReadableStream<BufferSource>({pull(controller){if(offset>=entry.data+entry.compressed){controller.close();return;}const next=Math.min(offset+512,entry.data+entry.compressed);controller.enqueue(bytes.slice(offset,next));offset=next;}});
   const reader=source.pipeThrough(decompressor).getReader();const chunks:Uint8Array[]=[];let length=0;
   try{while(true){const result=await reader.read();if(result.done)break;length+=result.value.length;if(length>entry.size||length>MAX_ENTRY){await reader.cancel();invalid('实际解压内容超过上限或声明长度');}chunks.push(result.value);}}catch(reason){await reader.cancel().catch(()=>{});if(reason instanceof DataError)throw reason;invalid('压缩数据损坏');}finally{reader.releaseLock();}
   output=new Uint8Array(length);let cursor=0;for(const chunk of chunks){output.set(chunk,cursor);cursor+=chunk.length;}
  }
  if(output.length!==entry.size||crc32(output)!==entry.crc)invalid('部件长度或 CRC 校验失败');
  if(entry.name.endsWith('/')){if(output.length)invalid('目录部件非空');continue;}parts.set(entry.name,decode(output));
 }
 return parts;
}

const MAIN='http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const DOC_REL='http://schemas.openxmlformats.org/officeDocument/2006/relationships';
const PACKAGE_REL='http://schemas.openxmlformats.org/package/2006/relationships';
const TYPES='http://schemas.openxmlformats.org/package/2006/content-types';
const children=(element:Element,name:string)=>Array.from(element.children).filter(child=>child.localName===name&&child.namespaceURI===element.namespaceURI);
function one(element:Element,name:string){const found=children(element,name);if(found.length!==1)invalid('需要唯一 '+name+' 部件');return found[0];}
function xmlParts(parts:Map<string,string>){
 if(typeof DOMParser==='undefined')throw new DataError('unsupported','需要支持安全 XML 解析的浏览器，请使用 CSV');
 const documents=new Map<string,Document>();let nodes=0;
 for(const [name,text] of parts){
  if(/<!DOCTYPE|<!ENTITY/i.test(text)||/<\?(?!xml(?:\s|\?>))/i.test(text))invalid('不接受 DTD、实体或处理指令');
  if((text.match(/</g)?.length??0)>200_000)invalid('XML 标签超过上限');
  const doc=new DOMParser().parseFromString(text,'application/xml');
  if(doc.doctype||doc.getElementsByTagNameNS('*','parsererror').length)invalid('XML 格式错误');
  const elements=Array.from(doc.getElementsByTagName('*'));nodes+=elements.length;if(nodes>150_000)invalid('XML 总节点超过上限');
  for(const element of elements){
   if(/^(?:f|formula|formula1|formula2|calculatedcolumnformula|totalsrowformula|definedname|externalreference|externallink|ddelink|olelink|oleobject|connection|webpublishitem)$/i.test(element.localName))invalid('不接受公式、外链或嵌入对象');
   for(const attribute of Array.from(element.attributes))if(/(?:macroenabled|vbaProject)/i.test(attribute.value))invalid('不接受宏工作簿');
  }
  documents.set(name,doc);
 }
 return documents;
}
function root(documents:Map<string,Document>,path:string,name:string,namespace:string){const element=documents.get(path)?.documentElement;if(!element||element.localName!==name||element.namespaceURI!==namespace)invalid('缺少有效 '+path);return element!;}
function resolveTarget(relsPath:string,target:string){
 if(!target||/[\\:%?#]/.test(target)||!/^\/?[A-Za-z0-9_[\]./-]+$/.test(target))invalid('不接受外链或无效关系目标');
 const base=relsPath==='_rels/.rels'?[]:relsPath.substring(0,relsPath.lastIndexOf('/_rels/')).split('/');
 const result=target.startsWith('/')?[]:base;
 for(const segment of target.split('/')){if(!segment||segment==='.')continue;if(segment==='..'){if(!result.length)invalid('关系目标越界');result.pop();}else result.push(segment);}
 return result.join('/');
}
function relationships(documents:Map<string,Document>){
 const maps=new Map<string,Map<string,{type:string;target:string}>>();
 for(const [name] of documents){if(!name.endsWith('.rels'))continue;
  const element=root(documents,name,'Relationships',PACKAGE_REL);const map=new Map<string,{type:string;target:string}>();
  for(const relation of Array.from(element.children)){
   if(relation.namespaceURI!==PACKAGE_REL||relation.localName!=='Relationship')invalid('关系部件内容无效');
   const id=relation.getAttribute('Id')??'',type=relation.getAttribute('Type')??'',target=relation.getAttribute('Target')??'';
   if(!id||map.has(id))invalid('关系 ID 为空或重复');
   if(!['','Internal'].includes(relation.getAttribute('TargetMode')??'')||/external|hyperlink|vba|oleObject|attachedTemplate/i.test(type))invalid('不接受外链关系');
   const path=resolveTarget(name,target);if(!documents.has(path))invalid('关系目标缺失');map.set(id,{type,target:path});
  }
  maps.set(name,map);
 }
 return maps;
}
function textValue(element:Element){
 let result='';for(const child of Array.from(element.children)){if(child.namespaceURI!==MAIN)invalid('字符串命名空间不受支持');if(child.localName==='t')result+=child.textContent??'';else if(child.localName==='r')result+=children(child,'t').map(text=>text.textContent??'').join('');else if(!['rPh','phoneticPr'].includes(child.localName))invalid('字符串结构不受支持');}
 if(result.length>32767)invalid('单元格文本过长');return result;
}
export async function readXlsxRows(file:File):Promise<string[][]>{
 const documents=xmlParts(await packageParts(file));const rels=relationships(documents);
 const types=root(documents,'[Content_Types].xml','Types',TYPES);
 const workbookType=children(types,'Override').filter(type=>type.getAttribute('PartName')==='/xl/workbook.xml');
 if(workbookType.length!==1||workbookType[0].getAttribute('ContentType')!=='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml')invalid('仅支持普通 XLSX 工作簿');
 const office=Array.from(rels.get('_rels/.rels')?.values()??[]).filter(relation=>relation.type===DOC_REL+'/officeDocument');
 if(office.length!==1||office[0].target!=='xl/workbook.xml')invalid('工作簿关系无效');
 const workbook=root(documents,'xl/workbook.xml','workbook',MAIN);const sheets=children(one(workbook,'sheets'),'sheet');
 if(sheets.length!==1||!['','visible'].includes(sheets[0].getAttribute('state')??''))invalid('导入需要且只允许一个可见工作表');
 const sheetRelation=rels.get('xl/_rels/workbook.xml.rels')?.get(sheets[0].getAttributeNS(DOC_REL,'id')??'');
 if(sheetRelation?.type!==DOC_REL+'/worksheet')invalid('工作表关系无效');
 const sheet=root(documents,sheetRelation!.target,'worksheet',MAIN);
 if(children(sheet,'mergeCells').length)invalid('导入不支持合并单元格');
 for(const column of children(sheet,'cols').flatMap(cols=>children(cols,'col')))if(['true','1'].includes(column.getAttribute('hidden')??''))invalid('导入不支持隐藏列');
 const related=(type:string,name:string)=>{const found=Array.from(rels.get('xl/_rels/workbook.xml.rels')?.values()??[]).filter(relation=>relation.type===DOC_REL+'/'+type);if(found.length>1)invalid('重复的 '+type+' 关系');return found.length?root(documents,found[0].target,name,MAIN):undefined;};
 const stringTable=related('sharedStrings','sst');const strings=stringTable?children(stringTable,'si').map(textValue):[];
 const styles=related('styles','styleSheet');
 const formats=styles?children(one(styles,'cellXfs'),'xf'):[];const bases=styles?children(styles,'cellStyleXfs').flatMap(list=>children(list,'xf')):[];
 const plainFormat=(index:string)=>{
  if(!/^\d+$/.test(index)||(!formats.length&&index!=='0')||(formats.length&&Number(index)>=formats.length))invalid('单元格格式索引无效');
  const format=formats[Number(index)];if(!format)return;
  const formatId=format.getAttribute('numFmtId')??'0',baseId=format.getAttribute('xfId')??'0';
  if(!/^\d+$/.test(baseId)||(bases.length&&Number(baseId)>=bases.length))invalid('基础格式索引无效');
  const baseFormat=bases[Number(baseId)]?.getAttribute('numFmtId')??'0';
  if(!['0','49'].includes(formatId)||!['0','49'].includes(baseFormat))invalid('数字格式可能改变显示值，请先转为文本');
 };
 const columnFormats=children(sheet,'cols').flatMap(cols=>children(cols,'col'));
 const rows:string[][]=[];let previousRow=0;
 for(const row of children(one(sheet,'sheetData'),'row')){
  const index=Number(row.getAttribute('r'));if(!Number.isInteger(index)||index<1||index>501||index<=previousRow)invalid('导入最多 500 数据行且行索引须唯一递增');
  if(['true','1'].includes(row.getAttribute('hidden')??''))invalid('导入不支持隐藏行');
  while(rows.length<index)rows.push([]);previousRow=index;let previousColumn=0;
  for(const cell of children(row,'c')){
   const reference=/^([A-Z]{1,2})([1-9][0-9]*)$/.exec(cell.getAttribute('r')??'');if(!reference||Number(reference[2])!==index)invalid('单元格坐标无效');
   const column=Array.from(reference![1]).reduce((value,char)=>value*26+char.charCodeAt(0)-64,0);if(column>50||column<=previousColumn)invalid('导入最多 50 列且列坐标须唯一递增');previousColumn=column;
   const values=children(cell,'v');if(values.length>1)invalid('单元格值重复');const value=values[0]?.textContent??'',type=cell.getAttribute('t')??'n';let output='';
   if(type==='inlineStr'){if(values.length)invalid('文本单元格结构冲突');output=textValue(one(cell,'is'));}
   else if(type==='s'){if(!/^\d+$/.test(value)||Number(value)>=strings.length)invalid('共享字符串索引无效');output=strings[Number(value)];}
   else if(type==='b'){if(!/^[01]$/.test(value))invalid('布尔单元格值无效');output=value==='1'?'true':'false';}
   else if(type==='n'){if(value&&!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?$/.test(value))invalid('数值单元格值无效');if(value&&!Number.isFinite(Number(value)))invalid('数值超出范围');if(value){const columnFormat=columnFormats.find(item=>column>=Number(item.getAttribute('min'))&&column<=Number(item.getAttribute('max')));plainFormat(cell.getAttribute('s')??row.getAttribute('s')??columnFormat?.getAttribute('style')??'0');}output=value;}
   else if(type==='str')output=value;
   else invalid('不支持错误或日期单元格，请改为文本');
   while(rows[index-1].length<column)rows[index-1].push('');rows[index-1][column-1]=output;
  }
 }
 if(!rows.length||!rows[0].length)invalid('首行需要列标题');
 if(rows.some(row=>row.slice(rows[0].length).some(value=>value.trim())))invalid('每个数据列都需要首行列标题');
 return rows;
}
