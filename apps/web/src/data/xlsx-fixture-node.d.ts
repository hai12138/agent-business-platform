// Test-only surface: the project intentionally does not bundle a Node runtime.
declare module 'node:zlib' {
 export function crc32(input:Uint8Array):number;
 export function deflateRawSync(input:Uint8Array):Uint8Array;
}
