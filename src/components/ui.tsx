import { useEffect, useRef, cloneElement, isValidElement, type ReactNode, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { X, Inbox, LoaderCircle, ArrowLeft, Menu } from 'lucide-react';
import { useStore } from '../context/StoreContext';
import { SearchInput } from './SearchInput';

export { SearchInput as SearchBox } from './SearchInput';
export { ConfirmationDialog as Confirm } from './ConfirmationDialog';
export { Notification } from './Notification';
export { LoadingState } from './LoadingState';
export { DataTable } from './DataTable';

export function Modal({
  title,
  children,
  onClose,
  wide = false,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
  wide?: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const closeRef = useRef(onClose);
  closeRef.current = onClose;

  useEffect(() => {
    const old = document.activeElement as HTMLElement;
    ref.current?.focus();
    const key = (e: KeyboardEvent) => {
      if (e.key === 'Escape') closeRef.current();
      if (e.key === 'Tab') {
        const elements = ref.current?.querySelectorAll<HTMLElement>(
          'button:not(:disabled),input:not(:disabled),select:not(:disabled),textarea:not(:disabled),[tabindex="0"]'
        );
        if (!elements?.length) return;
        const first = elements[0];
        const last = elements[elements.length - 1];
        if (e.shiftKey && (document.activeElement === first || document.activeElement === ref.current)) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };
    document.addEventListener('keydown', key);
    return () => {
      document.removeEventListener('keydown', key);
      old?.focus();
    };
  }, []);

  return (
    <div className="modal-backdrop">
      <div
        className={`modal ${wide ? 'wide' : ''}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        tabIndex={-1}
        ref={ref}
      >
        <header>
          <h2>{title}</h2>
          <button type="button" className="icon-button" onClick={onClose} aria-label="Close dialog">
            <X />
          </button>
        </header>
        {children}
      </div>
    </div>
  );
}

export function Field({
  label,
  children,
  hint,
}: {
  label: string;
  children: ReactNode;
  hint?: string;
}) {
  const control =
    isValidElement<Record<string, any>>(children) &&
    typeof children.type === 'string' &&
    ['input', 'select', 'textarea'].includes(children.type) &&
    !children.props['aria-label']
      ? cloneElement(children, { 'aria-label': label })
      : children;

  return (
    <label className="field">
      <span>{label}</span>
      {control}
      {hint && <small>{hint}</small>}
    </label>
  );
}

export function Empty({
  title = 'No records yet',
  text = 'Your records will appear here.',
  action,
}: {
  title?: string;
  text?: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty">
      <Inbox size={40} />
      <h3>{title}</h3>
      <p>{text}</p>
      {action}
    </div>
  );
}

export function Page({
  title,
  subtitle,
  actions,
  children,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
}) {
  const navigate = useNavigate();
  const { setMenuOpen } = useStore();
  return (
    <div className="management-page">
      <div className="page-heading">
        <div>
          <div className="page-nav-pills">
            <button type="button" className="button" onClick={() => navigate('/')}>
              <ArrowLeft size={15} />
              POS
            </button>
            <button type="button" className="button" onClick={() => setMenuOpen(true)}>
              <Menu size={15} />
              Menu
            </button>
          </div>
          <h1>{title}</h1>
          {subtitle && <p>{subtitle}</p>}
        </div>
        <div className="toolbar">{actions}</div>
      </div>
      {children}
    </div>
  );
}

export function Badge({ children, tone = '' }: { children: ReactNode; tone?: string }) {
  return <span className={`badge ${tone}`}>{children}</span>;
}

export function Submit({ children = 'Save changes' }: { children?: ReactNode }) {
  const { busy } = useStore();
  return (
    <button className="button primary" type="submit" disabled={busy}>
      {busy ? <LoaderCircle className="spin" size={18} /> : null}
      {children}
    </button>
  );
}

export function Form({
  children,
  onSubmit,
  className = '',
}: {
  children: ReactNode;
  onSubmit: (data: FormData) => Promise<any>;
  className?: string;
}) {
  const { notify } = useStore();
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    try {
      await onSubmit(new FormData(e.currentTarget));
    } catch (err) {
      notify(err instanceof Error ? err.message : String(err), true);
    }
  }
  return (
    <form className={className} onSubmit={submit}>
      {children}
    </form>
  );
}
