import { BusinessTestPublicationClient } from './business-test-publication';
import type { BusinessVersion } from './business-modeling-contract';

interface Reader {
  versions(businessId: string): Promise<BusinessVersion[]>;
  publications(version: BusinessVersion): Promise<{ id: string; name: string }[]>;
}
interface CapabilityRef { publication_id: string; business_id: string; business_version_id: string }

/** Publication id to capability name for the exact business versions of an agent version; unresolved ids are absent. */
export async function resolveCapabilityNames(capabilities: readonly CapabilityRef[], reader: Reader): Promise<Map<string, string>> {
  const names = new Map<string, string>();
  const wanted = new Set(capabilities.map(item => item.publication_id));
  const pairs = [...new Map(capabilities.map(item => [item.business_id + ':' + item.business_version_id, item])).values()];
  for (const pair of pairs) {
    try {
      const version = (await reader.versions(pair.business_id)).find(item => item.id === pair.business_version_id);
      if (!version) continue;
      for (const row of await reader.publications(version)) if (wanted.has(row.id)) names.set(row.id, row.name);
    } catch { /* names are display-only; the caller falls back to short ids */ }
  }
  return names;
}

export const publicationReader = (versions: Reader['versions'], client: BusinessTestPublicationClient): Reader => ({
  versions,
  publications: async version => (await client.list(version)).map(item => ({ id: item.publication.id, name: item.candidate.declaration.name })),
});
