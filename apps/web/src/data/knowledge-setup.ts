/** Knowledge setup on a container installation: which embedding model the knowledge base uses. */
export interface SetupTransport { request(path: string, method?: string, body?: unknown): Promise<unknown> }
export interface KnowledgeSetupState { state: 'unavailable' | 'ready' | 'enabled'; model: { id: string; name: string } | null }

const messages: Record<string, string> = {
  model_not_found: '找不到这个模型，请刷新后重试。',
  model_not_embedding: '这个模型不是已启用的嵌入模型。',
  model_no_dimensions: '这个模型没有设置“文本向量声明维度”，请先在模型配置里填写并保存（测试连接后可直接填入检测到的维度）。',
  model_no_credential: '这个模型还没有可用的 API 密钥，请先保存密钥。',
  model_credential_changed: '这个模型在保存密钥之后又被修改，请重新保存 API 密钥后再试。',
  model_address_invalid: '这个模型的地址不符合要求，无法用于知识库。',
  knowledge_engine_unready: '知识引擎还没有就绪，请几分钟后再试。',
  knowledge_already_enabled: '知识库向量模型已经启用，不能在页面上更换。',
  knowledge_setup_unavailable: '当前安装不支持在页面上启用知识库。',
  knowledge_setup_busy: '正在启用中，请稍候。',
  knowledge_setup_failed: '启用没有完成，请稍后重试或联系部署人员。',
};
export const knowledgeSetupError = (code: string): string => messages[code] ?? messages.knowledge_setup_failed;

export class KnowledgeSetupClient {
  constructor(private readonly transport: SetupTransport) {}

  async state(): Promise<KnowledgeSetupState> {
    const row = await this.transport.request('/knowledge-setup') as Record<string, unknown> | null;
    const state = row?.state;
    if (state !== 'unavailable' && state !== 'ready' && state !== 'enabled') throw new Error('invalid setup state');
    const model = row?.embedding_model as { id?: unknown; name?: unknown } | null | undefined;
    return { state, model: model && typeof model.id === 'string' && typeof model.name === 'string' ? { id: model.id, name: model.name } : null };
  }

  /** Resolves when the platform accepted the request and is about to restart; throws with a stable code otherwise. */
  async enable(modelId: string): Promise<void> {
    try { await this.transport.request('/knowledge-setup', 'POST', { embedding_model_id: modelId }); }
    catch (reason) {
      const code = (reason as { reasonCode?: unknown })?.reasonCode;
      throw new Error(knowledgeSetupError(typeof code === 'string' ? code : 'knowledge_setup_failed'), { cause: reason });
    }
  }
}

/** Polls /api/health until the restarted platform answers, then the setup state until it says enabled. */
export async function waitForRestart(
  client: KnowledgeSetupClient,
  options: { health: () => Promise<boolean>; sleep?: (ms: number) => Promise<void>; now?: () => number; timeoutMs?: number },
): Promise<KnowledgeSetupState | null> {
  const sleep = options.sleep ?? (ms => new Promise<void>(resolve => setTimeout(resolve, ms)));
  const now = options.now ?? Date.now, deadline = now() + (options.timeoutMs ?? 180_000);
  await sleep(3000);
  while (now() < deadline) {
    try {
      if (await options.health()) {
        const state = await client.state();
        if (state.state === 'enabled') return state;
      }
    } catch { /* the platform is restarting */ }
    await sleep(3000);
  }
  return null;
}
