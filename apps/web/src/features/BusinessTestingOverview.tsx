import { adaptBusiness } from '../data/business-api';
import { formatDate } from '../ui/datetime';
import { useEffect, useRef, useState } from 'react';
import { AgentAssemblyClient } from '../data/agent-assembly';
import { AgentRuntimeTestClient } from '../data/agent-runtime-test';
import {
  BUSINESS_TEST_STATUS_TEXT, loadAgentTestFacts, loadBusinessTestingRow, matchesBusinessQuery, type BusinessTestingDeps, type BusinessTestingRow,
} from '../data/business-testing';
import { BusinessTestPublicationClient } from '../data/business-test-publication';
import { listModels } from '../data/data-qa';
import { existingAgentsWithDataQa } from '../data/generate-agent';
import { platform } from '../data/service';
import { Alert, Button, Card, ErrorState, Input, PageHeader, Pagination, Skeleton, Status, Table } from '../ui/components';
import { Link } from '../ui/router';

const PAGE_SIZE = 8;


const BUSINESS_PAGE = 100;
/** The API lists oldest first in pages of 100; read every page and show the newest business first. */
export async function loadBusinessesNewestFirst(): Promise<{ id: string; name: string }[]> {
  const found: { id: string; name: string; createdAt: string }[] = [];
  for (let offset = 0; ; offset += BUSINESS_PAGE) {
    const page = await platform.http.request('/businesses?limit=' + BUSINESS_PAGE + '&offset=' + offset);
    if (!Array.isArray(page)) throw new Error('业务目录响应无效');
    for (const raw of page) {
      const record = adaptBusiness(raw);
      found.push({ id: record.id, name: record.name, createdAt: String((raw as { created_at?: unknown }).created_at ?? '') });
    }
    if (page.length < BUSINESS_PAGE) break;
  }
  return found.sort((a, b) => b.createdAt.localeCompare(a.createdAt)).map(({ id, name }) => ({ id, name }));
}

/** Real-mode 业务测试 overview: per-business publication and agent test state. */
export function BusinessTestingOverview() {
  const [businesses, setBusinesses] = useState<{ id: string; name: string }[]>();
  const [error, setError] = useState('');
  const [query, setQuery] = useState(''), [page, setPage] = useState(1);
  const [rows, setRows] = useState<Record<string, BusinessTestingRow | 'error'>>({});
  const [deps, setDeps] = useState<BusinessTestingDeps>();
  const [models, setModels] = useState<{ id: string; name: string; agents: number }[]>([]);
  const mounted = useRef(true);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);

  useEffect(() => {
    (async () => {
      try {
        const list = await loadBusinessesNewestFirst();
        const facts = await loadAgentTestFacts(new AgentAssemblyClient(platform.http), new AgentRuntimeTestClient(platform.http));
        const qaModels = await listModels().catch(() => []);
        if (!mounted.current) return;
        setModels(qaModels.map(model => ({ id: model.id, name: model.name, agents: existingAgentsWithDataQa(facts.agents, facts.agentVersions, model.id).length })));
        setBusinesses(list);
        setDeps({ versions: id => platform.http.businesses.versions(id), publications: new BusinessTestPublicationClient(platform.http), ...facts });
      } catch (reason) { if (mounted.current) setError(reason instanceof Error ? reason.message : '业务测试概览读取失败'); }
    })();
  }, []);

  const filtered = (businesses ?? []).filter(item => matchesBusinessQuery(item, query));
  const shownModels = models.filter(item => matchesBusinessQuery(item, query));
  const visible = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const visibleKey = visible.map(item => item.id).join(',');
  useEffect(() => {
    if (!deps) return;
    for (const business of visible) {
      if (rows[business.id]) continue;
      void loadBusinessTestingRow(business, deps).then(row => { if (mounted.current) setRows(current => ({ ...current, [business.id]: row })); })
        .catch(() => { if (mounted.current) setRows(current => ({ ...current, [business.id]: 'error' })); });
    }
  }, [deps, visibleKey]);

  if (error) return <ErrorState message={error} onRetry={() => location.reload()} />;
  if (!businesses) return <Skeleton />;
  return <><PageHeader title="业务测试" description="按业务查看能力发布、智能体与对话测试情况。" />
    <Card>
      <div className="filter-bar"><Input aria-label="搜索业务" placeholder="搜索业务名称或编号…" value={query} onChange={event => { setQuery(event.target.value); setPage(1); }} /></div>
      <Table caption="业务测试列表" rows={visible} rowKey={item => item.id} columns={[
        { key: 'name', title: '业务', render: item => <Link href={'/testing/businesses/' + item.id}>{item.name}</Link> },
        { key: 'version', title: '最新测试版本', render: item => { const row = rows[item.id]; return !row ? '读取中…' : row === 'error' ? '读取失败' : row.latest ? '修订 ' + row.latest.revision + ' · ' + formatDate(row.latest.frozenAt) : '尚未冻结'; } },
        { key: 'caps', title: '能力', render: item => { const row = rows[item.id]; return row && row !== 'error' ? row.published + ' / ' + row.total + ' 已发布 · ' + row.passed + ' 项测试通过' : '—'; } },
        { key: 'agents', title: '关联智能体', render: item => { const row = rows[item.id]; return row && row !== 'error' ? row.agentCount + ' 个' + (row.agentTested ? ' · 对话测试已通过' : '') : '—'; } },
        { key: 'status', title: '状态', render: item => { const row = rows[item.id]; return row && row !== 'error' ? <Status value={BUSINESS_TEST_STATUS_TEXT[row.status]} /> : '—'; } },
      ]} />
      {!filtered.length && <Alert tone="blue">没有匹配的业务。</Alert>}
      {!!shownModels.length && <Table caption="问数模型测试列表" rows={shownModels} rowKey={item => item.id} columns={[
        { key: 'name', title: '问数模型', render: item => <Link href={'/testing/businesses/' + item.id}>{item.name}</Link> },
        { key: 'kind', title: '类型', render: () => '问数模型' },
        { key: 'agents', title: '关联智能体', render: item => item.agents + ' 个' },
      ]} />}
      <Pagination page={page} count={filtered.length} pageSize={PAGE_SIZE} onChange={setPage} />
      <Button variant="secondary" onClick={() => { setRows({}); setBusinesses(undefined); setDeps(undefined); location.reload(); }}>刷新</Button>
    </Card></>;
}
