import {userError} from './user-display';
export {userTone as adminTone} from './user-display';

/** Finite display labels; requests, authorization and persisted values keep their original keys. */
const states:Readonly<Record<string,string>>={
 enabled:'启用',disabled:'停用',archived:'已归档',active:'有效',inactive:'无效',unbound:'已解绑',
 success:'成功',failed:'失败',Pending:'待处理',Conflict:'冲突',pending:'待处理',unmapped:'待映射',conflict:'冲突',
};
const principals:Readonly<Record<string,string>>={human:'人员',service:'服务身份'};
function label(value:unknown,table:Readonly<Record<string,string>>){
 const key=String(value??'—');return Object.prototype.hasOwnProperty.call(table,key)?table[key]:key;
}
export function adminDisplay(value:unknown):string{return label(value,states);}
export function adminPrincipal(value:unknown):string{return label(value,principals);}
/** String(Error) is already used by preview editors; accept only a complete, bounded code. */
export function adminError(value:string):string{
 const wrapped=/^(?:Error|DataError): ([A-Za-z_][A-Za-z0-9_.:-]*)$/.exec(value);
 return userError(wrapped?wrapped[1]:value);
}
