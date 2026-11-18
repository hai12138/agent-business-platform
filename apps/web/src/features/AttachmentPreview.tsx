import { useEffect, useMemo } from 'react';
import { Button, Modal } from '../ui/components';
import { fileNameOf, previewKind, saveBlob } from './attachment-files';

export function AttachmentPreview({ blob, fallbackName, onClose }: { blob: Blob | null; fallbackName: string; onClose: () => void }) {
  const kind = blob ? previewKind(blob.type) : null;
  const url = useMemo(() => (blob && kind ? URL.createObjectURL(blob) : ''), [blob, kind]);
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);
  const name = blob ? fileNameOf(blob, fallbackName) : fallbackName;
  return <Modal open={!!blob} title={'预览：' + name} width={860} onClose={onClose} footer={<>{blob && <Button variant="secondary" onClick={() => saveBlob(blob, fallbackName)}>下载</Button>}<Button onClick={onClose}>关闭</Button></>}>
    {!kind && <p>此类型文件不支持页面内预览，请下载后查看。</p>}
    {kind === 'pdf' && <iframe title={name} src={url} className="attachment-preview-frame" />}
    {kind === 'image' && <img alt={name} src={url} className="attachment-preview-image" />}
  </Modal>;
}
