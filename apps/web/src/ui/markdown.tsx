import type { ReactNode } from 'react';

/** A small, safe Markdown subset rendered as React elements: paragraphs, lists, bold, inline code and pipe tables. Raw HTML stays text. */
function inline(text: string, keyBase: string): ReactNode[] {
  const out: ReactNode[] = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, index = 0;
  for (const match of text.matchAll(pattern)) {
    const at = match.index ?? 0;
    if (at > last) out.push(text.slice(last, at));
    const token = match[0];
    out.push(token.startsWith('**') ? <strong key={keyBase + index}>{token.slice(2, -2)}</strong> : <code key={keyBase + index}>{token.slice(1, -1)}</code>);
    last = at + token.length; index += 1;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}

const cells = (line: string) => line.trim().replace(/^\|/, '').replace(/\|$/, '').split('|').map(cell => cell.trim());
const isDivider = (line: string) => /^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$/.test(line) && line.includes('-');
const isRow = (line: string) => line.includes('|') && line.trim().length > 0;

export function Markdown({ text }: { text: string }) {
  const lines = text.replace(/\r\n/g, '\n').split('\n');
  const blocks: ReactNode[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];
    if (!line.trim()) { i += 1; continue; }
    if (isRow(line) && i + 1 < lines.length && isDivider(lines[i + 1])) {
      const head = cells(line), body: string[][] = [];
      i += 2;
      while (i < lines.length && isRow(lines[i])) { body.push(cells(lines[i])); i += 1; }
      blocks.push(<div key={'t' + blocks.length} className="markdown-scroll"><table className="markdown-table"><thead><tr>{head.map((cell, c) => <th key={c}>{inline(cell, 'h' + c)}</th>)}</tr></thead>
        <tbody>{body.map((row, r) => <tr key={r}>{head.map((_, c) => <td key={c}>{inline(row[c] ?? '', 'b' + r + c)}</td>)}</tr>)}</tbody></table></div>);
      continue;
    }
    const ordered = /^\s*\d+[.)]\s+/.test(line), unordered = /^\s*[-*•]\s+/.test(line);
    if (ordered || unordered) {
      const pattern = ordered ? /^\s*\d+[.)]\s+/ : /^\s*[-*•]\s+/;
      const items: string[] = [];
      while (i < lines.length && pattern.test(lines[i])) { items.push(lines[i].replace(pattern, '')); i += 1; }
      const children = items.map((item, k) => <li key={k}>{inline(item, 'l' + k)}</li>);
      blocks.push(ordered ? <ol key={'o' + blocks.length}>{children}</ol> : <ul key={'u' + blocks.length}>{children}</ul>);
      continue;
    }
    const paragraph: string[] = [];
    while (i < lines.length && lines[i].trim() && !(isRow(lines[i]) && i + 1 < lines.length && isDivider(lines[i + 1])) && !/^\s*(\d+[.)]|[-*•])\s+/.test(lines[i])) { paragraph.push(lines[i]); i += 1; }
    blocks.push(<p key={'p' + blocks.length}>{paragraph.map((row, k) => <span key={k}>{k > 0 && <br />}{inline(row, 'p' + k)}</span>)}</p>);
  }
  return <div className="markdown">{blocks}</div>;
}
