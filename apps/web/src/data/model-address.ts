/** Mirror of provider_boundary.model_address_allowed for the endpoint text typed in the page (no DNS here):
 * a numeric host is judged as it stands; a name is judged by the server when it resolves. */
const v4 = (host: string): number[] | null => {
  const parts = host.split('.');
  if (parts.length !== 4 || parts.some(part => !/^\d{1,3}$/.test(part) || Number(part) > 255)) return null;
  return parts.map(Number);
};

export function localLiteralAllowed(host: string): boolean {
  const plain = host.replace(/^\[|\]$/g, '').toLowerCase();
  const octets = v4(plain);
  if (octets) {
    const [a, b] = octets;
    if (a === 0 || a >= 224 || (a === 169 && b === 254)) return false; // unspecified, multicast/reserved, link-local
    return a === 127 || a === 10 || (a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 100 && b >= 64 && b <= 127);
  }
  if (plain.includes(':')) {
    if (plain === '::' || plain.startsWith('fe8') || plain.startsWith('fe9') || plain.startsWith('fea') || plain.startsWith('feb') || plain.startsWith('ff')) return false;
    return plain === '::1' || /^f[cd]/.test(plain);
  }
  return false; // shorthand numeric forms such as 127.1 are never accepted
}

/** A public (globally routable) IPv4 literal; mirrors ip.is_global for the ranges a model address can hit. */
export function publicLiteralAllowed(host: string): boolean {
  const octets = v4(host);
  if (!octets || host !== octets.join('.')) return false;
  const [a, b, c] = octets;
  if (a === 0 || a === 10 || a === 127 || a >= 224 || (a === 100 && b >= 64 && b <= 127) || (a === 169 && b === 254)) return false;
  if ((a === 172 && b >= 16 && b <= 31) || (a === 192 && b === 168) || (a === 198 && (b === 18 || b === 19))) return false;
  return !((a === 192 && b === 0 && (c === 0 || c === 2)) || (a === 198 && b === 51 && c === 100) || (a === 203 && b === 0 && c === 113));
}

export const isNumericHost = (host: string): boolean => {
  const plain = host.replace(/^\[|\]$/g, '');
  return v4(plain) !== null || plain.includes(':') || /^[\d.]+$/.test(plain) || /^0x/i.test(plain);
};

/** The shape the page can judge; where the address resolves (public or private) is the server's call.
 * https: any host (a numeric host must be a canonical IP literal); http: a name, or a private / loopback literal. */
export function modelEndpointShapeAllowed(protocol: string, host: string, plaintextPublic = false): boolean {
  if (protocol !== 'https:' && protocol !== 'http:') return false;
  const numeric = isNumericHost(host);
  if (numeric && !(/^\d{1,3}(\.\d{1,3}){3}$/.test(host) && v4(host) !== null) && !host.replace(/^\[|\]$/g, '').includes(':')) return false;
  return protocol === 'https:' || !numeric || localLiteralAllowed(host) || (plaintextPublic && publicLiteralAllowed(host));
}

/** Plain http that may leave the private network: `public` for a public numeric host, `name` for a host name
 * (only the server can tell where it resolves), null for https or a private / loopback literal. */
export function plaintextRisk(endpoint: string): 'public' | 'name' | null {
  if (!/^http:\/\//i.test(endpoint)) return null;
  const host = (endpoint.match(/^https?:\/\/([^/?#]+)/i)?.[1] ?? '').replace(/:\d+$/, '').toLowerCase();
  if (!host) return null;
  if (!isNumericHost(host)) return 'name';
  return publicLiteralAllowed(host) ? 'public' : null;
}

/** The location the page records with a draft; the server derives the real one from the resolved address when saving. */
export function guessedLocation(endpoint: string, prior: 'local' | 'cloud'): 'local' | 'cloud' {
  let url: URL;
  try { url = new URL(endpoint); } catch { return prior; }
  const host = (endpoint.match(/^https?:\/\/([^/?#]+)/i)?.[1] ?? '').replace(/:\d+$/, '').toLowerCase();
  if (url.protocol === 'http:') return 'local';
  if (isNumericHost(host)) return localLiteralAllowed(host) ? 'local' : 'cloud';
  return prior;
}

/** `cloud`: https only. `local`: http or https; numeric hosts must be loopback or a private range. */
export function modelEndpointAllowed(protocol: string, host: string, location: 'cloud' | 'local'): boolean {
  if (protocol === 'https:' && location === 'cloud') return true;
  if (location !== 'local' || (protocol !== 'http:' && protocol !== 'https:')) return false;
  return !isNumericHost(host) || localLiteralAllowed(host);
}
