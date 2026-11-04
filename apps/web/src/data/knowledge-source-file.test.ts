import {expect,it} from 'vitest';
import {faqSourceFile} from './knowledge-source-file';

it('keeps multiline user text exactly, with explicit question and answer delimiters',async()=>{
 const file=faqSourceFile('报修',' 问题\n第二行 ',' 答案\n第二段 ',1000);
 expect(file.name).toBe('报修.txt');expect(await file.text()).toBe('问题：\n 问题\n第二行 \n\n答案：\n 答案\n第二段 ');
});
it('counts UTF8 bytes and rejects empty content and invalid filenames before upload',()=>{
 expect(()=>faqSourceFile('中文','问题','答案',20)).toThrow('容量');
 expect(()=>faqSourceFile('../file','问题','答案',1000)).toThrow('来源名称');
 expect(()=>faqSourceFile('file',' \n ','答案',1000)).toThrow('问题与答案');
});
