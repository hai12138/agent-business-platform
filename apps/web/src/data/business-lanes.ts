import { readBpmnProcess, rankBpmnNodes, type BpmnNode } from './bpmn-layout';
import type { Blueprint, BlueprintGraph, BusinessNode, NodeAssignee } from './business-workspace';
import type { DirectoryData } from './organization-tree';

type Box = BlueprintGraph['nodes'][number];
type Point = [number, number];
type Placed = Box & { lane: number; col: number; cx: number; cy: number };
const LEFT = 8, RIGHT = 98, PENDING = 'pending', PLATFORM = 'platform';
const HUMAN_TYPES = new Set(['userTask', 'manualTask']);
const open = (a: number, b: number, low: number, high: number) => Math.max(Math.min(a, b), low) < Math.min(Math.max(a, b), high) - 1e-9;

/**
 * Display-only handler swimlanes over the saved BPMN and the Business node assignments. Lanes follow
 * a bound role (older versions) or else the assigned people / departments / department leaders;
 * human steps without either are kept apart from platform-executed steps. Flow names
 * are shown verbatim and never interpreted; only BPMN structure (back edges, boundary events) styles a
 * connector. Role, person and unit IDs never enter the projection. Unreadable or empty processes return undefined.
 */
export function projectRoleLanes(xml: string, blueprintNodes: readonly BusinessNode[], roleName: (roleId: string) => string | undefined, names?: LaneNames): BlueprintGraph | undefined {
  const process = readBpmnProcess(xml);
  if (!process || !process.nodes.length) return undefined;
  const { nodes } = process, ids = new Set(nodes.map(node => node.id));
  const flows = process.flows.filter(flow => ids.has(flow.source) && ids.has(flow.target));
  const { rank, discovered, forward, hostOf } = rankBpmnNodes(nodes, flows);
  const anchor = (id: string) => hostOf.get(id) ?? id, business = new Map(blueprintNodes.map(node => [node.id, node]));
  const taskLike = (node: BpmnNode) => !node.type.endsWith('Event') && !node.type.endsWith('Gateway');

  const laneKey = new Map<string, string>(), handlerLabel = new Map<string, string>();
  const handler = (bound: BusinessNode) => {
    if (bound.roleRef && bound.roleConfirmed !== false) return 'role:' + bound.roleRef;
    const who = bound.assignee && assigneeLane(bound.assignee, names);
    if (who) { const key = 'who:' + who.key; if (!handlerLabel.has(key)) handlerLabel.set(key, who.label); return key; }
    return bound.kind === 'human' ? PENDING : PLATFORM;
  };
  for (const node of nodes) {
    if (hostOf.has(node.id) || !taskLike(node)) continue;
    const bound = business.get(node.id);
    laneKey.set(node.id, bound ? handler(bound) : HUMAN_TYPES.has(node.type) ? PENDING : PLATFORM);
  }
  // Events and gateways join the lane of the step they follow, or of the step they lead to.
  const unresolved = discovered.filter(id => !laneKey.has(id));
  const adopt = (direction: 'source' | 'target') => {
    let changed = false;
    for (const id of unresolved) {
      if (laneKey.has(id)) continue;
      const neighbour = flows.filter(flow => anchor(direction === 'source' ? flow.target : flow.source) === id).map(flow => laneKey.get(anchor(flow[direction]))).find(Boolean);
      if (neighbour) { laneKey.set(id, neighbour); changed = true; }
    }
    return changed;
  };
  while (adopt('source') || adopt('target'));
  for (const id of unresolved) if (!laneKey.has(id)) laneKey.set(id, PLATFORM);

  const roleKeys = [...new Set(discovered.map(id => laneKey.get(id) as string).filter(key => key.startsWith('role:') || key.startsWith('who:')))];
  const keys = [...roleKeys, ...[PENDING, PLATFORM].filter(key => discovered.some(id => laneKey.get(id) === key))];
  const laneIndex = new Map(keys.map((key, index) => [key, index]));
  const laneHeight = 100 / keys.length;
  const lanes = keys.map((key, index) => ({ id: 'lane-' + index, label: key === PENDING ? '待确认处理人' : key === PLATFORM ? '平台' : handlerLabel.get(key) ?? roleName(key.slice(5)) ?? '已绑定角色', top: index * laneHeight, height: laneHeight }));
  const laneOf = (id: string) => laneIndex.get(laneKey.get(anchor(id)) as string) as number;

  // Work inside one lane moves right; a hand-off keeps its column unless a crossed lane already uses it.
  const column = new Map<string, number>(), taken = new Set<string>();
  const predecessors = (id: string) => discovered.filter(parent => forward.get(parent)?.includes(id));
  for (const id of [...discovered].sort((a, b) => (rank.get(a) as number) - (rank.get(b) as number) || discovered.indexOf(a) - discovered.indexOf(b))) {
    const lane = laneOf(id), parents = predecessors(id).filter(parent => column.has(parent));
    let col = Math.max(0, ...parents.map(parent => (column.get(parent) as number) + (laneOf(parent) === lane ? 1 : 0)));
    const blocked = (value: number) => taken.has(lane + ':' + value) || parents.some(parent => { const from = laneOf(parent); for (let between = Math.min(from, lane) + 1; between < Math.max(from, lane); between++) if (taken.has(between + ':' + value)) return true; return false; });
    while (blocked(col)) col++;
    column.set(id, col); taken.add(lane + ':' + col);
  }
  const columnWidth = (RIGHT - LEFT) / (Math.max(...column.values()) + 1), height = Math.min(laneHeight * .42, 14);
  const columnCenter = (col: number) => LEFT + (col + .5) * columnWidth, laneCenter = (lane: number) => (lane + .5) * laneHeight;

  const placed = new Map<string, Placed>();
  const kindOf = (node: BpmnNode): Pick<Box, 'kind' | 'tone' | 'label' | 'nodeId'> => {
    if (hostOf.has(node.id)) return { kind: 'terminal', tone: node.definition === 'error' ? 'red' : 'amber', label: node.name ?? (node.definition === 'timer' ? '定时器' : node.definition === 'error' ? '异常' : '事件') };
    if (node.type === 'startEvent' || node.type === 'endEvent') return { kind: 'terminal', tone: 'green', label: node.name ?? (node.type === 'startEvent' ? '开始' : '完成') };
    if (node.type.endsWith('Event')) return { kind: 'terminal', tone: 'amber', label: node.name ?? '事件' };
    if (node.type.endsWith('Gateway')) return { kind: 'condition', tone: 'amber', label: node.name ?? '条件判断' };
    const bound = business.get(node.id);
    return { kind: 'task', tone: bound?.kind === 'query' ? 'purple' : bound?.kind === 'reminder' ? 'amber' : 'blue', label: bound?.name ?? node.name ?? '业务步骤', nodeId: bound?.id };
  };
  for (const node of nodes) {
    if (hostOf.has(node.id)) continue;
    const look = kindOf(node), lane = laneOf(node.id), col = column.get(node.id) as number, cx = columnCenter(col), cy = laneCenter(lane);
    const w = columnWidth * (look.kind === 'task' ? .8 : look.kind === 'condition' ? .72 : .45);
    placed.set(node.id, { id: node.id, ...look, x: cx - w / 2, y: cy - height / 2, w, h: height, lane, col, cx, cy });
  }
  for (const node of nodes) {
    const host = placed.get(hostOf.get(node.id) as string);
    if (!host) continue;
    const w = host.w * .2, h = height * .34, cx = host.x + host.w * .8, cy = host.y + host.h;
    placed.set(node.id, { id: node.id, ...kindOf(node), x: cx - w / 2, y: cy - h / 2, w, h, lane: host.lane, col: host.col, cx, cy });
  }

  const boxes = [...placed.values()];
  const clear = (points: Point[], ends: string[]) => boxes.every(box => ends.includes(box.id) || points.slice(1).every(([x, y], index) => {
    const [px, py] = points[index];
    return py === y ? !(y > box.y && y < box.y + box.h && open(px, x, box.x, box.x + box.w)) : !(x > box.x && x < box.x + box.w && open(py, y, box.y, box.y + box.h));
  }));
  const nodeBottom = (lane: number) => laneCenter(lane) + height / 2, nodeTop = (lane: number) => laneCenter(lane) - height / 2;
  const lowerGutter = (lane: number) => nodeBottom(lane) + ((lane + 1) * laneHeight - nodeBottom(lane)) / 2, upperGutter = (lane: number) => lane * laneHeight + (nodeTop(lane) - lane * laneHeight) / 2;
  const route = (source: Placed, target: Placed, fromBoundary: boolean): Point[] => {
    const down = target.cy > source.cy, ends = [source.id, target.id], candidates: Point[][] = [];
    const exit = fromBoundary || down || target.lane === source.lane ? source.y + source.h : source.y, entry = down ? target.y : target.y + target.h;
    if (!fromBoundary) {
      if (source.cy === target.cy && target.x > source.x + source.w) candidates.push([[source.x + source.w, source.cy], [target.x, target.cy]]);
      if (source.cx === target.cx && source.lane !== target.lane) candidates.push([[source.cx, exit], [target.cx, entry]]);
      if (source.cy !== target.cy && target.cx > source.x + source.w) candidates.push([[source.x + source.w, source.cy], [target.cx, source.cy], [target.cx, entry]]);
    }
    if (source.cy !== target.cy && target.x > source.cx && (!fromBoundary || down)) candidates.push([[source.cx, exit], [source.cx, target.cy], [target.x, target.cy]]);
    const direct = candidates.find(points => clear(points, ends));
    if (direct) return direct;
    // Fallback through the empty strip of the source lane and the gap before the target column.
    const gutter = exit === source.y ? upperGutter(source.lane) : lowerGutter(source.lane), channel = LEFT + target.col * columnWidth;
    return simplify([[source.cx, exit], [source.cx, gutter], [channel, gutter], [channel, target.cy], [target.x, target.cy]]);
  };

  const edges: BlueprintGraph['edges'] = flows.map(flow => {
    const source = placed.get(flow.source) as Placed, target = placed.get(flow.target) as Placed, boundary = nodes.find(node => node.id === flow.source && hostOf.has(node.id));
    const points = route(source, target, !!boundary), back = !forward.get(anchor(flow.source))?.includes(anchor(flow.target));
    const edge: BlueprintGraph['edges'][number] = { id: flow.id, points };
    if (flow.name) { edge.label = flow.name; edge.labelAt = labelAnchor(points, source.kind === 'condition', height / 2 + 2.6); }
    if (boundary?.definition === 'error') edge.tone = 'red'; else if (boundary?.definition === 'timer') edge.tone = 'amber';
    if (boundary || back) edge.dashed = true;
    return edge;
  });
  return { lanes, nodes: nodes.map(node => { const { id, nodeId, label, kind, tone, x, y, w, h } = placed.get(node.id) as Placed; return { id, ...(nodeId ? { nodeId } : {}), label, kind, tone, x, y, w, h }; }), edges };
}

