import { describe, expect, it } from 'vitest';
import conversationSource from './ConversationAttachments.tsx?raw';
import fieldSource from './FileFieldInput.tsx?raw';
import composerSource from './PublishedComposer.tsx?raw';
import { dispositionFileName, fileNameOf, previewKind, sizeLimitText } from './attachment-files';

describe('attachment files', () => {
  it('previews only PDF and common raster images; svg, html and everything else are download-only', () => {
    expect(previewKind('application/pdf')).toBe('pdf');
    for (const type of ['image/png', 'image/jpeg', 'image/gif', 'image/webp', 'IMAGE/PNG; x=y']) expect(previewKind(type)).toBe('image');
    for (const type of ['image/svg+xml', 'text/html', 'application/xml', 'text/xml', 'application/zip', 'application/octet-stream', '']) expect(previewKind(type)).toBeNull();
  });
  it('reads the original filename from Content-Disposition, preferring the UTF-8 form', () => {
    expect(dispositionFileName("attachment; filename=\"__ 2026.pdf\"; filename*=UTF-8''%E5%8F%91%E7%A5%A8%202026.pdf")).toBe('发票 2026.pdf');
    expect(dispositionFileName('attachment; filename="a.png"')).toBe('a.png');
    expect(dispositionFileName('attachment')).toBeUndefined();
    expect(dispositionFileName(null)).toBeUndefined();
  });
  it('names the saved file from the download, not the purpose', () => {
    expect(fileNameOf(new File(['x'], '报告.docx'), '附件字段')).toBe('报告.docx');
    expect(fileNameOf(new Blob(['x']), '附件字段')).toBe('附件字段');
  });
  it('shows the configured size limit', () => {
    expect(sizeLimitText(52428800)).toBe('单个文件不超过 50MB');
    expect(sizeLimitText(undefined)).toBe('');
  });
  it('has no hard-coded accept filter on the attachment pickers', () => {
    for (const source of [fieldSource, conversationSource, composerSource]) expect(source).not.toContain('accept=".txt,.md"');
  });
});
