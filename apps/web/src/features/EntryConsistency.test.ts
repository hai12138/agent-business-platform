import { afterEach, expect, it, vi } from 'vitest';
import appShell from '../ui/AppShell.tsx?raw';
import slaRuntime from './SlaRuntime.tsx?raw';
import localNotifications from './LocalNotifications.tsx?raw';
import workItemLink from './WorkItemLink.tsx?raw';
import userRuntime from './RealUserRuntime.tsx?raw';
import agentTest from './RealAgentRuntimeTest.tsx?raw';
import businessTesting from './BusinessTestingDetail.tsx?raw';
import realAgents from './RealAgents.tsx?raw';
import generate from './GenerateAgentFromBusiness.tsx?raw';
import releaseCenter from './RealReleaseCenter.tsx?raw';
import traceRuntime from './RuntimeTracePanel.tsx?raw';
import governance from './RealResourceGovernance.tsx?raw';
import admission from '../data/model-admission.ts?raw';
import wizardData from '../data/business-wizard.ts?raw';
import dataQa from './DataQaPages.tsx?raw';
import publication from './RealBusinessPublication.tsx?raw';
import agentDetail from './RealAgentDetail.tsx?raw';
import { platform } from '../data/service';
import { BusinessTestPublicationClient } from '../data/business-test-publication';
import { loadRoutingContext, routingSeedName } from '../data/routing-context';
import { notificationLinks } from './LocalNotifications';

const sources: Record<string, string> = {
  '../ui/AppShell.tsx': appShell, './RealUserRuntime.tsx': userRuntime, './RealAgentRuntimeTest.tsx': agentTest, './BusinessTestingDetail.tsx': businessTesting,
  './RealAgents.tsx': realAgents, './GenerateAgentFromBusiness.tsx': generate, './RealReleaseCenter.tsx': releaseCenter, './RuntimeTracePanel.tsx': traceRuntime,
  './RealResourceGovernance.tsx': governance, '../data/model-admission.ts': admission, './DataQaPages.tsx': dataQa, './RealBusinessPublication.tsx': publication, './RealAgentDetail.tsx': agentDetail, '../data/business-wizard.ts': wizardData,
};
const source = (path: string) => sources[path];
afterEach(() => vi.restoreAllMocks());

it('keeps a scheduled-task conversation on its channel; work items no longer have a page link builder', () => {
  expect(notificationLinks({ endUser: true, mobile: false }).conversation('a-1', 'c-1')).toBe('/conversation/a-1?conversation=c-1');
  expect(notificationLinks({ endUser: true, mobile: true }).conversation('a-1', 'c-1')).toBe('/h5?agent=a-1&conversation=c-1');
  expect(notificationLinks({ endUser: true, mobile: true }).conversation('a-1', null)).toBe('/h5?agent=a-1');
  expect('instance' in notificationLinks({ endUser: false, mobile: false })).toBe(false);
});

it('passes the context from each place the bell is mounted, and sends the admin 我的待办 to the approvals list', () => {
  expect(source('../ui/AppShell.tsx')).toContain('<NotificationBell context={{endUser:false,mobile:false}}/>');
  expect(source('../ui/AppShell.tsx')).toContain('href="/runtime/approvals" aria-label="我的待办"');
  expect(source('./RealUserRuntime.tsx')).toContain('<NotificationBell context={{endUser:true,mobile}}/>');
});

it('seeds default cases with the business name when exactly one business is assembled, else the agent name', async () => {
  expect(routingSeedName('智能体', { businessName: '采购业务' })).toBe('采购业务');
  expect(routingSeedName('智能体', {})).toBe('智能体');
  expect(routingSeedName('智能体')).toBe('智能体');
  vi.spyOn(platform.http.businesses, 'versions').mockResolvedValue([]);
  vi.spyOn(BusinessTestPublicationClient.prototype, 'list').mockResolvedValue([]);
  const get = vi.spyOn(platform.http.businesses, 'get').mockResolvedValue({ id: 'b-1', name: '采购业务' } as never);
  const capability = (business: string) => ({ business_id: business, business_version_id: 'v', publication_id: 'p', capability_id: 'c' });
  const version = (businesses: string[]) => ({ id: 'v', capabilities: businesses.map(capability), configuration: {} }) as never;
  expect((await loadRoutingContext(version(['b-1', 'b-1']))).businessName).toBe('采购业务');
  expect((await loadRoutingContext(version(['b-1', 'b-2']))).businessName).toBeUndefined();
  expect((await loadRoutingContext(version([]))).businessName).toBeUndefined();
  expect(get).toHaveBeenCalledTimes(1);
});

