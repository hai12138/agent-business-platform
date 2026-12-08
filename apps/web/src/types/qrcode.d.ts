declare module 'qrcode' {
  export interface QRCodeOptions { width?: number; margin?: number; errorCorrectionLevel?: 'L' | 'M' | 'Q' | 'H' }
  export function toDataURL(text: string, options?: QRCodeOptions): Promise<string>;
  export function toString(text: string, options?: QRCodeOptions & { type?: 'svg' | 'utf8' | 'terminal' }): Promise<string>;
  const QRCode: { toDataURL: typeof toDataURL; toString: typeof toString };
  export default QRCode;
}
