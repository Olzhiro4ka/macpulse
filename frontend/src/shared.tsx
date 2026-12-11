import { useEffect, useRef } from 'react';
import type { ReactNode } from 'react';

export function Meter({ value, label }: { value: number; label: string }) {
  const bounded = Math.min(100, Math.max(0, value));
  return <div className="meter" role="meter" aria-label={label} aria-valuenow={bounded} aria-valuemin={0} aria-valuemax={100}>
    <span style={{ width: `${bounded}%` }} />
  </div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}

export function Problem({ children }: { children: ReactNode }) {
  return <p role="alert" className="error">{children}</p>;
}

export function Confirm({ title, children, busy, onCancel, onConfirm, confirmLabel }: {
  title: string; children: ReactNode; busy: boolean; onCancel: () => void;
  onConfirm: () => void; confirmLabel: string;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const cancel = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    cancel.current?.focus();
    return () => element?.close();
  }, []);
  return <dialog ref={dialog} aria-labelledby="confirm-title" onCancel={event => {
    event.preventDefault();
    if (!busy) onCancel();
  }}>
    <h2 id="confirm-title">{title}</h2>
    <div>{children}</div>
    <div className="actions">
      <button ref={cancel} disabled={busy} onClick={onCancel}>Отмена</button>
      <button className="danger" disabled={busy} onClick={onConfirm}>{busy ? 'Выполняется…' : confirmLabel}</button>
    </div>
  </dialog>;
}