it('shows the same 发布前检查 on the agent test page as on the business test page, from one shared routing context', () => {
  const page = source('./RealAgentRuntimeTest.tsx');
  expect(page).toContain('<PreReleaseChecklist key={version.id} version={version} rows={routingContext.rows}');
  expect(page).toContain('context={routingContext}');
  expect(page).toContain('id="auto-test-card"');
  expect(source('./BusinessTestingDetail.tsx')).toContain('<PreReleaseChecklist key={chosen.latestVersion.id}');
});

it('has no live producer of the old /testing?agent= address', () => {
  for (const file of ['./RealAgents.tsx', './GenerateAgentFromBusiness.tsx', './RealReleaseCenter.tsx', './RealAgentRuntimeTest.tsx']) {
    expect(source(file).replace(/`\/testing\?agent=X[^`]*`/, '')).not.toMatch(/'\/testing\?agent='/);
  }
});

it('points the former model-policy links at pages that exist', () => {
  expect(source('./RealAgents.tsx')).not.toContain('/model-policy');
  expect(source('./RealAgents.tsx')).toContain("navigate('/agents/' + agent.id + '/builder')}>查看模型设置");
  expect(source('./RealAgentDetail.tsx')).not.toContain('/model-policy');
  expect(source('./RuntimeTracePanel.tsx')).not.toContain('model-policy');
  expect(source('./RealResourceGovernance.tsx')).not.toContain('/settings/model-policy');
  expect(source('../data/model-admission.ts')).not.toContain('/model-policy');
});

it('lets the data-QA model page open its routing test, and the business test page read ?version=', () => {
  expect(source('./DataQaPages.tsx')).toContain("href={'/testing/businesses/' + id}>智能体路由测试");
  expect(source('./RealBusinessPublication.tsx')).toContain("'/testing/businesses/' + businessId + (version ? '?version=' + version.id : '')");
});

it('filters the release channels and versions by ?agent=, with links between the agent pages and those views', () => {
  const center = source('./RealReleaseCenter.tsx');
  expect(center).toContain(".get('agent')");
  expect(center).toContain("const agentFilter = !agentId && view !== 'overview' && filter ? filter : undefined;");
  expect(center).toContain("'/releases/channels?agent=' + agentId");
  expect(center).toContain("'/releases/versions?agent=' + agentId");
  expect(center).toContain('（无测试入口或候选，不能对比）');
  expect(center).toContain("'/agents/' + agentFilter + (view === 'versions' ? '/versions' : '/releases')");
  expect(source('./RealAgentDetail.tsx')).toContain("'/releases/versions?agent='+draft.id");
});

it('links to no retired or unmounted role page from live code', () => {
  for (const file of ['./RealResourceGovernance.tsx', '../data/business-wizard.ts', './RealAgents.tsx', './RealAgentDetail.tsx', '../ui/AppShell.tsx']) {
    expect(source(file)).not.toMatch(/\/security\/(?:business|platform)-roles/);
  }
});

it('opens work items of the bell and the SLA inbox through the agent that handles them, never an instance page', () => {
  expect(slaRuntime).toContain('<WorkItemLink instanceId={i.occurrence.instance_id} taskId={i.occurrence.task_id} mobile={mobile}');
  expect(slaRuntime).not.toContain("'/runtime/'+i.occurrence.instance_id");
  expect(localNotifications).toContain('<SlaInbox onNavigate={()=>setOpen(false)} mobile={context.mobile}/>');
  expect(localNotifications).toContain('<WorkItemLink instanceId={row.instance_id as string} taskId={row.task_id} mobile={context.mobile}');
  expect(localNotifications).toContain('<WorkItemLink instanceId={row.intent.instance_id} taskId={row.intent.task_id} mobile={context.mobile}');
  expect(localNotifications).not.toContain('/my-work/instances');
  expect(localNotifications).not.toContain('links.instance');
});

it('navigates only with a resolved agent page, disables the button while resolving and reports a miss or failure inline', () => {
  expect(workItemLink).toContain("if ('href' in result) { onNavigate(); navigate(result.href); } else onFailure(result.error);");
  expect(workItemLink).toContain('<Button variant="secondary" disabled={busy}');
  expect(workItemLink).toContain('setBusy(true); onFailure(');
  expect(localNotifications).toContain('{workError&&<Alert tone="amber">{workError}</Alert>}');
  expect(slaRuntime).toContain('{workError&&<Alert tone="amber">{workError}</Alert>}');
});
