/** Display labels only; protocol values remain unchanged and unknown values stay visible. */
const environments:Readonly<Record<string,string>>={TEST:'测试环境',PROD:'生产环境'};
const modelLocations:Readonly<Record<string,string>>={local:'本地',cloud:'云端'};
const channels:Readonly<Record<string,string>>={web:'网页端',h5:'移动网页端'};
function label(value:string,labels:Readonly<Record<string,string>>):string {
 return Object.prototype.hasOwnProperty.call(labels,value)?labels[value]:value;
}
export const displayAgentEnvironment=(value:string)=>label(value,environments);
export const displayAgentModelLocation=(value:string)=>label(value,modelLocations);
export const displayAgentChannel=(value:string)=>label(value,channels);
