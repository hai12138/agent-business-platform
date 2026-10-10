import { describe, expect, it, vi } from 'vitest';
import { MemoryAccessToken } from './access';
import { DataError, HttpResponseError } from './contracts';
import { HttpRepository } from './http';
import {
  normalizeHumanProfile, normalizeOrganizationMetadata, normalizeUnitMetadata, SecurityMetadataClient,
  type HumanProfile, type HumanProfileSnapshot, type OrganizationMetadata, type OrganizationUnitMetadata,
} from './security-metadata';

const id = 'b4000000-0000-4000-8000-000000000001';
const organizationId = 'b4000000-0000-4000-8000-000000000002';
const other = 'b4000000-0000-4000-8000-000000000003';
const time = '2026-10-10T12:00:00.123456+00:00';
const profile: HumanProfile = { name: 'Synthetic Human', username: 'CaseSensitiveAlias', phone: '+15550101234', email: 'synthetic@example.invalid' };
const profileState = (revision = 1): HumanProfileSnapshot => ({ platform_user_id: id, revision, profile: { ...profile }, updated_at: time });
const absent: HumanProfileSnapshot = { platform_user_id: id, revision: 0, profile: null, updated_at: null };
const organization = (revision = 1): OrganizationMetadata => ({ id: organizationId, name: 'Synthetic Organization', code: 'SYNTH', status: 'enabled', created_at: time, updated_at: time, revision });
const unit = (revision = 1): OrganizationUnitMetadata => ({ ...organization(revision), id, organization_id: organizationId, parent_id: null, sort_order: 12 });
function deferred<T>() { let resolve!: (value: T) => void; const promise = new Promise<T>(done => { resolve = done; }); return { promise, resolve }; }
function setup(value: unknown) {
  let now = 0;
  const token = new MemoryAccessToken(() => now); token.accept('synthetic-only', 60);
  const fetcher = vi.fn<typeof fetch>().mockImplementation(async () => Response.json(value));
  const http = new HttpRepository('/synthetic', fetcher, token), client = new SecurityMetadataClient(http, token);
  const recheck = vi.spyOn(token, 'recheck');
  return { client, token, fetcher, recheck, expire: () => { now = 61000; } };
}
function body(f: ReturnType<typeof setup>, index = 0): unknown { return JSON.parse(String(f.fetcher.mock.calls[index][1]?.body)); }

