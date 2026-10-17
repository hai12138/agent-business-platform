/** Terminal display labels only; model enums, exact references and custom names stay unchanged. */
const labels:Readonly<Record<string,string>>={
 Chat:'对话生成',Reasoning:'推理',ToolCalling:'工具调用',StructuredOutput:'结构化输出',Streaming:'流式输出',Embedding:'文本向量',Vision:'视觉理解',Rerank:'检索重排',Reranker:'检索重排',
 TEST:'测试环境',PROD:'生产环境',local:'本地',cloud:'云端',
 healthy:'健康',unverified:'未验证',passed:'通过',failed:'失败',pending:'等待检测',enabled:'已启用',disabled:'已停用',
 Draft:'草稿',Frozen:'已冻结',Published:'已发布',Previewed:'已预览',available:'可用',unavailable:'不可用',revoked:'已撤销',
 agents:'智能体',knowledge:'知识',policies:'策略',models:'模型',platform:'平台',agent:'智能体',platform_ai:'平台人工智能资源池',agent_runtime:'智能体运行资源池',
 'synthetic-preview':'合成预览',
 model_credential:'模型凭据',model_registry:'模型注册表',read:'读取',provision:'录入',use:'使用',revoke:'撤销',test_connection:'连接测试',
};
export function modelDisplay(value:unknown):string {
 const key=String(value??'—');
 return Object.prototype.hasOwnProperty.call(labels,key)?labels[key]:key;
}

/** Add context to an opaque code without changing retained errors or existing recovery guidance. */
export function modelError(value:string):string {
 return /^[A-Za-z_][A-Za-z0-9_.:-]*$/.test(value)
  ? '模型操作未完成，请核对后重新读取（错误码：'+value+'）'
  : value;
}
