const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/gif', 'image/webp'];

export type PreviewKind = 'pdf' | 'image';

/** Inline preview only for PDF and common raster images; html, svg, xml and everything else are download-only. */
export function previewKind(mediaType: string): PreviewKind | null {
  const type = mediaType.split(';')[0].trim().toLowerCase();
  if (type === 'application/pdf') return 'pdf';
  return IMAGE_TYPES.includes(type) ? 'image' : null;
}

export const fileNameOf = (blob: Blob, fallback: string) => (blob instanceof File && blob.name ? blob.name : fallback);

export function sizeLimitText(bytes: number | undefined): string {
  if (!bytes) return '';
  const mb = bytes / (1024 * 1024);
  return '单个文件不超过 ' + (Number.isInteger(mb) ? mb : mb.toFixed(1)) + 'MB';
}

export function saveBlob(blob: Blob, fallbackName: string) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url; link.download = fileNameOf(blob, fallbackName); link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Filename from a Content-Disposition header: RFC 5987 filename* first, then the quoted fallback. */
export function dispositionFileName(header: string | null): string | undefined {
  if (!header) return undefined;
  const star = /filename\*\s*=\s*UTF-8''([^;]+)/i.exec(header);
  if (star) { try { return decodeURIComponent(star[1].trim()); } catch { /* malformed escape: use the fallback name */ } }
  const plain = /filename\s*=\s*"([^"]*)"/i.exec(header);
  return plain?.[1] || undefined;
}
