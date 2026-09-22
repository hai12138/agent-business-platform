// Synthetic test input only. Node's independent CRC/deflater is not bundled into the app.
import { crc32,deflateRawSync } from 'node:zlib';
export function zipFixture(entries:[string,string][],options:{stored?:boolean;flags?:number;size?:number}={}){
 const locals:Uint8Array[]=[];const central:Uint8Array[]=[];let offset=0;
 for(const [name,text] of entries){const filename=new TextEncoder().encode(name);const body=new TextEncoder().encode(text);const compressed=options.stored?body:deflateRawSync(body);const crc=crc32(body);const header=new Uint8Array(30);const h=new DataView(header.buffer);h.setUint32(0,0x04034b50,true);h.setUint16(4,20,true);h.setUint16(6,options.flags??0,true);h.setUint16(8,options.stored?0:8,true);h.setUint32(14,crc,true);h.setUint32(18,compressed.length,true);h.setUint32(22,options.size??body.length,true);h.setUint16(26,filename.length,true);
  const directory=new Uint8Array(46);const d=new DataView(directory.buffer);d.setUint32(0,0x02014b50,true);d.setUint16(4,20,true);d.setUint16(6,20,true);d.setUint16(8,options.flags??0,true);d.setUint16(10,options.stored?0:8,true);d.setUint32(16,crc,true);d.setUint32(20,compressed.length,true);d.setUint32(24,options.size??body.length,true);d.setUint16(28,filename.length,true);d.setUint32(42,offset,true);locals.push(header,filename,compressed);central.push(directory,filename);offset+=header.length+filename.length+compressed.length;
 }
 const directory=concat(central);const end=new Uint8Array(22);const e=new DataView(end.buffer);e.setUint32(0,0x06054b50,true);e.setUint16(8,entries.length,true);e.setUint16(10,entries.length,true);e.setUint32(12,directory.length,true);e.setUint32(16,offset,true);return concat([...locals,directory,end]);
}
function concat(parts:Uint8Array[]){const result=new Uint8Array(parts.reduce((size,part)=>size+part.length,0));let offset=0;for(const part of parts){result.set(part,offset);offset+=part.length;}return result;}
export const sheetXml='<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>姓名</t></is></c><c r="B1" t="inlineStr"><is><t>电话</t></is></c><c r="C1" t="inlineStr"><is><t>部门</t></is></c></row><row r="2"><c r="A2" t="inlineStr"><is><t>合成用户</t></is></c><c r="B2" t="n"><v>13800000001</v></c><c r="C2" t="inlineStr"><is><t>产品部</t></is></c></row></sheetData></worksheet>';
export function workbookEntries(sheet=sheetXml):[string,string][]{return [
 ['[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>'],
 ['_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>'],
 ['xl/workbook.xml','<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="导入示例" sheetId="1" r:id="rId1"/></sheets></workbook>'],
 ['xl/_rels/workbook.xml.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/></Relationships>'],
 ['xl/worksheets/sheet1.xml',sheet],
 ];}
export function tableWorkbookEntries(rows:string[][]){
 const escape=(value:string)=>value.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
 const column=(index:number)=>index<26?String.fromCharCode(65+index):String.fromCharCode(64+Math.floor(index/26))+String.fromCharCode(65+index%26);
 return workbookEntries('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'+rows.map((row,index)=>'<row r="'+(index+1)+'">'+row.map((cell,col)=>'<c r="'+column(col)+(index+1)+'" t="inlineStr"><is><t>'+escape(cell)+'</t></is></c>').join('')+'</row>').join('')+'</sheetData></worksheet>');
}
