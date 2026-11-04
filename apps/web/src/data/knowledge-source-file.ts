/** FAQ entry retains the supplied text through the ordinary file/source command. */
export function faqSourceFile(name:string,question:string,answer:string,maxBytes:number):File {
  const label=name.trim();
  if(!label||label.length>160||(/[\\/]/u.test(label)||Array.from(label).some(char=>char.charCodeAt(0)<32)))throw new Error('请填写有效的来源名称');
  if(!question.trim()||!answer.trim())throw new Error('请填写问题与答案');
  if(question.length>4000||answer.length>20000)throw new Error('问题或答案超过长度限制');
  const file=new File(['问题：\n',question,'\n\n答案：\n',answer],label+'.txt',{type:'text/plain'});
  if(file.size>maxBytes)throw new Error('常见问题超过文件容量上限');
  return file;
}
