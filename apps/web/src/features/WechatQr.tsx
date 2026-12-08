import { useEffect, useState } from 'react';
import QRCode from 'qrcode';

/** Client-side QR rendering only; the content never leaves the browser. */
export function WechatQr({ content, label, size = 220 }: { content: string; label: string; size?: number }) {
  const [url, setUrl] = useState('');
  useEffect(() => {
    let active = true;
    setUrl('');
    if (content) void QRCode.toDataURL(content, { width: size, margin: 2, errorCorrectionLevel: 'M' }).then(value => { if (active) setUrl(value); }, () => { if (active) setUrl(''); });
    return () => { active = false; };
  }, [content, size]);
  return url ? <img className="wechat-qr" src={url} alt={label} width={size} height={size} /> : <div className="wechat-qr wechat-qr-empty" style={{ width: size, height: size }} aria-label="正在生成二维码" />;
}