const unique = <T,>(values: T[]) => [...new Set(values)];

/** Display names for people and departments; absent until the directory is read. */
export interface LaneNames { person: (id: string) => string | undefined; unit: (id: string) => string | undefined }
/** Directory people without a profile name fall back to their account, then to an account label read separately. */
export function laneNamesOf(directory: DirectoryData, usernames: ReadonlyMap<string, string> = new Map()): LaneNames {
  const named = (row: DirectoryData['people'][number]) => row.hasName !== false ? row.name : row.account || usernames.get(row.id);
  const people = new Map<string, string>([...usernames]);
  for (const row of directory.people) { const name = named(row); if (name) people.set(row.id, row.status === 'enabled' ? name : name + (row.status === 'deleted' ? '（已删除）' : '（已停用）')); }
  const units = new Map(directory.units.map(row => [row.id, row.status === 'archived' ? row.name + '（已归档）' : row.name]));
  return { person: id => people.get(id), unit: id => units.get(id) };
}
/** Every person a node assignment names, in first-use order. */
export const lanePeople = (blueprint: Blueprint | undefined) => unique((blueprint?.nodes ?? []).flatMap(node => node.assignee ? [...node.assignee.userIds, ...node.assignee.subjects.flatMap(subject => subject.kind === 'person' ? subject.user_ids : [])] : []));
/** Only named people and departments need the directory; leader rules and the applicant do not. */
export const needsLaneNames = (blueprint: Blueprint | undefined) => !!blueprint?.nodes.some(node => node.assignee && (node.assignee.userIds.length || node.assignee.subjects.some(subject => subject.kind !== 'unit_leader')));

