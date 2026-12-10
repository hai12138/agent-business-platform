import { agentWriteUncertain } from '../data/agent-runtime-test';
import { ReleaseCenterClient, ReleaseJournal, requestHash, type Operation, type Pending, type Receipt } from '../data/release-center';
import { randomId } from '../data/webcrypto';

/** One release-center command with the same journal, idempotency key and receipt checks as the release page. */
export async function runReleaseCommand(client: ReleaseCenterClient, journal: ReleaseJournal, actor: string, operation: Operation, target: string | null, fields: Record<string, unknown>, reason: string): Promise<Receipt> {
  const key = randomId(), body = { ...fields, idempotency_key: key, reason, confirmed: true };
  const pending: Pending = { actor, key, operation, target, hash: await requestHash(operation, target, body) };
  journal.begin(pending);
  try {
    const receipt = await client.submit(pending, body);
    journal.clear(pending);
    return receipt;
  } catch (error) {
    if (!agentWriteUncertain(error)) journal.clear(pending);
    throw error;
  }
}

/** Settles a retained unknown request from its receipt; returns undefined when none is retained. */
export async function recoverReleaseCommand(client: ReleaseCenterClient, journal: ReleaseJournal, actor: string): Promise<Receipt | undefined> {
  const pending = journal.read(actor);
  if (!pending) return undefined;
  const receipt = await client.recover(pending);
  journal.clear(pending);
  return receipt;
}
