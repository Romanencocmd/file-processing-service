import { AlertTriangle, CheckCircle2, Info, X } from 'lucide-react'

export function Toasts({ items, onDismiss }) {
  return (
    <div className="toast-region" aria-live="polite" aria-label="Notifications">
      {items.map((item) => (
        <div className={`toast toast--${item.type}`} key={item.id}>
          {item.type === 'error' ? <AlertTriangle size={18} /> : item.type === 'success' ? <CheckCircle2 size={18} /> : <Info size={18} />}
          <span>{item.message}</span>
          <button type="button" onClick={() => onDismiss(item.id)} aria-label="Dismiss message"><X size={15} /></button>
        </div>
      ))}
    </div>
  )
}

export function ConfirmDialog({ item, onCancel, onConfirm, busy }) {
  if (!item) return null
  return (
    <div className="dialog-layer dialog-layer--confirm" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && !busy && onCancel()}>
      <section className="confirm-dialog" role="alertdialog" aria-modal="true" aria-labelledby="confirm-title" aria-describedby="confirm-description">
        <span className="confirm-dialog__icon"><AlertTriangle size={21} /></span>
        <h2 id="confirm-title">Delete this file?</h2>
        <p id="confirm-description"><strong>{item.original_name}</strong> and its processed result will be permanently removed</p>
        <div>
          <button className="secondary-button" type="button" onClick={onCancel} disabled={busy}>Cancel</button>
          <button className="danger-button" type="button" onClick={onConfirm} disabled={busy}>{busy ? 'Deleting' : 'Delete file'}</button>
        </div>
      </section>
    </div>
  )
}