const LISTED = 3;
const listed = (labels: string[], unit: string) => labels.length > LISTED ? labels.slice(0, LISTED).join('、') + ' 等 ' + labels.length + ' ' + unit : labels.join('、');

/**
 * One lane per distinct assignment: the key ignores declaration order, the label keeps it. Unknown
 * people or departments are named generically, never by identifier.
 */
export function assigneeLane(assignee: NodeAssignee, names?: LaneNames): { key: string; label: string } | undefined {
  const persons = unique([...assignee.userIds, ...assignee.subjects.flatMap(subject => subject.kind === 'person' ? subject.user_ids : [])]);
  const units = unique(assignee.subjects.flatMap(subject => subject.kind === 'org_unit' ? subject.unit_ids.map(id => id + (subject.include_descendants ? '+' : '')) : []));
  const leaders = unique(assignee.subjects.flatMap(subject => subject.kind === 'unit_leader' ? [subject.of + ':' + subject.levels] : []));
  const key = [assignee.applicant ? 'applicant' : '', persons.length ? 'person:' + [...persons].sort().join(',') : '', units.length ? 'unit:' + [...units].sort().join(',') : '', leaders.length ? 'leader:' + [...leaders].sort().join(',') : ''].filter(Boolean).join('|');
  if (!key) return undefined;
  const label = [
    assignee.applicant ? '发起人' : '',
    persons.length ? names ? listed(persons.map(id => names.person(id) ?? '未知人员'), '人') : '指定人员 ' + persons.length + ' 人' : '',
    units.length ? names ? listed(units.map(value => { const descendants = value.endsWith('+'), id = descendants ? value.slice(0, -1) : value; return (names.unit(id) ?? '未知部门') + (descendants ? '（含下级）' : ''); }), '个部门') : '指定部门 ' + units.length + ' 个' : '',
    ...leaders.map(value => { const [of, levels] = value.split(':'); return (of === 'applicant' ? '发起人' : '上一节点处理人') + '所在部门' + (Number(levels) > 0 ? '上 ' + levels + ' 级' : '') + '负责人'; }),
  ].filter(Boolean).join(' · ');
  return { key, label };
}

