import type { ReactNode } from 'react';

export interface OrgTreeRowView {
  key: string; kind: 'organization' | 'unit' | 'group' | 'person'; label: string; code?: string; subtitle?: string; depth: number;
  hasChildren: boolean; expanded: boolean; selected?: boolean; muted?: boolean; tag?: string; count?: number;
  check?: { state: 'checked' | 'unchecked' | 'indeterminate'; disabled?: boolean; label: string; onChange: (next: boolean) => void };
}

function Chevron({ row, onToggle }: { row: OrgTreeRowView; onToggle: (key: string) => void }) {
  return row.hasChildren
    ? <button type="button" className={'org-tree-toggle' + (row.expanded ? ' open' : '')} aria-expanded={row.expanded} aria-label={(row.expanded ? '折叠 ' : '展开 ') + row.label} onClick={() => onToggle(row.key)}>
      <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M4 2.5 8 6l-4 3.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" /></svg></button>
    : <span className="org-tree-toggle" aria-hidden="true" />;
}
export function BuildingIcon() {
  return <svg className="org-tree-icon" width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 14V3.5L9 2v12M9 6l4 1v7M2 14h12M5 5.5h2M5 8h2M5 10.5h2" fill="none" stroke="currentColor" strokeWidth="1.3" strokeLinecap="round" strokeLinejoin="round" /></svg>;
}

/** Hook-free tree renderer shared by the organization page and the role-assignment picker. */
export function OrgTree({ rows, label, onToggle, onSelect, empty }: { rows: OrgTreeRowView[]; label: string; onToggle: (key: string) => void; onSelect?: (key: string) => void; empty?: ReactNode }) {
  return <div className="organization-tree org-tree" role="tree" aria-label={label}>
    {rows.map(row => <div key={row.key} role="treeitem" aria-expanded={row.hasChildren ? row.expanded : undefined} aria-selected={onSelect ? !!row.selected : undefined}
      className={'org-tree-row org-tree-' + row.kind + (row.selected ? ' selected' : '') + (row.muted ? ' muted-node' : '')}>
      {Array.from({ length: Math.max(0, row.depth) }, (_, level) => <span key={level} className="org-tree-guide" aria-hidden="true" />)}
      <Chevron row={row} onToggle={onToggle} />
      {row.check && <input type="checkbox" className="org-tree-check" aria-label={row.check.label} checked={row.check.state === 'checked'} disabled={row.check.disabled}
        ref={element => { if (element) element.indeterminate = row.check?.state === 'indeterminate'; }} onChange={event => row.check?.onChange(event.target.checked)} />}
      {row.kind === 'organization' && <BuildingIcon />}
      {onSelect
        ? <button type="button" className="org-tree-label" aria-pressed={!!row.selected} onClick={() => onSelect(row.key)}><span className="org-tree-name">{row.label}</span>{row.code && <small className="org-tree-code">{row.code}</small>}{row.subtitle && <small className="org-tree-code org-tree-subtitle" title={row.subtitle}>{row.subtitle}</small>}</button>
        : <span className="org-tree-label"><span className="org-tree-name">{row.label}</span>{row.code && <small className="org-tree-code">{row.code}</small>}{row.subtitle && <small className="org-tree-code org-tree-subtitle" title={row.subtitle}>{row.subtitle}</small>}</span>}
      {row.tag && <span className="org-tree-tag">{row.tag}</span>}
      {row.count !== undefined && <span className="org-tree-count" title="含下级的成员数">{row.count}</span>}
    </div>)}
    {rows.length === 0 && empty}
  </div>;
}