describe('explicit profile and metadata normalization', () => {
  it('normalizes only approved whitespace and preserves exact alias case and Unicode form', () => {
    const source = { name: '  Synthetic Human ', username: '\tCaseSensitiveAlias\u0085', phone: ' +15550101234 ', email: ' synthetic@example.invalid ' };
    expect(normalizeHumanProfile(source)).toEqual(profile);
    expect(source.name).toBe('  Synthetic Human ');
    expect(normalizeHumanProfile({ ...profile, username: 'Alias' }).username).not.toBe(normalizeHumanProfile({ ...profile, username: 'alias' }).username);
    expect(normalizeHumanProfile({ ...profile, username: 'e\u0301' }).username).toBe('e\u0301');
    expect(normalizeHumanProfile({ ...profile, username: '\ufeffAlias' }).username).toBe('\ufeffAlias');
    expect(normalizeHumanProfile({ ...profile, name: '😀'.repeat(128), email: null }).name).toHaveLength(256);
  });

  it.each([
    ['blank name', { name: '  ' }], ['blank alias', { username: '' }],
    ['oversized name', { name: 'x'.repeat(129) }], ['oversized alias', { username: 'x'.repeat(129) }],
    ['NUL in name', { name: 'a\0b' }], ['interior control in alias', { username: 'a\nb' }],
    ['DEL in name', { name: 'a\u007fb' }], ['DEL in alias', { username: 'a\u007fb' }],
    ['missing phone', { phone: '' }], ['short phone', { phone: '123456' }],
    ['long phone', { phone: '1'.repeat(16) }], ['formatted phone', { phone: '+1 5550101234' }],
    ['Unicode phone', { phone: '１２３４５６７' }], ['interior plus', { phone: '123+4567' }],
    ['blank email', { email: '' }], ['whitespace email', { email: '  ' }],
    ['missing domain dot', { email: 'test@localhost' }], ['multiple at', { email: 'a@b@c.invalid' }],
    ['empty domain label', { email: 'a@b..invalid' }], ['email whitespace', { email: 'a b@c.invalid' }],
    ['NUL in email', { email: 'a\0b@example.invalid' }], ['DEL in email', { email: 'a\u007fb@example.invalid' }],
    ['oversized email', { email: 'a'.repeat(243) + '@example.invalid' }], ['missing null email', { email: undefined }],
    ['unexpected security field', { roles: [] }],
  ])('rejects %s without inventing identity or profile defaults', (_title, change) => {
    expect(() => normalizeHumanProfile({ ...profile, ...change } as HumanProfile)).toThrow(DataError);
  });

  it('normalizes bounded organization fields and keeps status and parent outside metadata inputs', () => {
    expect(normalizeOrganizationMetadata({ name: ' Org ', code: ' CODE ' })).toEqual({ name: 'Org', code: 'CODE' });
    expect(normalizeUnitMetadata({ name: ' Unit ', code: ' UNIT ', sort_order: -(2 ** 31) })).toEqual({ name: 'Unit', code: 'UNIT', sort_order: -(2 ** 31) });
    expect(normalizeUnitMetadata({ name: 'Unit', code: 'UNIT', sort_order: 2 ** 31 - 1 }).sort_order).toBe(2 ** 31 - 1);
    expect(() => normalizeOrganizationMetadata({ name: 'Org', code: 'CODE', status: 'enabled' } as never)).toThrow();
    expect(() => normalizeUnitMetadata({ name: 'Unit', code: 'UNIT', sort_order: 0, parent_id: null } as never)).toThrow();
    expect(() => normalizeOrganizationMetadata({ name: 'Org', code: 'x'.repeat(129) })).toThrow();
    expect(() => normalizeOrganizationMetadata({ name: 'Org', code: 'CO\u007fDE' })).toThrow();
  });
  it.each([2 ** 31, -(2 ** 31) - 1, 1.5, NaN, Infinity, '1', true])('rejects non-INT32 sort order %s', sort_order => {
    expect(() => normalizeUnitMetadata({ name: 'Unit', code: 'UNIT', sort_order } as never)).toThrow();
  });
});

describe('closed current revision reads', () => {
  it('returns absent profiles explicitly without creating default contact fields', async () => {
    const f = setup(absent); expect(await f.client.profile(id)).toEqual(absent);
    expect(f.fetcher).toHaveBeenCalledExactlyOnceWith('/synthetic/v1/platform-users/' + id + '/profile', expect.objectContaining({ method: 'GET', credentials: 'omit', headers: expect.objectContaining({ Authorization: 'Bearer synthetic-only' }) }));
    expect(f.recheck).not.toHaveBeenCalled();
  });
  it('reads present profiles and stored Organization/Unit metadata with exact targets and revisions', async () => {
    const f = setup(profileState(1)); expect(await f.client.profile(id)).toEqual(profileState(1));
    f.fetcher.mockResolvedValueOnce(Response.json({ ...organization(), status: 'archived' }));
    expect(await f.client.organization(organizationId)).toEqual({ ...organization(), status: 'archived' });
    f.fetcher.mockResolvedValueOnce(Response.json(unit())); expect(await f.client.unit(id, organizationId)).toEqual(unit());
    expect(f.fetcher.mock.calls.map(call => call[0])).toEqual([
      '/synthetic/v1/platform-users/' + id + '/profile', '/synthetic/v1/organizations/' + organizationId + '/metadata',
      '/synthetic/v1/organization-units/' + id + '/metadata',
    ]);
    expect(f.recheck).not.toHaveBeenCalled();
  });
  it.each([
    { ...absent, revision: 1 }, { ...absent, updated_at: time }, { ...profileState(), revision: 0 },
    { ...profileState(), revision: 1_000_000_001 }, { ...profileState(), revision: 1.5 },
    { ...profileState(), updated_at: null }, { ...profileState(), updated_at: '2026' },
    { ...profileState(), platform_user_id: other }, { ...profileState(), profile: { ...profile, name: ' not canonical ' } },
    { ...profileState(), profile: { ...profile, email: '' } }, { ...profileState(), profile: { ...profile, roles: [] } },
    { ...profileState(), private_claims: 'must not surface' },
  ])('rejects malformed profile state %j without rendering private values', async value => {
    const f = setup(value); await expect(f.client.profile(id)).rejects.toMatchObject({ code: 'validation' }); expect(f.recheck).not.toHaveBeenCalled();
  });
  it.each([
    { ...organization(), id }, { ...organization(), revision: 0 }, { ...organization(), revision: undefined },
    { ...organization(), revision: 1_000_000_001 }, { ...organization(), status: 'active' },
    { ...organization(), status: ['enabled'] }, { ...organization(), created_at: 'not a time' },
    { ...organization(), private_data: 'must not surface' },
  ])('rejects malformed Organization metadata %j', async value => {
    await expect(setup(value).client.organization(organizationId)).rejects.toMatchObject({ code: 'validation' });
  });
  it.each([
    { ...unit(), id: other }, { ...unit(), organization_id: other }, { ...unit(), parent_id: id },
    { ...unit(), sort_order: 2 ** 31 }, { ...unit(), sort_order: true }, { ...unit(), revision: 0 },
  ])('rejects malformed Unit or wrong organization %j', async value => {
    await expect(setup(value).client.unit(id, organizationId)).rejects.toMatchObject({ code: 'validation' });
  });
  it('accepts maximum stored revision without guessing a writable successor', async () => {
    const f = setup(profileState(1_000_000_000)); expect((await f.client.profile(id)).revision).toBe(1_000_000_000);
    await expect(f.client.saveProfile(id, 1_000_000_000, profile)).rejects.toMatchObject({ code: 'validation' }); expect(f.fetcher).toHaveBeenCalledTimes(1);
  });
});

