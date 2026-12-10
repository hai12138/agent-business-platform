import { createHash, randomBytes } from 'node:crypto';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { randomId, sha1Bytes, sha256Bytes, sha256Hex, subtleDigest, toHex } from './webcrypto';

const text = (value: string) => new TextEncoder().encode(value);
const hex = (bytes: Uint8Array) => Buffer.from(bytes).toString('hex');

describe('fallback digests', () => {
  it('match the standard vectors', () => {
    expect(hex(sha256Bytes(text('')))).toBe('e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855');
    expect(hex(sha256Bytes(text('abc')))).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
    expect(hex(sha256Bytes(text('abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq')))).toBe('248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1');
    expect(hex(sha1Bytes(text('')))).toBe('da39a3ee5e6b4b0d3255bfef95601890afd80709');
    expect(hex(sha1Bytes(text('abc')))).toBe('a9993e364706816aba3e25717850c26c9cd0d89d');
    expect(hex(sha1Bytes(text('abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq')))).toBe('84983e441c3bd26ebaae4aa1f95129e5e54670f1');
  });

  it('equal the native digests for 55, 56, 63, 64, 1000 byte and random inputs', () => {
    for (const length of [0, 1, 55, 56, 57, 63, 64, 65, 119, 120, 1000, 4097]) {
      const data = new Uint8Array(randomBytes(length));
      expect(hex(sha256Bytes(data))).toBe(createHash('sha256').update(data).digest('hex'));
      expect(hex(sha1Bytes(data))).toBe(createHash('sha1').update(data).digest('hex'));
    }
    const million = new Uint8Array(1000).fill(0x61);
    expect(hex(sha256Bytes(million))).toBe(createHash('sha256').update(million).digest('hex'));
  });
});

describe('without a secure context', () => {
  afterEach(() => { vi.unstubAllGlobals(); });

  it('digests and ids still work and agree with the native result', async () => {
    const data = text('访客测试：开放时间');
    const native = toHex(await subtleDigest('SHA-256', data));
    vi.stubGlobal('crypto', { getRandomValues: (array: Uint8Array) => { array.set(randomBytes(array.length)); return array; } });
    expect(toHex(await subtleDigest('SHA-256', data))).toBe(native);
    expect(await sha256Hex('abc')).toBe('ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
    expect(toHex(await subtleDigest('SHA-1', data))).toBe(createHash('sha1').update(data).digest('hex'));
    const view = new Uint8Array([0, 0, 1, 2, 3, 0]).subarray(2, 5);
    expect(toHex(await subtleDigest('SHA-256', view))).toBe(createHash('sha256').update(Buffer.from([1, 2, 3])).digest('hex'));
    const id = randomId();
    expect(id).toMatch(/^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/);
    expect(new Set(Array.from({ length: 50 }, randomId)).size).toBe(50);
  });

  it('uses the native functions when the browser provides them', async () => {
    const digest = vi.fn(async () => new ArrayBuffer(32));
    vi.stubGlobal('crypto', { subtle: { digest }, randomUUID: () => 'native-id' });
    await subtleDigest('SHA-256', text('x'));
    expect(digest).toHaveBeenCalledOnce();
    expect(randomId()).toBe('native-id');
  });
});
