// Public contract browser test: native DOMParser/DecompressionStream, synthetic files only.
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const {zipFixture,workbookEntries,sheetXml,tableWorkbookEntries}=require('../apps/web/src/data/xlsx-fixture.ts');
const assert=require('node:assert/strict');
const fs=require('node:fs');const path=require('node:path');
async function main(){
 const browser=await chromium.launch({channel:'msedge',headless:true});const page=await browser.newPage();
 try{
  await page.goto('http://127.0.0.1:5173');
  const bytes=Array.from(zipFixture(workbookEntries()));
  const table=await page.evaluate(async bytes=>{const {readImportTable}=await import('/src/data/import-table.ts');return readImportTable(new File([new Uint8Array(bytes)],'synthetic.xlsx'));},bytes);
  assert.deepEqual(table,{name:'synthetic.xlsx',format:'xlsx',headers:['姓名','电话','部门'],rows:[['合成用户','13800000001','产品部']]});
  console.log('PASS native XLSX public reader: compressed ordinary table');
  const styled=workbookEntries(sheetXml.replace('r="B2" t="n"','r="B2" t="n" s="1"'));
  styled[3][1]=styled[3][1].replace('</Relationships>','<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>');
  styled.push(['xl/styles.xml','<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" formatCode="000000000000"/></numFmts><cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="164"/></cellXfs></styleSheet>']);
  const formatError=await page.evaluate(async bytes=>{const {readImportTable}=await import('/src/data/import-table.ts');try{await readImportTable(new File([new Uint8Array(bytes)],'formatted.xlsx'));return '';}catch(error){return error.message;}},Array.from(zipFixture(styled)));
  assert.match(formatError,/格式.*文本/);console.log('PASS formatted numeric identifiers are rejected without silent normalization');
  const relocated=styled.map(([name,text])=>[name==='xl/styles.xml'?'xl/formatting.xml':name,text.replace('Target="styles.xml"','Target="formatting.xml"').replace('s="1"','s="0"').replace('<xf numFmtId="0"/><xf numFmtId="164"/>','<xf numFmtId="164"/>')]);
  const relocatedError=await page.evaluate(async bytes=>{const {readImportTable}=await import('/src/data/import-table.ts');try{await readImportTable(new File([new Uint8Array(bytes)],'relocated.xlsx'));return '';}catch(error){return error.message;}},Array.from(zipFixture(relocated)));
  assert.match(relocatedError,/格式.*文本/);console.log('PASS formatting safety follows declared relationship, not a conventional filename');
  const read=entries=>page.evaluate(async bytes=>{const {readImportTable}=await import('/src/data/import-table.ts');try{return {table:await readImportTable(new File([new Uint8Array(bytes)],'synthetic.xlsx'))};}catch(error){return {error:error.message};}},Array.from(zipFixture(entries)));
  const unnamed=await read(workbookEntries(sheetXml.replace('r="C2"','r="D2"')));assert.match(unnamed.error||'',/列标题/);console.log('PASS data outside declared header columns is not silently discarded');
  const shared=workbookEntries(sheetXml.replace('<c r="A2" t="inlineStr"><is><t>合成用户</t></is></c>','<c r="A2" t="s"><v>0</v></c>').replace('<c r="B2" t="n"><v>13800000001</v></c>',''));
  shared[3][1]=shared[3][1].replace('</Relationships>','<Relationship Id="strings" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/></Relationships>');
  shared.push(['xl/sharedStrings.xml','<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><r><t>合成</t></r><r><t>用户</t></r><rPh sb="0" eb="2"><t>phonetic</t></rPh></si></sst>']);
  assert.deepEqual((await read(shared)).table.rows,[['合成用户','','产品部']]);console.log('PASS shared rich strings and sparse cells preserve explicit column positions');
  const cases=[
   ['formula',workbookEntries(sheetXml.replace('<v>13800000001</v>','<f>HYPERLINK("https://invalid.example")</f><v>1</v>')),/公式/],
   ['malformed XML',workbookEntries(sheetXml.replace('</worksheet>','')),/XML 格式/],
   ['DTD',workbookEntries('<!DOCTYPE worksheet [<!ENTITY x "synthetic">]>'+sheetXml),/DTD/],
   ['merged cells',workbookEntries(sheetXml.replace('</worksheet>','<mergeCells><mergeCell ref="A1:B1"/></mergeCells></worksheet>')),/合并/],
   ['hidden row',workbookEntries(sheetXml.replace('<row r="2">','<row r="2" hidden="1">')),/隐藏行/],
   ['row limit',workbookEntries(sheetXml.replaceAll('r="2"','r="502"').replaceAll('A2','A502').replaceAll('B2','B502').replaceAll('C2','C502')),/500/],
   ['column limit',workbookEntries(sheetXml.replace('r="C2"','r="AY2"')),/50 列/],
   ['duplicate cell',workbookEntries(sheetXml.replace('r="B2"','r="A2"')),/唯一递增/],
   ['duplicate header',workbookEntries(sheetXml.replace('<t>电话</t>','<t>姓名</t>')),/重复/],
   ['bad shared string',workbookEntries(sheetXml.replace('r="B2" t="n"','r="B2" t="s"')),/共享字符串/],
  ];
  const external=workbookEntries();external[3][1]=external[3][1].replace('</Relationships>','<Relationship Id="external" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" Target="https://invalid.example/data" TargetMode="External"/></Relationships>');cases.push(['external relationship',external,/外链/]);
  const macro=workbookEntries();macro[0][1]=macro[0][1].replace('application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml','application/vnd.ms-excel.sheet.macroEnabled.main+xml');cases.push(['renamed macro workbook',macro,/宏/]);
  const multiple=workbookEntries();multiple[2][1]=multiple[2][1].replace('</sheets>','<sheet name="隐藏" sheetId="2" state="hidden" r:id="rId1"/></sheets>');cases.push(['ambiguous multiple sheets',multiple,/一个可见/]);
  let externalRequests=0;page.on('request',request=>{if(request.url().includes('invalid.example'))externalRequests++;});
  for(const [name,entries,expected] of cases){const result=await read(entries);assert.match(result.error||'',expected,name);console.log('PASS rejects '+name);}
  assert.equal(externalRequests,0);console.log('PASS imported contents execute no external requests');
  const boundaryRows=[Array.from({length:50},(_,index)=>'列'+(index+1)),...Array.from({length:500},()=>Array(50).fill('合成'))];
  const boundary=await read(tableWorkbookEntries(boundaryRows));assert.equal(boundary.error,undefined);assert.equal(boundary.table.rows.length,500);assert.equal(boundary.table.headers.length,50);console.log('PASS exact 500-row / 50-column boundary');
  const folder=path.resolve('.local/frontend-f9/xlsx');fs.mkdirSync(folder,{recursive:true});
  const organizationBytes=zipFixture(tableWorkbookEntries([['external_id','code','name','parent_code','operation'],['synthetic-xlsx-node','SYNTH-XLSX','XLSX 合成组织节点','','upsert']]));
  fs.writeFileSync(path.join(folder,'synthetic-organization.xlsx'),organizationBytes);
  await page.goto('http://127.0.0.1:5173/security/organizations');await page.getByRole('button',{name:'导入组织',exact:true}).click();
  const organizationDialog=page.getByRole('dialog',{name:'组织导入字段映射',exact:true});
  assert.equal(await organizationDialog.count(),1,'Only the selected organization import dialog is open');
  await organizationDialog.getByLabel('组织导入文件').setInputFiles({name:'synthetic-organization.xlsx',mimeType:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',buffer:Buffer.from(organizationBytes)});
  await page.getByText(/synthetic-organization.xlsx · 已读取 1 个组织节点/).waitFor();await organizationDialog.getByLabel('目标企业组织').selectOption({index:1});await organizationDialog.getByLabel('外部来源').fill('synthetic-xlsx-qa');
  assert.equal(await page.getByLabel('外部节点标识').inputValue(),'external_id');await page.getByRole('button',{name:'进入导入结果预览',exact:true}).click();await page.getByRole('heading',{name:'组织导入差异预览',exact:true}).waitFor();await page.getByText('XLSX 合成组织节点',{exact:false}).waitFor();
  assert.equal(await page.getByRole('button',{name:'导入 1 条通过记录',exact:true}).isDisabled(),true);await page.screenshot({path:path.join(folder,'organization-upload-preview.png'),fullPage:true});console.log('PASS actual XLSX Organization file upload → mapped preview; no import without explicit review');
  const userBytes=zipFixture(tableWorkbookEntries([['external_id','name','department','phone'],['synthetic-xlsx-user','XLSX 合成用户','产品部','13812345670']]));fs.writeFileSync(path.join(folder,'synthetic-user.xlsx'),userBytes);
  await page.goto('http://127.0.0.1:5173/security/users');await page.getByRole('button',{name:'批量导入',exact:true}).click();await page.getByRole('dialog',{name:'组织导入字段与差异',exact:true}).getByLabel('导入文件').setInputFiles({name:'synthetic-user.xlsx',mimeType:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',buffer:Buffer.from(userBytes)});
  await page.getByText(/synthetic-user.xlsx · 已读取 1 条记录/).waitFor();assert.equal(await page.getByLabel('唯一用户标识').inputValue(),'external_id');await page.getByRole('dialog',{name:'组织导入字段与差异',exact:true}).getByLabel('外部来源').fill('synthetic-xlsx-qa');await page.getByRole('button',{name:'进入导入结果预览',exact:true}).click();await page.getByText('2 · XLSX 合成用户',{exact:true}).waitFor();await page.screenshot({path:path.join(folder,'user-upload-preview.png'),fullPage:true});console.log('PASS actual XLSX User file upload → mapped preview; no commit or auto-permission');
 }finally{await browser.close();}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