describe('single versioned writes and verified receipts', () => {
  it('writes only closed profile fields and expected revision, preserving absent email as explicit null', async () => {
    const f = setup({ ...profileState(1), profile: { ...profile, email: null } });
    const result = await f.client.saveProfile(id, 0, { ...profile, name: ' Synthetic Human ', email: null });
    expect(result.revision).toBe(1);
    expect(body(f)).toEqual({ expected_revision: 0, profile: { ...profile, email: null } });
    expect(f.fetcher).toHaveBeenCalledExactlyOnceWith('/synthetic/v1/platform-users/' + id + '/profile', expect.objectContaining({ method: 'PUT' }));
    expect(f.recheck).toHaveBeenCalledTimes(1);
  });
  it('writes only metadata fields and preserves revision and target checks independently of lifecycle/parent', async () => {
    const f = setup(organization(4)); await f.client.saveOrganization(organizationId, 3, { name: ' Synthetic Organization ', code: ' SYNTH ' });
    expect(body(f)).toEqual({ expected_revision: 3, name: 'Synthetic Organization', code: 'SYNTH' });
    f.fetcher.mockResolvedValueOnce(Response.json(unit(6)));
    await f.client.saveUnit(id, organizationId, 5, { name: 'Synthetic Organization', code: 'SYNTH', sort_order: 12 });
    expect(body(f, 1)).toEqual({ expected_revision: 5, name: 'Synthetic Organization', code: 'SYNTH', sort_order: 12 });
    expect(f.fetcher.mock.calls.map(call => call[0])).toEqual(['/synthetic/v1/organizations/' + organizationId + '/metadata', '/synthetic/v1/organization-units/' + id + '/metadata']);
    expect(f.recheck).toHaveBeenCalledTimes(2);
  });
  it('requires exact +1 even when the submitted fields are unchanged', async () => {
    const f = setup(profileState(7)); await expect(f.client.saveProfile(id, 7, profile)).rejects.toMatchObject({ code: 'validation' });
    expect(f.recheck).not.toHaveBeenCalled(); f.fetcher.mockResolvedValueOnce(Response.json(profileState(8)));
    await expect(f.client.saveProfile(id, 7, profile)).resolves.toEqual(profileState(8)); expect(f.recheck).toHaveBeenCalledTimes(1);
  });
  it.each([-1, 0.5, 1_000_000_000, NaN, Infinity, true, '1'])('rejects invalid expected profile revision %s before HTTP', async revision => {
    const f = setup(profileState()); await expect(f.client.saveProfile(id, revision as number, profile)).rejects.toMatchObject({ code: 'validation' }); expect(f.fetcher).not.toHaveBeenCalled();
  });
  it('never invents revision 0 for existing Organization or Unit rows', async () => {
    const f = setup({});
    await expect(f.client.saveOrganization(organizationId, 0, { name: 'Org', code: 'CODE' })).rejects.toHaveProperty('code', 'validation');
    await expect(f.client.saveUnit(id, organizationId, 0, { name: 'Unit', code: 'UNIT', sort_order: 0 })).rejects.toHaveProperty('code', 'validation');
    expect(f.fetcher).not.toHaveBeenCalled();
  });
  it.each([
    { ...profileState(2), platform_user_id: other }, { ...profileState(2), revision: 1 }, { ...profileState(2), revision: 3 },
    { ...profileState(2), profile: { ...profile, username: 'different' } },
    { ...profileState(2), profile: { ...profile, phone: '+15550109999' } },
    { ...profileState(2), profile: { ...profile, email: null } }, absent,
  ])('never claims mismatched profile receipt %j as success', async receipt => {
    const f = setup(receipt); await expect(f.client.saveProfile(id, 1, profile)).rejects.toMatchObject({ code: 'validation' });
    expect(f.fetcher).toHaveBeenCalledTimes(1); expect(f.recheck).not.toHaveBeenCalled();
  });
  it.each([
    { ...organization(2), id: other }, { ...organization(2), revision: 1 }, { ...organization(2), revision: 3 },
    { ...organization(2), name: 'different' }, { ...organization(2), code: 'OTHER' },
  ])('never claims mismatched organization receipt %j as success', async receipt => {
    const f = setup(receipt); await expect(f.client.saveOrganization(organizationId, 1, { name: 'Synthetic Organization', code: 'SYNTH' })).rejects.toMatchObject({ code: 'validation' });
    expect(f.fetcher).toHaveBeenCalledTimes(1); expect(f.recheck).not.toHaveBeenCalled();
  });
  it.each([
    { ...unit(2), id: other }, { ...unit(2), organization_id: other }, { ...unit(2), revision: 3 },
    { ...unit(2), name: 'different' }, { ...unit(2), code: 'OTHER' }, { ...unit(2), sort_order: 11 },
  ])('never claims mismatched Unit receipt %j as success', async receipt => {
    const f = setup(receipt); await expect(f.client.saveUnit(id, organizationId, 1, { name: 'Synthetic Organization', code: 'SYNTH', sort_order: 12 })).rejects.toMatchObject({ code: 'validation' });
    expect(f.fetcher).toHaveBeenCalledTimes(1); expect(f.recheck).not.toHaveBeenCalled();
  });
  it('copies and freezes the submitted body before awaiting transport and blocks concurrent writes to the same target', async () => {
    const token = new MemoryAccessToken(); token.accept('synthetic-only', 60);
    const pending = deferred<unknown>(), request = vi.fn().mockReturnValue(pending.promise);
    const client = new SecurityMetadataClient({ request }, token), input = { ...profile };
    const save = client.saveProfile(id, 1, input); input.username = 'edited while pending';
    expect(request.mock.calls[0][2]).toEqual({ expected_revision: 1, profile });
    expect(Object.isFrozen(request.mock.calls[0][2])).toBe(true); expect(Object.isFrozen(request.mock.calls[0][2].profile)).toBe(true);
    await expect(client.saveProfile(id, 1, profile)).rejects.toMatchObject({ code: 'validation' }); expect(request).toHaveBeenCalledTimes(1);
    pending.resolve(profileState(2)); await expect(save).resolves.toEqual(profileState(2));
  });
});

