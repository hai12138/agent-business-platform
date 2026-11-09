import { Tabs } from './components';
import { navigationArea, resourceNavigationActive, type NavigationChild, type NavigationTab } from './navigation';
import { navigate, useLocation } from './router';

/** Area-level destinations from navigation.ts; hidden routes render level-1 tabs with no active tab. */
export function AreaTabs() {
  const location = useLocation();
  const area = navigationArea(location);
  if (!area) return null;
  const hit = (path: string) => resourceNavigationActive(path, location);
  let child: NavigationChild | undefined, sub: NavigationTab | undefined, score = 0;
  for (const candidate of area.children) {
    const own = hit(candidate.path) ? candidate.path.length : 0;
    let bestSub: NavigationTab | undefined, bestSubLength = 0;
    for (const entry of candidate.sub ?? []) {
      if (hit(entry.path) && entry.path.length > bestSubLength) { bestSub = entry; bestSubLength = entry.path.length; }
    }
    const candidateScore = Math.max(own, bestSubLength);
    if (candidateScore > score) { score = candidateScore; child = candidate; sub = bestSub; }
  }
  const level1 = area.areaTabs !== false && area.children.length >= 2
    ? <Tabs tabs={area.children.map(item => ({ id: item.path, label: item.label }))} value={child?.path ?? ''} onChange={navigate} revealSelection />
    : null;
  const level2 = child?.sub
    ? <div className="area-tabs-sub"><Tabs tabs={child.sub.map(item => ({ id: item.path, label: item.label }))} value={sub?.path ?? ''} onChange={navigate} revealSelection /></div>
    : null;
  if (!level1 && !level2) return null;
  return <div className="area-tabs">{level1}{level2}</div>;
}
