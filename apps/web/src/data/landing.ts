import type { AccessDecision, AccessRequest } from './access';

/** Sent when the login has no explicit return address; the landing page is then decided by access. */
export const NO_RETURN_TO = '/';
/** The dashboard's primary read (`GET /v1/businesses`) requires this decision. */
export const DASHBOARD_READ: AccessRequest = { action: 'read', resource_type: 'business_definition' };

/** Control-plane users land on the dashboard, everyone else on the published agent entry; an unreadable decision keeps the dashboard. */
export async function landingFor(returnTo: string, decide: (request: AccessRequest) => Promise<Pick<AccessDecision, 'decision'>>): Promise<string> {
  if (returnTo !== NO_RETURN_TO) return returnTo;
  try { return (await decide(DASHBOARD_READ)).decision === 'allow' ? '/dashboard' : '/portal'; } catch { return '/dashboard'; }
}
