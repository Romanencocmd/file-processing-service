import { Download, FileCheck2, RefreshCw, ShieldCheck, Trash2, X } from 'lucide-react'
import {
  convertedFormat,
  formatBytes,
  formatDate,
  statusLabel,
  withoutTrailingDots,
} from '../utils/format.js'

function metadataEntries(metadata) {
  if (!metadata || typeof metadata !== 'object') return []
  return Object.entries(metadata).filter(([, value]) => ['string', 'number', 'boolean'].includes(typeof value))
}

export default function FileInspector({ file, onClose, onDownload, onRetry, onDelete }) {
  if (!file) return null
  const metadata = metadataEntries(file.result_metadata)
  return (
    <div className="dialog-layer" role="presentation" onMouseDown={(event) => event.target === event.currentTarget && onClose()}>
      <section className="file-inspector" role="dialog" aria-modal="true" aria-labelledby="file-inspector-title">
        <div className="inspector-header">
          <span className="inspector-file-icon"><FileCheck2 size={21} /></span>
          <div><p className="eyebrow">File details</p><h2 id="file-inspector-title">{file.original_name}</h2></div>
          <button className="icon-button" type="button" onClick={onClose} aria-label="Close file details"><X size={18} /></button>
        </div>

        <div className="inspector-status">
          <span className={`status-pill status-pill--${file.status}`}><i />{statusLabel(file.status)}</span>
          <span className={`scan-state scan-state--${file.virus_scan_status}`}><ShieldCheck size={14} />{statusLabel(file.virus_scan_status)}</span>
        </div>

        {['queued', 'processing'].includes(file.status) && (
          <div className="inspector-progress">
            <span><strong>Processing</strong><small>{file.progress}%</small></span>
            <div><i style={{ width: `${Math.max(file.progress, 3)}%` }} /></div>
          </div>
        )}

        {file.error_message && (
          <p className="inspector-error">{withoutTrailingDots(file.error_message)}</p>
        )}

        <dl className="details-list">
          <div><dt>Type</dt><dd>{file.processing_kind.toUpperCase()}</dd></div>
          <div><dt>Convert to</dt><dd>{convertedFormat(file).toUpperCase()}</dd></div>
          <div><dt>Size</dt><dd>{formatBytes(file.size_bytes)}</dd></div>
          <div><dt>Uploaded</dt><dd>{formatDate(file.created_at)}</dd></div>
          <div><dt>Completed</dt><dd>{formatDate(file.completed_at)}</dd></div>
          {file.result_name && <div><dt>Result</dt><dd>{file.result_name}</dd></div>}
          <div className="details-list__wide"><dt>SHA-256 checksum</dt><dd className="checksum">{file.checksum_sha256}</dd></div>
          {metadata.map(([key, value]) => (
            <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{String(value)}</dd></div>
          ))}
        </dl>

        <div className="inspector-actions">
          {file.status === 'completed' && (
            <button className="primary-button" type="button" onClick={() => onDownload(file, 'processed')}><Download size={16} />Download result</button>
          )}
          {['clean', 'skipped'].includes(file.virus_scan_status) && (
            <button className="secondary-button" type="button" onClick={() => onDownload(file, 'original')}><Download size={16} />Original</button>
          )}
          {file.status === 'failed' && file.virus_scan_status !== 'infected' && (
            <button className="secondary-button" type="button" onClick={() => onRetry(file)}><RefreshCw size={16} />Retry</button>
          )}
          {file.status !== 'processing' && (
            <button className="danger-button" type="button" onClick={() => onDelete(file)}><Trash2 size={16} />Delete</button>
          )}
        </div>
      </section>
    </div>
  )
}