describe('session and uncertain outcome boundaries', () => {
  it.each(['profile', 'organization', 'unit'])('rejects invalid target IDs for %s asynchronously without transport', async target => {
    const f = setup({});
    const pending = target === 'profile' ? f.client.profile('preview-id') : target === 'organization' ? f.client.organization('preview-id') : f.client.unit(id, 'preview-organization');
    await expect(pending).rejects.toMatchObject({ code: 'validation' }); expect(f.fetcher).not.toHaveBeenCalled();
  });
  it('blocks expired sessions before reads or writes', async () => {
    const f = setup(profileState()); f.expire();
    await expect(f.client.profile(id)).rejects.toMatchObject({ code: 'permission' });
    await expect(f.client.saveProfile(id, 0, profile)).rejects.toMatchObject({ code: 'permission' }); expect(f.fetcher).not.toHaveBeenCalled();
  });
  it.each(['profile read', 'organization read', 'unit read', 'profile write', 'organization write', 'unit write'])('discards a late %s receipt after identity replacement', async action => {
    const f = setup({}), pending = deferred<Response>(); f.fetcher.mockReturnValueOnce(pending.promise);
    const result = action === 'profile read' ? f.client.profile(id) : action === 'organization read' ? f.client.organization(organizationId) : action === 'unit read' ? f.client.unit(id, organizationId) : action === 'profile write' ? f.client.saveProfile(id, 1, profile) : action === 'organization write' ? f.client.saveOrganization(organizationId, 1, { name: 'Synthetic Organization', code: 'SYNTH' }) : f.client.saveUnit(id, organizationId, 1, { name: 'Synthetic Organization', code: 'SYNTH', sort_order: 12 });
    f.token.accept('replacement-synthetic', 60); pending.resolve(Response.json(action.startsWith('profile') ? profileState(2) : action.startsWith('organization') ? organization(2) : unit(2)));
    await expect(result).rejects.toMatchObject({ code: 'permission' }); expect(f.recheck).not.toHaveBeenCalled(); expect(f.token.read()).toBe('replacement-synthetic');
  });
  it.each(['read', 'write'])('discards %s receipts when the same token naturally expires', async mode => {
    const f = setup({}), pending = deferred<Response>(); f.fetcher.mockReturnValueOnce(pending.promise);
    const result = mode === 'read' ? f.client.profile(id) : f.client.saveProfile(id, 1, profile); f.expire(); pending.resolve(Response.json(profileState(2)));
    await expect(result).rejects.toMatchObject({ code: 'permission' }); expect(f.recheck).not.toHaveBeenCalled(); expect(f.fetcher).toHaveBeenCalledTimes(1);
  });
  it.each([400, 401, 403, 404, 409, 422, 500])('propagates HTTP %s without retry or automatic latest reads', async status => {
    const f = setup({}); f.fetcher.mockResolvedValueOnce(Response.json({ detail: 'private internal conflict' }, { status }));
    const error = await f.client.saveProfile(id, 1, profile).catch(error => error);
    expect(error).toBeInstanceOf(HttpResponseError); expect(error.status).toBe(status); expect(error.message).not.toContain('private internal');
    expect(f.fetcher).toHaveBeenCalledTimes(1); expect(f.recheck).not.toHaveBeenCalled();
  });
  it('preserves the exact 409 object for explicit UI conflict handling', async () => {
    const token = new MemoryAccessToken(); token.accept('synthetic', 60);
    const conflict = new HttpResponseError(409, 'conflict', 'conflict'), request = vi.fn().mockRejectedValue(conflict);
    await expect(new SecurityMetadataClient({ request }, token).saveProfile(id, 1, profile)).rejects.toBe(conflict); expect(request).toHaveBeenCalledTimes(1);
  });
  it('keeps transport loss and invalid JSON unconfirmed without reads, retries or successful invalidation', async () => {
    const f = setup({}); f.fetcher.mockRejectedValueOnce(new Error('connection lost'));
    await expect(f.client.saveProfile(id, 1, profile)).rejects.toMatchObject({ code: 'network' }); expect(f.fetcher).toHaveBeenCalledTimes(1);
    f.fetcher.mockResolvedValueOnce(new Response('not JSON', { status: 200 }));
    await expect(f.client.saveProfile(id, 1, profile)).rejects.toThrow(); expect(f.fetcher).toHaveBeenCalledTimes(2); expect(f.recheck).not.toHaveBeenCalled();
  });
  it('does not clear a new bearer when a stale request returns 401', async () => {
    const f = setup({}), pending = deferred<Response>(); f.fetcher.mockReturnValueOnce(pending.promise);
    const result = f.client.saveProfile(id, 1, profile); f.token.accept('replacement-synthetic', 60); pending.resolve(new Response(null, { status: 401 }));
    await expect(result).rejects.toMatchObject({ status: 401 }); expect(f.token.read()).toBe('replacement-synthetic'); expect(f.recheck).not.toHaveBeenCalled();
  });
});
