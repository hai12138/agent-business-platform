import {expect,it} from 'vitest';
import {releaseEnvironment,releaseChannel,releaseCategory,releaseResult,releaseStep,releasePool,releaseLocation,releaseStatus,releaseError,releaseTone} from './release-display';
it('labels closed release and testing dimensions without changing their values',()=>{
 expect(['TEST','PROD'].map(releaseEnvironment)).toEqual(['测试环境','生产环境']);expect(['Web','WeCom','Feishu','API'].map(releaseChannel)).toEqual(['网页 / 移动端','企业微信','飞书','API']);
 expect(['Business','Business Capability','Enterprise Capability','Knowledge','Business Role','Provider','Model','Model Policy','Dependency Snapshot'].map(releaseCategory)).toEqual(['业务','业务能力','企业能力','知识','业务角色','提供方','模型','模型策略','依赖快照']);
 expect(['PASS','FAIL','BLOCKED','ALLOW','DENY'].map(releaseResult)).toEqual(['通过','失败','阻断','允许','拒绝']);expect(['Identity','Permission','Capability','Side Effect','Deterministic Assertion'].map(releaseStep)).toEqual(['身份','权限','能力','业务副作用','确定性断言']);
 expect(['fast','reasoning','vision','reranker','fallback'].map(releasePool)).toEqual(['快速模型','推理模型','视觉模型','重排模型','回退模型']);expect(['local','cloud'].map(releaseLocation)).toEqual(['本地','云端']);
 expect(['structure_verified','incomplete','Missing','Published','WAITING_HUMAN'].map(releaseStatus)).toEqual(['结构已验证','不完整','缺失','已发布','等待人员办理']);expect(['structure_verified','incomplete','Missing','Published'].map(releaseTone)).toEqual(['blue','blue','amber','green']);
});
it.each(['constructor','__proto__','toString','TEST Name（虚构）','unknown_state'])('preserves unknown display value %s',value=>{for(const label of [releaseEnvironment,releaseChannel,releaseCategory,releaseResult,releaseStep,releasePool,releaseLocation,releaseStatus])expect(label(value)).toBe(value);});
it('keeps arbitrary diagnostic text while explaining a bounded error code',()=>{expect(releaseError('RELEASE_BLOCKED')).toBe('操作未完成，请核对当前状态（错误码：RELEASE_BLOCKED）');expect(releaseError('DataError: RELEASE_BLOCKED')).toContain('错误码：RELEASE_BLOCKED');expect(releaseError('arbitrary upstream sentence')).toBe('arbitrary upstream sentence');});
