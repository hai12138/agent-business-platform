import { cloneElement, isValidElement, useContext, useEffect, useId, useLayoutEffect, useRef, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react';
import { afterExit } from './motion';
import { useLocation } from './router';
import { SessionRecoveryContext } from './session-recovery-context';

export function Button({ variant = 'primary', busy = false, children, className = '', disabled, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'danger' | 'ghost'; busy?: boolean }) {
  return <button type="button" {...props} className={`button button-${variant} ${className}`} disabled={disabled || busy} aria-busy={busy}>{busy && <span className="spinner" />}{children}</button>;
}
export function Input(props: InputHTMLAttributes<HTMLInputElement>) { const recovery=useContext(SessionRecoveryContext);return <input {...props} readOnly={!!recovery.notice||props.readOnly} className={`input ${props.className ?? ''}`} />; }
export function Textarea(props: TextareaHTMLAttributes<HTMLTextAreaElement>) { const recovery=useContext(SessionRecoveryContext);return <textarea {...props} readOnly={!!recovery.notice||props.readOnly} className={`input textarea ${props.className ?? ''}`} />; }
export function Select(props: SelectHTMLAttributes<HTMLSelectElement>) { return <select {...props} className={`input ${props.className ?? ''}`} />; }
export function Field({ label, required, error, hint, children }: { label: string; required?: boolean; error?: string; hint?: string; children: ReactNode }) {
  const id=useId();
  const control=isValidElement<{id?:string;'aria-describedby'?:string;'aria-invalid'?:boolean}>(children)?children:null;
  const controlId=control?.props.id??id;
  return <div className={'field '+(error?'field-error':'')}><label htmlFor={controlId}>{label}{required&&<span className="required" aria-hidden="true"> *</span>}</label>{control?cloneElement(control,{id:controlId,'aria-invalid':error?true:control.props['aria-invalid'],'aria-describedby':error||hint?id+'-hint':control.props['aria-describedby']}):children}{error?<small className="field-note" id={id+'-hint'} role="alert">{error}</small>:hint&&<small className="field-note" id={id+'-hint'}>{hint}</small>}</div>;
}
export function Checkbox({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) { return <label className="choice"><input {...props} type="checkbox" />{label}</label>; }
export function Radio({ label, ...props }: InputHTMLAttributes<HTMLInputElement> & { label: string }) { return <label className="choice"><input {...props} type="radio" />{label}</label>; }
export function Switch({ label, checked, onChange, disabled }: { label: string; checked: boolean; onChange: (value: boolean) => void; disabled?: boolean }) { return <label className="choice"><button type="button" className="switch" role="switch" aria-checked={checked} aria-label={label} disabled={disabled} onClick={() => onChange(!checked)}><span /></button>{label}</label>; }
export type Tone = 'blue' | 'green' | 'amber' | 'red' | 'muted' | 'purple';
export function IconButton({ label, className = '', ...props }: Omit<Parameters<typeof Button>[0], 'aria-label'> & { label: string }) {
  return <Button {...props} aria-label={label} className={'icon-button ' + className}/>;
}
export function Toast({ children, onClose }: { children: ReactNode; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);
  const returnFocus = useRef<Element | null>(null);
  const cancelExit = useRef<(() => void) | undefined>(undefined);
  useEffect(() => { returnFocus.current = document.activeElement; return () => cancelExit.current?.(); }, []);
  const dismiss = () => {
    const element = ref.current; if (!element || element.dataset.motion === 'exit') return;
    const restore = element.contains(document.activeElement);
    cancelExit.current = afterExit(element, () => {
      if (restore && returnFocus.current instanceof HTMLElement && returnFocus.current.isConnected) returnFocus.current.focus();
      onClose();
    });
  };
  return <div ref={ref} className="toast" onKeyDown={event => { if (event.key === 'Escape') dismiss(); }}><div role="status" aria-live="polite" aria-atomic="true">{children}</div><IconButton variant="ghost" label="关闭通知" onClick={dismiss}><span aria-hidden="true">×</span></IconButton></div>;
}
export function Disclosure({ title, children }: { title: string; children: ReactNode }) {
  return <details className="disclosure"><summary>{title}<span aria-hidden="true">⌄</span></summary><div className="disclosure-content">{children}</div></details>;
}
export function Badge({ children, tone = 'blue' }: { children: ReactNode; tone?: Tone }) { return <span className={`badge tone-${tone}`}>{children}</span>; }
const statusLabels: ReadonlyMap<string, string> = new Map([
  ['Draft', '草稿'], ['Frozen', '已冻结'], ['Published', '已发布'],
  ['Ready', '就绪'], ['Confirmed', '已确认'], ['Conflict', '冲突'],
  ['Needs Confirmation', '待确认'], ['NeedsConfirmation', '待确认'],
  ['Missing Dependency', '缺少依赖'], ['MissingDependency', '缺少依赖'],
  ['Not Applicable', '不适用'], ['NotApplicable', '不适用'],
  ['Design Ready', '设计就绪'], ['Test Ready', '测试就绪'], ['Production Ready', '生产就绪'],
  ['enabled', '启用'], ['disabled', '停用'], ['archived', '已归档'], ['deleted', '已删除'],
  ['active', '有效'], ['inactive', '无效'], ['unbound', '已解绑'],
  ['success', '成功'], ['failed', '失败'], ['Error', '错误'], ['Pending', '待处理'],
]);
export function Status({ value }: { value: string }) {
  const tone: Tone = /^(Ready|Confirmed|Published|enabled|active|success|通过|已发布|运行中|已完成|启用)$/.test(value) ? 'green' : /Conflict|Error|failed|失败|异常/.test(value) ? 'red' : /Missing|Needs|Draft|Pending|待|草稿/.test(value) ? 'amber' : /disabled|archived|inactive|停用/.test(value) ? 'muted' : 'blue';
  return <Badge tone={tone}>{statusLabels.get(value) ?? value}</Badge>;
}
export function Avatar({ name }: { name: string }) { return <span className="avatar" aria-label={name}>{name.slice(0, 1)}</span>; }
export function Card({ title, description, actions, children, className = '' }: { title?: string; description?: string; actions?: ReactNode; children: ReactNode; className?: string }) { return <section className={`card ${className}`}>{(title || actions) && <header className="card-header"><div>{title && <h2>{title}</h2>}{description && <p className="muted">{description}</p>}</div>{actions && <div className="actions card-actions">{actions}</div>}</header>}{children}</section>; }
export function PageHeader({ title, description, actions, icon = "/assets/grid.svg" }: { title: string; description?: string; actions?: ReactNode; icon?: string }) { return <header className="page-header"><div className="page-heading"><span className="page-heading-icon" aria-hidden="true"><img src={icon} alt=""/></span><div><h1>{title}</h1>{description && <p className="muted">{description}</p>}</div></div><div className="actions">{actions}</div></header>; }
export function DetailHeader({ title, status, description, actions }: { title: string; status?: string; description?: string; actions?: ReactNode }) { return <PageHeader title={title} description={description} actions={<>{status && <Status value={status} />}{actions}</>} />; }
export function FilterBar({ children }: { children: ReactNode }) { return <div className="filter-bar">{children}</div>; }
export function FormLayout({ children }: { children: ReactNode }) { return <div className="form-layout">{children}</div>; }
export function Alert({ title, children, tone = 'blue' }: { title?: string; children?: ReactNode; tone?: Tone }) { return <div className={`alert tone-${tone}`} role={tone === 'red' ? 'alert' : 'status'}>{title && <strong>{title}</strong>}{children && <div>{children}</div>}</div>; }
export function Empty({ title = '暂无数据', description = '当前条件下没有可显示的记录。', action }: { title?: string; description?: string; action?: ReactNode }) { return <div className="empty"><div className="empty-mark" aria-hidden="true">—</div><h2>{title}</h2><p className="muted">{description}</p>{action}</div>; }
export function Skeleton({ rows = 4 }: { rows?: number }) { return <div className="skeleton" aria-label="正在加载" role="status">{Array.from({ length: rows }, (_, i) => <div key={i} />)}</div>; }
export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) { return <Empty title="暂时无法加载" description={message} action={onRetry && <Button onClick={onRetry}>重新加载</Button>} />; }
export function PermissionState() { return <Empty title="暂无访问权限" description="请联系管理员确认当前账号的访问范围。" />; }
export function Tabs({ tabs, value, onChange, revealSelection = false }: { tabs: { id: string; label: string; disabled?: boolean }[]; value: string; onChange: (id: string) => void; revealSelection?: boolean }) {
  const ref = useRef<HTMLDivElement>(null); const indicator = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const root = ref.current, line = indicator.current; if (!root || !line) return;
    const update = () => {
      const selected = root.querySelector<HTMLElement>('[aria-selected=true]');
      if (selected) {
        line.style.transform = 'translateX(' + selected.offsetLeft + 'px) scaleX(' + selected.offsetWidth + ')';
        if (revealSelection) {
          if (selected.offsetLeft < root.scrollLeft) root.scrollLeft = selected.offsetLeft;
          else if (selected.offsetLeft + selected.offsetWidth > root.scrollLeft + root.clientWidth) root.scrollLeft = selected.offsetLeft + selected.offsetWidth - root.clientWidth;
        }
      }
    };
    update();
    const observer = new ResizeObserver(update); observer.observe(root);
    root.querySelectorAll('button').forEach(button => observer.observe(button));
    return () => observer.disconnect();
  }, [value, revealSelection]);
  return <div ref={ref} className="tabs" role="tablist">{tabs.map(tab => <button key={tab.id} type="button" role="tab" aria-selected={value === tab.id} disabled={tab.disabled} tabIndex={value === tab.id ? 0 : -1} onClick={() => onChange(tab.id)} onKeyDown={event => {
    if (!['ArrowRight', 'ArrowLeft', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    const enabled = tabs.filter(item => !item.disabled); const index = enabled.findIndex(item => item.id === tab.id);
    const nextIndex = event.key === 'Home' ? 0 : event.key === 'End' ? enabled.length - 1 : (index + (event.key === 'ArrowRight' ? 1 : -1) + enabled.length) % enabled.length;
    const next = enabled[nextIndex]; if (!next) return;
    onChange(next.id); ref.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)')[nextIndex]?.focus();
  }}>{tab.label}</button>)}<span ref={indicator} className="tab-indicator" aria-hidden="true"/></div>;
}
export type Column<T> = { key: string; title: string; render: (row: T) => ReactNode; className?: string };
export function Table<T>({ columns, rows, rowKey, caption, onRowSelect, selectedRowKey }: { columns: Column<T>[]; rows: T[]; rowKey: (row: T) => string; caption?: string; onRowSelect?: (row:T)=>void; selectedRowKey?:string }) { return <div className="table-scroll"><table>{caption && <caption className="sr-only">{caption}</caption>}<thead><tr>{columns.map(column => <th key={column.key} scope="col" className={column.className}>{column.title}</th>)}</tr></thead><tbody>{rows.map(row => <tr key={rowKey(row)} aria-selected={onRowSelect?selectedRowKey===rowKey(row):undefined} onClick={onRowSelect?event=>{if(!(event.target as HTMLElement).closest('button,a,input,select,textarea'))onRowSelect(row);}:undefined}>{columns.map(column => <td key={column.key} className={column.className}>{column.render(row)}</td>)}</tr>)}</tbody></table>{rows.length === 0 && <Empty />}</div>; }
export function Pagination({ page, count, pageSize = 8, onChange }: { page: number; count: number; pageSize?: number; onChange: (page: number) => void }) { const pages = Math.max(1, Math.ceil(count / pageSize)); return <nav className="pagination" aria-label="分页"><span className="muted">共 {count} 条</span><Button variant="secondary" disabled={page <= 1} onClick={() => onChange(page - 1)}>上一页</Button><span>{page} / {pages}</span><Button variant="secondary" disabled={page >= pages} onClick={() => onChange(page + 1)}>下一页</Button></nav>; }
export function Modal({ open, title, children, onClose, footer, drawer = false,width,dismissible = true,scrollBody = false }: { open: boolean; title: string; children: ReactNode; onClose: () => void; footer?: ReactNode; drawer?: boolean;width?:number;dismissible?:boolean;scrollBody?:boolean }) {
  const ref = useRef<HTMLDialogElement>(null); const id = useId();
  const recovery=useContext(SessionRecoveryContext);
  const cancelExit = useRef<(() => void) | undefined>(undefined);
  useEffect(() => {
    const dialog = ref.current; if (!dialog) return;
    cancelExit.current?.();
    if (open) { delete dialog.dataset.motion; if (!dialog.open) dialog.showModal(); }
    else if (dialog.open) cancelExit.current = afterExit(dialog, () => { if(!recovery.blocked())dialog.close();else delete dialog.dataset.motion; });
    return () => cancelExit.current?.();
  }, [open]);
  useEffect(()=>{if(recovery.notice)cancelExit.current?.();},[recovery.notice]);
  const dismiss = () => {
    const dialog = ref.current;
    if (!dialog || !dismissible || recovery.blocked() || dialog.dataset.motion === 'exit') return;
    cancelExit.current = afterExit(dialog, () => { if(recovery.blocked()){delete dialog.dataset.motion;return;}dialog.close(); onClose(); });
  };
  return <dialog ref={ref} aria-labelledby={id} style={width?{width:'min('+width+'px, calc(100vw - 32px))'}:undefined} className={'modal'+(drawer?' drawer':'')+(scrollBody?' modal-scroll-body':'')} onCancel={event => { event.preventDefault(); dismiss(); }} onClick={event => { if (event.target === event.currentTarget) { const rect = event.currentTarget.getBoundingClientRect(); if (event.clientX < rect.left || event.clientX > rect.right || event.clientY < rect.top || event.clientY > rect.bottom) dismiss(); } }}><header className="card-header"><h2 id={id}>{title}</h2>{dismissible&&<Button variant="ghost" disabled={!!recovery.notice} onClick={dismiss}>关闭</Button>}</header><div className="modal-body" role={scrollBody?'region':undefined} aria-label={scrollBody?title+'内容':undefined} tabIndex={scrollBody?0:undefined}>{recovery.notice}{children}</div>{footer && <footer className="modal-footer">{footer}</footer>}</dialog>;
}
export function Drawer(props: Omit<Parameters<typeof Modal>[0], 'drawer'>) { return <Modal {...props} drawer />; }
export function Tooltip({ text, children }: { text: string; children: ReactNode }) {
  const id = useId(); const [dismissed, setDismissed] = useState(false);
  const [hovered, setHovered] = useState(false);
  useEffect(() => {
    if (!hovered) return;
    const dismiss = (event: KeyboardEvent) => { if (event.key === 'Escape') setDismissed(true); };
    document.addEventListener('keydown', dismiss);
    return () => document.removeEventListener('keydown', dismiss);
  }, [hovered]);
  return <span className="tooltip" tabIndex={0} aria-describedby={id} data-dismissed={dismissed || undefined} onKeyDown={event => { if (event.key === 'Escape') { event.stopPropagation(); setDismissed(true); } }} onBlur={() => setDismissed(false)} onMouseEnter={() => setHovered(true)} onMouseLeave={() => { setHovered(false); setDismissed(false); }}>{children}<span role="tooltip" id={id}>{text}</span></span>;
}
export function Dropdown({ label, items, trigger, className = '' }: { label: string; trigger?: ReactNode; className?: string; items: { label: string; action: () => void; disabled?: boolean }[] }) {
  const [open, setOpen] = useState(false); const id = useId();
  const root = useRef<HTMLDivElement>(null); const menu = useRef<HTMLDivElement>(null);
  const initialFocus = useRef<'first' | 'last'>('first');
  const cancelExit = useRef<(() => void) | undefined>(undefined);
  useLayoutEffect(() => {
    if (!open) return;
    const buttons = menu.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)');
    buttons?.[initialFocus.current === 'last' ? buttons.length - 1 : 0]?.focus();
    return () => cancelExit.current?.();
  }, [open]);
  const close = (restoreFocus: boolean, action?: () => void) => {
    if (!menu.current || menu.current.dataset.motion === 'exit') return;
    cancelExit.current = afterExit(menu.current, () => {
      setOpen(false);
      if (restoreFocus) root.current?.querySelector<HTMLButtonElement>('button')?.focus();
      action?.();
    });
  };
  return <div ref={root} className={'dropdown '+className} onBlur={event => { if (!event.currentTarget.contains(event.relatedTarget)) close(false); }} onKeyDown={event => {
    if (event.key === 'Escape' && open) { event.preventDefault(); event.stopPropagation(); close(true); }
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
    event.preventDefault();
    if (!open) { initialFocus.current = event.key === 'ArrowUp' || event.key === 'End' ? 'last' : 'first'; setOpen(true); return; }
    const buttons = Array.from(menu.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)') ?? []);
    const current = buttons.findIndex(button => button === document.activeElement);
    const next = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1 : (current + (event.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length;
    buttons[next]?.focus();
  }}><Button variant="secondary" aria-label={trigger?label:undefined} aria-expanded={open} aria-haspopup="menu" aria-controls={open ? id : undefined} onClick={() => { if (open) close(true); else { initialFocus.current = 'first'; setOpen(true); } }}>{trigger??label} <span aria-hidden="true">⌄</span></Button>{open && <div ref={menu} id={id} className="menu" role="menu" aria-label={label}>{items.map(item => <button type="button" role="menuitem" tabIndex={-1} key={item.label} disabled={item.disabled} onClick={() => close(true, item.action)}>{item.label}</button>)}</div>}</div>;
}
export function ContentLayout({ children, className = '' }: { children: ReactNode; className?: string }) {
  const location = useLocation(); const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    const element = ref.current; if (!element) return;
    element.classList.remove('route-enter');
    const frame = requestAnimationFrame(() => element.classList.add('route-enter'));
    return () => { cancelAnimationFrame(frame); element.classList.remove('route-enter'); };
  }, [location]);
  return <main ref={ref} id="main-content" className={'content-layout ' + className}>{children}</main>;
}
export function DetailLayout({ aside, children }: { aside?: ReactNode; children: ReactNode }) { return <div className={aside ? 'detail-layout' : 'stack'}><div className="stack">{children}</div>{aside && <aside>{aside}</aside>}</div>; }
