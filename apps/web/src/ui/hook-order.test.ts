import ts from 'typescript';
import { expect, it } from 'vitest';

/** Without a DOM library a loading -> loaded render cannot run, so the hook-order rule is checked on the source:
 *  useTenantColumn must be a top-level statement of its component, before any early return. */
export function hookOrderViolations(source: string, hook = 'useTenantColumn'): string[] {
  const file = ts.createSourceFile('x.tsx', source, ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
  const problems: string[] = [];
  const isFunction = (node: ts.Node): node is ts.FunctionLikeDeclaration => ts.isFunctionDeclaration(node) || ts.isArrowFunction(node) || ts.isFunctionExpression(node);
  const containsReturn = (node: ts.Node): boolean => {
    if (ts.isReturnStatement(node)) return true;
    if (isFunction(node)) return false;
    return ts.forEachChild(node, child => containsReturn(child) || undefined) === true;
  };
  const visit = (node: ts.Node) => {
    if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === hook) {
      let owner: ts.Node | undefined = node.parent;
      while (owner && !(isFunction(owner) && owner.body && ts.isBlock(owner.body))) owner = owner.parent;
      const body = (owner as ts.FunctionLikeDeclaration | undefined)?.body;
      if (!body || !ts.isBlock(body)) { problems.push('hook call outside a function body'); }
      else {
        const index = body.statements.findIndex(statement => statement.pos <= node.pos && node.end <= statement.end);
        if (index < 0) problems.push('hook call is not a top-level statement');
        const call = body.statements[index];
        if (call && !(ts.isVariableStatement(call) || ts.isExpressionStatement(call))) problems.push('hook call is nested in a conditional or loop');
        for (const earlier of body.statements.slice(0, Math.max(index, 0))) if (containsReturn(earlier)) problems.push('hook call follows an early return');
      }
    }
    ts.forEachChild(node, visit);
  };
  visit(file);
  return problems;
}

const components = import.meta.glob(['../features/*.tsx', '../ui/*.tsx'], { query: '?raw', import: 'default', eager: true }) as Record<string, string>;

it('flags the early-return shape that white-screened the Agent centre', () => {
  const broken = 'function Agents(){ const [loading]=useState(true); if(loading) return <p/>; const cols=useTenantColumn("agent",[],r=>r.id); return <p>{cols.length}</p>; }';
  expect(hookOrderViolations(broken)).toContain('hook call follows an early return');
  expect(hookOrderViolations('function Agents(){ const cols=useTenantColumn("agent",[],r=>r.id); if(cols) return <p/>; return <i/>; }')).toEqual([]);
  expect(hookOrderViolations('function A(){ if(x){ const c=useTenantColumn("a",[],r=>r); } return <i/>; }').length).toBeGreaterThan(0);
});

it('the current RealAgents.tsx calls the hook before its loading early return', () => {
  const current = components['../features/RealAgents.tsx'];
  expect(current).toContain('useTenantColumn(');
  expect(hookOrderViolations(current)).toEqual([]);
  // The shape that was shipped in a3a692b6~1: the hook after `if (loading) return <Skeleton/>`.
  expect(hookOrderViolations(current.replace(/\n\s*const tenantColumns = useTenantColumn[^\n]*/, '').replace(/(\n\s*)return <div className="formal-workspace">/, '$1const tenantColumns = useTenantColumn(\'agent\', rows, row => row.id);$1return <div className="formal-workspace">'))).toContain('hook call follows an early return');
});

it('every component using useTenantColumn calls it before any early return', () => {
  const users = Object.entries(components).filter(([path, text]) => text.includes('useTenantColumn(') && !path.endsWith('use-tenant-column.tsx'));
  expect(users.length).toBeGreaterThanOrEqual(6);
  for (const [path, text] of users) expect(hookOrderViolations(text), path).toEqual([]);
});
