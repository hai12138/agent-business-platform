import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { Markdown } from './markdown';

const html = (text: string) => renderToStaticMarkup(<Markdown text={text} />);

describe('safe markdown subset', () => {
  it('renders paragraphs with line breaks, bold and inline code', () => {
    const out = html('第一行\n第二行 **重点** 与 `代码`\n\n另一段');
    expect(out).toContain('<p><span>第一行</span><span><br/>第二行 <strong>重点</strong> 与 <code>代码</code></span></p>');
    expect(out.match(/<p>/g)).toHaveLength(2);
  });
  it('renders ordered and unordered lists', () => {
    expect(html('1. 甲\n2. 乙')).toContain('<ol><li>甲</li><li>乙</li></ol>');
    expect(html('- 甲\n- **乙**')).toContain('<ul><li>甲</li><li><strong>乙</strong></li></ul>');
  });
  it('renders pipe tables with a header and padded rows', () => {
    const out = html('| 步骤 | 时间 |\n| --- | --- |\n| 复试 | 14:26 |\n| 初试 |');
    expect(out).toContain('<th>步骤</th><th>时间</th>');
    expect(out).toContain('<tr><td>复试</td><td>14:26</td></tr>');
    expect(out).toContain('<tr><td>初试</td><td></td></tr>');
  });
  it('renders HTML and script text as text, never as elements', () => {
    const out = html('<script>alert(1)</script> <img src=x onerror=alert(1)> **<b>x</b>**');
    expect(out).not.toContain('<script');
    expect(out).not.toContain('<img');
    expect(out).toContain('&lt;script&gt;alert(1)&lt;/script&gt;');
    expect(out).toContain('<strong>&lt;b&gt;x&lt;/b&gt;</strong>');
  });
  it('keeps a lone pipe line as a paragraph', () => {
    expect(html('a | b')).toContain('<p><span>a | b</span></p>');
  });
});
