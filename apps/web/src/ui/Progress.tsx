export interface ProgressInfo { stage: string; done?: number; total?: number }

/** Stage label with spinner and a determinate bar when counts are known; the global reduced-motion rule stops the animation. */
export function ProgressBlock({ stage, done, total }: ProgressInfo) {
  const known = typeof done === 'number' && typeof total === 'number' && total > 0;
  const percent = known ? Math.min(100, Math.round(done * 100 / total)) : 0;
  return <div className="progress-block" role="status" aria-live="polite">
    <div className="progress-label"><span className="spinner" aria-hidden="true" /><strong>{stage}</strong>{known && <span>{done} / {total} · {percent}%</span>}</div>
    <div className="progress-bar" role="progressbar" aria-valuemin={0} aria-valuemax={known ? total : undefined} aria-valuenow={known ? done : undefined} aria-label={stage}>
      <div className={'progress-fill' + (known ? '' : ' indeterminate')} style={known ? { width: percent + '%' } : undefined} />
    </div>
  </div>;
}