/** The handler shown for one node: its bound role on older versions, else its assignment. */
export function nodeHandlerLabel(node: BusinessNode, roleName: (roleId: string) => string | undefined, names?: LaneNames): string | undefined {
  if (node.roleRef && node.roleConfirmed !== false) return roleName(node.roleRef) ?? '已绑定角色';
  return node.assignee ? assigneeLane(node.assignee, names)?.label : undefined;
}

function simplify(points: Point[]): Point[] {
  const unique = points.filter((point, index) => !index || point[0] !== points[index - 1][0] || point[1] !== points[index - 1][1]);
  return unique.filter((point, index) => index === 0 || index === unique.length - 1 || !((unique[index - 1][0] === point[0] && point[0] === unique[index + 1][0]) || (unique[index - 1][1] === point[1] && point[1] === unique[index + 1][1])));
}

/**
 * The label box grows right and down from its anchor, so it is placed beside a segment rather than on
 * it: above a horizontal run, right of a vertical one. Condition labels stay next to their gateway.
 */
function labelAnchor(points: Point[], fromCondition: boolean, clearance: number): Point {
  let best = 1, length = -1;
  for (let index = 1; index < points.length; index++) { const value = Math.abs(points[index][0] - points[index - 1][0]) + Math.abs(points[index][1] - points[index - 1][1]); if (value > length) { length = value; best = index; } }
  if (fromCondition) best = 1;
  const [[px, py], [x, y]] = [points[best - 1], points[best]];
  // A short run between neighbouring boxes cannot hold its label, which then sits above both boxes.
  if (py === y && Math.abs(x - px) < 8) return [Math.min(px, x) - 2, y - clearance];
  return py === y ? [Math.min(px, x) + Math.abs(x - px) * (fromCondition ? .15 : .55), y - 3.4] : [x + .6, Math.min(py, y) + Math.abs(y - py) * (fromCondition ? .2 : .4)];
}
