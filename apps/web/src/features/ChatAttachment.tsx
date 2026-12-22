import { useEffect, useState } from 'react';
import { previewKind } from './attachment-files';

const KINDS: [RegExp, string][] = [[/\.pdf$/i, 'PDF'], [/\.docx?$/i, 'Word'], [/\.(xlsx?|csv)$/i, 'Excel']];
export const kindLabel = (name: string) => KINDS.find(([pattern]) => pattern.test(name))?.[1] ?? '文件';

/** A small mark for a local file: a thumbnail for the previewable image types, otherwise its kind. */
export function FileMark({ file }: { file: File }) {
  const image = previewKind(file.type) === 'image';
  const [url, setUrl] = useState('');
  useEffect(() => {
    if (!image) return undefined;
    const created = URL.createObjectURL(file);
    setUrl(created);
    return () => { URL.revokeObjectURL(created); setUrl(''); };
  }, [file, image]);
  if (!image) return <span className="pc-kind" aria-hidden="true">{kindLabel(file.name)}</span>;
  return url ? <img className="pc-thumb" src={url} alt="" /> : <span className="pc-thumb" aria-hidden="true" />;
}
