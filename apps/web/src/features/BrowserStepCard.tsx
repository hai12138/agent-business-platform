import { useState } from 'react';
import { browserErrorLabels, decodeBrowserStep, loadBrowserScreenshot } from '../data/browser-steps';
import { Alert, Button, Card } from '../ui/components';

const toolTitles: Record<string, string> = {
  browser_open: '打开网页', browser_read: '读取网页', browser_follow_link: '跟随链接', browser_scroll: '滚动网页', browser_type: '输入文字',
  browser_accounts: '站点账号', browser_login: '登录填写', browser_act: '页面操作', browser_ask_user: '请你输入', browser_handoff: '人工接管', browser_plan: '任务计划',
};

export const isBrowserTool = (toolName: string) => toolName in toolTitles;

/** One audited browser step; the screenshot thumbnail loads only on request. */
export function BrowserStepCard({ toolName, status, result, errorCode }: { toolName: string; status: string; result: unknown; errorCode?: string | null }) {
  const step = decodeBrowserStep(result);
  const [image, setImage] = useState<string>();
  const [failed, setFailed] = useState(false);
  const show = () => { if (step) loadBrowserScreenshot(step.stepId).then(setImage, () => setFailed(true)); };
  return <Card title={'浏览器操作：' + (toolTitles[toolName] ?? toolName)}>
    {status !== 'ok' && <Alert tone="amber">{browserErrorLabels[(errorCode ?? '').split(':')[0]] ?? '浏览器操作未完成：' + (errorCode ?? '等待结果')}</Alert>}
    {step && <div>
      <p>{step.action}</p>
      {step.title && <p><strong>{step.title}</strong></p>}
      {step.url && <p className="muted">{step.url}</p>}
      {step.hasScreenshot && !image && <Button variant="secondary" onClick={show}>查看截图</Button>}
      {failed && <Alert tone="amber">截图不可读取</Alert>}
      {image && <img src={image} alt="网页截图" loading="lazy" style={{ maxWidth: '100%', borderRadius: 4 }} />}
    </div>}
  </Card>;
}
