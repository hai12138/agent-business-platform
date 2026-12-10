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

export const isNumericHost = (host: string): boolean => {
  const plain = host.replace(/^\[|\]$/g, '');
  return v4(plain) !== null || plain.includes(':') || /^[\d.]+$/.test(plain) || /^0x/i.test(plain);
};

/** `cloud`: https only. `local`: http or https; numeric hosts must be loopback or a private range. */
export function modelEndpointAllowed(protocol: string, host: string, location: 'cloud' | 'local'): boolean {
  if (protocol === 'https:' && location === 'cloud') return true;
  if (location !== 'local' || (protocol !== 'http:' && protocol !== 'https:')) return false;
  return !isNumericHost(host) || localLiteralAllowed(host);
}
