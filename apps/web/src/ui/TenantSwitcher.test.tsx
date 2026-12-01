import { renderToStaticMarkup } from 'react-dom/server';
import { afterEach, expect, it } from 'vitest';
import { tenantSelection } from '../data/tenant-selection';
import { TenantSwitcher } from './TenantSwitcher';
import { useTenantColumn } from './use-tenant-column';

const A = { id: 'aaaaaaaa-0000-4000-8000-000000000001', name: '甲公司' };
const B = { id: 'bbbbbbbb-0000-4000-8000-000000000002', name: '乙公司' };
afterEach(() => tenantSelection.clear());

it('renders the switcher for admins and multi-tenant people only', () => {
  const admin = { subject_id: 'a', all_tenants: true, tenants: [A, B] };
  const html = renderToStaticMarkup(<TenantSwitcher session={admin} />);
  expect(html).toContain('租户');
  expect(html).toContain('全部租户');
  expect(html).toContain('甲公司');
  expect(renderToStaticMarkup(<TenantSwitcher session={{ subject_id: 'm', tenants: [A, B] }} />)).toContain('乙公司');
  expect(renderToStaticMarkup(<TenantSwitcher session={{ subject_id: 'o', tenants: [A] }} />)).toBe('');
  expect(renderToStaticMarkup(<TenantSwitcher />)).toBe('');
});

function Probe() {
  const columns = useTenantColumn('business', [{ id: 'x' }], row => row.id, async () => ({ items: [] }));
  return <p>{columns.map(column => column.title).join(',')}</p>;
}

it('shows the owning-tenant column only when the switcher applies', () => {
  tenantSelection.sync({ subject_id: 'o', tenants: [A] });
  expect(renderToStaticMarkup(<Probe />)).toBe('<p></p>');
  tenantSelection.sync({ subject_id: 'a', all_tenants: true, tenants: [A, B] });
  expect(renderToStaticMarkup(<Probe />)).toBe('<p>所属租户</p>');
});
