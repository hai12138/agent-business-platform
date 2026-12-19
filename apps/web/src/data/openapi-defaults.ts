import { readOpenApiDocument } from './openapi-document';

export interface BindingDefaults {
  origin?: string;
  path?: string;
  method?: string;
  authentication?: 'none' | 'bearer' | 'api_key' | 'basic';
  api_key_name?: string;
  api_key_in?: 'header' | 'query';
  operations: { path: string; method: string }[];
}

const METHODS = ['get', 'post', 'put', 'patch', 'delete'];
const isObject = (value: unknown): value is Record<string, unknown> => !!value && typeof value === 'object' && !Array.isArray(value);

function serverOf(document: Record<string, unknown>): { origin: string; prefix: string } | undefined {
  let url: string | undefined;
  const servers = document.servers;
  if (Array.isArray(servers) && isObject(servers[0]) && typeof servers[0].url === 'string') url = servers[0].url;
  else if (typeof document.host === 'string') {
    const schemes = Array.isArray(document.schemes) ? document.schemes.filter((s): s is string => typeof s === 'string') : [];
    url = (schemes.includes('https') ? 'https' : schemes[0] ?? 'https') + '://' + document.host + (typeof document.basePath === 'string' ? document.basePath : '');
  }
  if (!url) return undefined;
  try {
    const parsed = new URL(url);
    if (!['http:', 'https:'].includes(parsed.protocol) || parsed.username || parsed.password) return undefined;
    return { origin: parsed.origin, prefix: parsed.pathname.replace(/\/+$/, '') };
  } catch { return undefined; }
}

function authOf(document: Record<string, unknown>, operation: Record<string, unknown> | undefined): Pick<BindingDefaults, 'authentication' | 'api_key_name' | 'api_key_in'> {
  const requirements = (operation?.security ?? document.security) as unknown;
  const first = Array.isArray(requirements) && isObject(requirements[0]) ? Object.keys(requirements[0])[0] : undefined;
  if (!first) return {};
  const components = isObject(document.components) ? document.components : {};
  const schemes = (isObject(components.securitySchemes) ? components.securitySchemes : isObject(document.securityDefinitions) ? document.securityDefinitions : {}) as Record<string, unknown>;
  const scheme = schemes[first];
  if (!isObject(scheme)) return {};
  if (scheme.type === 'http') return String(scheme.scheme).toLowerCase() === 'basic' ? { authentication: 'basic' } : String(scheme.scheme).toLowerCase() === 'bearer' ? { authentication: 'bearer' } : {};
  if (scheme.type === 'basic') return { authentication: 'basic' };
  if (scheme.type === 'apiKey' && typeof scheme.name === 'string' && (scheme.in === 'header' || scheme.in === 'query')) return { authentication: 'api_key', api_key_name: scheme.name, api_key_in: scheme.in };
  return {};
}

/** What an imported API document already says about the connection: server, the one operation, its security. */
export function bindingDefaults(text: string): BindingDefaults {
  let document: Record<string, unknown>;
  try { document = readOpenApiDocument(text) as Record<string, unknown>; } catch { return { operations: [] }; }
  const server = serverOf(document);
  const paths = isObject(document.paths) ? document.paths : {};
  const operations: BindingDefaults['operations'] = [];
  for (const [path, item] of Object.entries(paths)) {
    if (!isObject(item) || !path.startsWith('/')) continue;
    for (const method of METHODS) if (isObject(item[method])) operations.push({ path: (server?.prefix ?? '') + path, method: method.toUpperCase() });
  }
  const result: BindingDefaults = { operations, ...(server ? { origin: server.origin } : {}) };
  if (operations.length === 1) {
    const [only] = operations;
    const item = (paths as Record<string, Record<string, unknown>>)[only.path.slice((server?.prefix ?? '').length)];
    Object.assign(result, { path: only.path, method: only.method }, authOf(document, item?.[only.method.toLowerCase()] as Record<string, unknown> | undefined));
  } else Object.assign(result, authOf(document, undefined));
  return result;
}

/** The binding fields the defaults may fill: only the empty ones, never what a person typed. */
export function applyDefaults(fields: Record<string, string>, defaults: BindingDefaults): Record<string, string> {
  const next = { ...fields };
  const fill = (key: string, value: string | undefined) => { if (value && !next[key]?.trim()) next[key] = value; };
  fill('origin', defaults.origin); fill('path', defaults.path); fill('method', defaults.method); fill('authentication', defaults.authentication);
  fill('api_key_name', defaults.api_key_name); fill('api_key_in', defaults.api_key_in); fill('timeout_seconds', '30');
  return next;
}
