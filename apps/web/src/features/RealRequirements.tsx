import { useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import { accessToken } from '../data/access';
import { realRequirements, requirementReadFailure, REQUIREMENT_WINDOW_SIZE, type RealKnowledgeRequirement, type RealRequirementsWindow } from '../data/real-requirements';
import { Alert, Badge, Button, Card, Empty, ErrorState, Input, PageHeader, Select, Skeleton, Table } from '../ui/components';
import { Link, navigate, useLocation } from '../ui/router';

export function requirementsLocation(location: string, id?: string) {
  const [path, search = ''] = location.split('?');
  const query = new URLSearchParams(search), rawOffset = query.get('offset') ?? '0';
  const pathId = path.startsWith('/resources/requirements/') ? path.slice('/resources/requirements/'.length) : undefined;
  return {
    businessId: query.get('business') || undefined,
    selectedId: id || pathId || query.get('selected') || query.get('bind') || '',
    binding: query.has('bind'),
    offset: /^\d+$/.test(rawOffset) && Number.isSafeInteger(Number(rawOffset)) ? Number(rawOffset) : NaN,
  };
}

export function requirementStateLabel(row: RealKnowledgeRequirement) {
  if (row.satisfied) return '已满足（当前核验）';
  if (row.evidenceOrigin === 'synthetic') return '待真实证据核验';
  const labels: Record<string, string> = { 'Needs Confirmation': '待确认', 'Missing Dependency': '缺少依赖', Conflict: '存在冲突', Confirmed: '需求已确认，待核验', 'Not Applicable': '不适用', Ready: '待复核绑定', Unknown: '核验事实缺失' };
  return labels[row.state] ?? '待核验';
}

export interface RealRequirementsViewProps {
  data?: RealRequirementsWindow; loading: boolean; error?: string; tabs?: ReactNode;
  query: string; unmet: boolean; selectedId: string; sourceBusinessId: string; offset: number; binding: boolean;
  onQuery(value: string): void; onUnmet(value: boolean): void; onSource(value: string): void;
  onSelect(value: string): void; onOffset(value: number): void; onReload(): void;
}

/** Same formal requirements region, backed only by authorized parent Business facts. */
export function RealRequirementsView(props: RealRequirementsViewProps) {
  const { data, loading, error, tabs, query, unmet, selectedId, sourceBusinessId, offset, binding, onQuery, onUnmet, onSource, onSelect, onOffset, onReload } = props;
  const sources = data?.businesses ?? [];
  const rows = sources.flatMap(source => source.status === 'ok' ? source.requirements : []);
  const failures = sources.filter(source => source.status !== 'ok');
  const filtered = rows.filter(row => (row.description + row.businessName + row.sourceNode).toLocaleLowerCase().includes(query.toLocaleLowerCase()) && (!unmet || !row.satisfied));
  const matching = rows.filter(row => row.key === selectedId || row.id === selectedId);
  const selected = selectedId ? matching.length === 1 ? matching[0] : undefined : filtered[0];
  const metrics: [string, number][] = [['当前窗口需求', rows.length], ['当前核验满足', rows.filter(row => row.satisfied).length], ['尚未核验满足', rows.filter(row => !row.satisfied).length], ['必需需求', rows.filter(row => row.mandatory).length]];
  const busy = loading || !data || !!error;
  const hasSuccessfulSource = sources.some(source => source.status === 'ok');
  const canNext = Number.isSafeInteger(offset) && offset <= Number.MAX_SAFE_INTEGER - REQUIREMENT_WINDOW_SIZE;
  return <>
    <PageHeader title="知识需求" description="查看业务分析生成的知识需求及当前核验事实。" actions={<>
      <Button variant="secondary" disabled title="当前真实页面提供业务范围内的读取；匹配和绑定需在所属业务中核实。">批量匹配</Button>
      <Button disabled={busy} onClick={() => onUnmet(!unmet)}>{unmet ? '查看全部' : '查看未满足'}</Button>
    </>}/>
    {tabs}
    <div className="resource-layout"><div className="stack">
      <Alert title="当前授权来源窗口">{sourceBusinessId ? '已定位一个来源业务。' : `正在查看来源行偏移 ${Number.isSafeInteger(offset) ? offset : '无效'} 的 ${REQUIREMENT_WINDOW_SIZE} 行窗口。`}窗口经过权限过滤，可能为空或不足 {REQUIREMENT_WINDOW_SIZE} 项；这不代表全部业务或全局需求数量。</Alert>
      <div className="metrics four-metrics requirement-metrics">{metrics.map(([label, value]) => <Card key={label}><small>{label}</small><p className="metric-value">{busy || failures.length > 0 && !hasSuccessfulSource ? '—' : value}</p></Card>)}</div>
      <Card>
        <div className="filter-bar">
          <Input aria-label="搜索需求" value={query} onChange={event => onQuery(event.target.value)} placeholder="搜索当前窗口的需求、来源业务或节点…"/>
          <Select aria-label="来源业务" value={sourceBusinessId} onChange={event => onSource(event.target.value)}>
            <option value="">当前业务窗口</option>
            {sourceBusinessId && !sources.some(source => source.businessId === sourceBusinessId) && <option value={sourceBusinessId}>指定来源业务</option>}
            {sources.filter(source => source.businessId).map(source => <option key={source.businessId} value={source.businessId}>{source.businessName}</option>)}
          </Select>
          <Select aria-label="需求状态" value={unmet ? 'unmet' : 'all'} onChange={event => onUnmet(event.target.value === 'unmet')}><option value="all">全部状态</option><option value="unmet">尚未核验满足</option></Select>
          <Button variant="secondary" disabled={loading} onClick={onReload}>重新读取</Button>
        </div>
        {loading ? <Skeleton/> : error ? <ErrorState message={error} onRetry={onReload}/> : data && <>
          {failures.length > 0 && <Alert tone="amber" title="部分来源未读取成功">以下来源未计入需求指标，不能按空需求或已完成处理。</Alert>}
          {sources.map((source, index) => source.status !== 'ok' && <Alert key={source.businessId ?? index} tone={source.status === 'denied' ? 'amber' : 'red'} title={source.businessName}>{source.message}</Alert>)}
          {(hasSuccessfulSource || !failures.length) && <Table caption="当前已读取业务的知识需求" rows={filtered} rowKey={row => row.key} columns={[
            { key: 'name', title: '需求名称', render: row => <button className="link-button" onClick={() => onSelect(row.key)}>{row.description}</button> },
            { key: 'business', title: '来源业务', render: row => <Link href={'/businesses/' + row.businessId}>{row.businessName} · r{row.revision}</Link> },
            { key: 'knowledge', title: '当前匹配', render: row => row.binding ? <span>固定引用 · {row.binding.version}<small className="muted">（匹配不等于已满足）</small></span> : '未绑定知识版本' },
            { key: 'status', title: '状态', render: row => <Badge tone={row.satisfied ? 'green' : row.state === 'Conflict' ? 'red' : 'amber'}>{requirementStateLabel(row)}</Badge> },
            { key: 'actions', title: '操作', render: row => <Button variant="ghost" onClick={() => onSelect(row.key)}>查看</Button> },
          ]}/>}
          {!rows.length && (!failures.length || hasSuccessfulSource) && <p className="muted">当前成功读取的来源未返回知识需求。可继续读取下一来源窗口，或从业务页定位来源；没有全局结束或全部满足结论。</p>}
        </>}
        {!sourceBusinessId && <div className="pagination">
          <span className="muted">每次读取 {REQUIREMENT_WINDOW_SIZE} 个来源行；无全局总数。</span>
          <Button variant="secondary" disabled={loading || !Number.isSafeInteger(offset) || offset <= 0} onClick={() => onOffset(Math.max(0, offset - REQUIREMENT_WINDOW_SIZE))}>上一来源窗口</Button>
          <Button variant="secondary" disabled={loading || !canNext} onClick={() => onOffset(offset + REQUIREMENT_WINDOW_SIZE)}>下一来源窗口</Button>
        </div>}
      </Card>
    </div><aside><Card title="需求详情">
      {loading ? <Skeleton rows={2}/> : selected && !error ? <div className="stack">
        <Badge tone={selected.mandatory ? 'red' : 'blue'}>{selected.mandatory ? '必需知识' : '补充知识'}</Badge>
        <h3>来源说明</h3><div className="resource-note"><p>{selected.description}</p><small>来源：{selected.businessName} / {selected.sourceNode} · 修订 {selected.revision}</small><small>{selected.origin === 'blueprint_analysis' ? '业务蓝图分析生成' : '业务访谈生成'}；{selected.confirmed ? '需求本身已确认' : '需求本身待确认'}</small></div>
        <h3>当前匹配与核验</h3><Alert tone={selected.satisfied ? 'green' : 'amber'} title={requirementStateLabel(selected)}>{selected.detail}</Alert>
        {selected.binding ? <div className="resource-note"><p>知识资源：{selected.binding.resourceId}</p><p>固定版本：{selected.binding.version}</p><small>此处仅展示业务持有的引用，不推断资源名称、当前可读权限或发布资格。</small></div> : <p>尚未绑定固定知识版本。</p>}
        <small>证据来源：{selected.evidenceOrigin === 'authoritative' ? '服务端权威核验' : '合成证据，不能作为真实满足结论'}。需求确认、绑定与知识覆盖/有效性/访问核验分别记录。</small>
        {binding && <Alert tone="amber">已定位待绑定需求。请进入所属业务核实候选和版本；本页未执行绑定，也未提交确认。</Alert>}
        <div className="actions"><Link href={'/businesses/' + selected.businessId}>查看所属业务</Link><Link href={'/businesses/' + selected.businessId + '/designer'}>打开业务设计器</Link><Link href="/resources/knowledge">查看知识资源</Link></div>
      </div> : <Empty title={selectedId ? '当前窗口无法定位该需求' : '请选择需求'} description={selectedId ? '该需求可能属于其他来源窗口，或当前无权读取。请通过所属业务定位，不能据此判定需求不存在。' : '从已读取的知识需求中选择一项，查看来源、固定引用和核验事实。'}/>}
      <Alert tone="amber" title="匹配与检索边界">知识解析、检索与版本验证尚未开放；本页未执行自动推荐、验证或批量绑定。上传、需求确认与资源绑定均不自动证明知识需求已满足。</Alert>
    </Card></aside></div>
  </>;
}

export function RealRequirements({ tabs, id }: { tabs?: ReactNode; id?: string }) {
  const location = useLocation(), route = requirementsLocation(location, id);
  const generation = useSyncExternalStore(accessToken.subscribe, accessToken.snapshot, accessToken.snapshot);
  const [query, setQuery] = useState(''), [unmet, setUnmet] = useState(false), [reload, setReload] = useState(0);
  const [selection, setSelection] = useState({ location: '', id: '' });
  const key = `${generation}:${route.businessId ?? ''}:${route.offset}:${reload}`;
  const [result, setResult] = useState<{ key: string; data?: RealRequirementsWindow; error?: string }>({ key: '' });
  useEffect(() => {
    let active = true;
    void realRequirements.load(route.offset, route.businessId).then(data => {
      if (active && accessToken.snapshot() === generation) setResult({ key, data });
    }).catch(error => {
      if (active && accessToken.snapshot() === generation) setResult({ key, error: requirementReadFailure(error).message });
    });
    return () => { active = false; };
  }, [key, generation, route.offset, route.businessId]);
  const current = result.key === key ? result : undefined;
  function changeSource(businessId: string) { navigate('/resources/requirements' + (businessId ? '?business=' + encodeURIComponent(businessId) : '')); }
  function changeOffset(offset: number) { navigate('/resources/requirements?offset=' + offset); }
  return <RealRequirementsView data={current?.data} error={current?.error} loading={!current} tabs={tabs} query={query} unmet={unmet}
    selectedId={selection.location === location ? selection.id : route.selectedId} sourceBusinessId={route.businessId ?? ''} offset={route.offset} binding={route.binding}
    onQuery={setQuery} onUnmet={setUnmet} onSource={changeSource} onSelect={value => setSelection({ location, id: value })} onOffset={changeOffset} onReload={() => setReload(value => value + 1)}/>;
}
