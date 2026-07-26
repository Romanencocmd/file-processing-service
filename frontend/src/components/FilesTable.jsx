import {
  Download,
  FileArchive,
  FileImage,
  FileJson,
  FileSpreadsheet,
  FileText,
  MoreHorizontal,
  RefreshCw,
  Search,
  ShieldCheck,
  Trash2,
} from 'lucide-react'
import { convertedFormat, formatBytes, formatDate, statusLabel } from '../utils/format.js'

const FILTERS = [
  ['all', 'All'],
  ['queued', 'Queued'],
  ['processing', 'Processing'],
  ['completed', 'Completed'],
  ['failed', 'Failed'],
]

function KindIcon({ kind }) {
  if (kind === 'image') return <FileImage size={19} />
  if (kind === 'pdf') return <FileArchive size={19} />
  if (kind === 'json') return <FileJson size={19} />
  if (['text', 'document'].includes(kind)) return <FileText size={19} />
  return <FileSpreadsheet size={19} />
}

function Status({ file }) {
  return (
    <div className="file-status">
      <span className={`status-pill status-pill--${file.status}`}><i />{statusLabel(file.status)}</span>
      {['queued', 'processing'].includes(file.status) && (
        <span className="file-progress" aria-label={`${file.progress} percent`}>
          <span style={{ width: `${Math.max(file.progress, 3)}%` }} />
        </span>
      )}
    </div>
  )
}

function FileActions({ file, onInspect, onDownload, onRetry, onDelete }) {
  return (
    <div className="file-actions" onClick={(event) => event.stopPropagation()}>
      {file.status === 'completed' && (
        <button type="button" onClick={() => onDownload(file, 'processed')} title="Download processed file" aria-label={`Download processed ${file.original_name}`}>
          <Download size={16} />
        </button>
      )}
      {file.status === 'failed' && file.virus_scan_status !== 'infected' && (
        <button type="button" onClick={() => onRetry(file)} title="Retry processing" aria-label={`Retry ${file.original_name}`}>
          <RefreshCw size={16} />
        </button>
      )}
      <button type="button" onClick={() => onInspect(file)} title="View details" aria-label={`View details for ${file.original_name}`}>
        <MoreHorizontal size={17} />
      </button>
      {file.status !== 'processing' && (
        <button className="danger-action" type="button" onClick={() => onDelete(file)} title="Delete file" aria-label={`Delete ${file.original_name}`}>
          <Trash2 size={16} />
        </button>
      )}
    </div>
  )
}

export default function FilesTable({
  files,
  filter,
  onFilterChange,
  search,
  onSearchChange,
  onInspect,
  onDownload,
  onRetry,
  onDelete,
  compact = false,
  onViewAll,
}) {
  const visible = compact
    ? files
    : files
        .filter((file) => filter === 'all' || file.status === filter)
        .filter((file) => file.original_name.toLowerCase().includes(search.trim().toLowerCase()))
  const displayFiles = compact ? visible.slice(0, 6) : visible

  return (
    <section className={`files-section${compact ? ' files-section--compact' : ''}`}>
      <div className="section-heading files-heading">
        <div>
          <p className="eyebrow">Processing history</p>
          <h2>{compact ? 'Recent files' : 'All files'}</h2>
        </div>
        {compact && files.length > 6 && (
          <button className="text-button" type="button" onClick={onViewAll}>View all files</button>
        )}
      </div>

      {!compact && (
        <div className="file-toolbar">
          <div className="filter-tabs" role="group" aria-label="Filter files by status">
            {FILTERS.map(([value, label]) => (
              <button
                type="button"
                key={value}
                className={filter === value ? 'is-active' : ''}
                onClick={() => onFilterChange(value)}
              >
                {label}
                <span>{value === 'all' ? files.length : files.filter((file) => file.status === value).length}</span>
              </button>
            ))}
          </div>
          <label className="search-field">
            <Search size={16} />
            <input
              type="search"
              value={search}
              onChange={(event) => onSearchChange(event.target.value)}
              placeholder="Search files"
              aria-label="Search files"
            />
          </label>
        </div>
      )}

      {displayFiles.length === 0 ? (
        <div className="empty-files">
          <span><FileSpreadsheet size={22} /></span>
          <h3>{files.length === 0 ? 'No files yet' : 'No matching files'}</h3>
          <p>{files.length === 0 ? 'Upload your first file to start the pipeline' : 'Try a different status or search term'}</p>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="files-table">
            <thead>
              <tr><th>File</th><th>Status</th><th>Security</th><th>Size</th><th>Added</th><th><span className="visually-hidden">Actions</span></th></tr>
            </thead>
            <tbody>
              {displayFiles.map((file) => (
                <tr key={file.id} onClick={() => onInspect(file)}>
                  <td data-label="File">
                    <div className="file-identity">
                      <span className={`kind-icon kind-icon--${file.processing_kind}`}><KindIcon kind={file.processing_kind} /></span>
                      <span>
                        <strong title={file.original_name}>{file.original_name}</strong>
                        <small>
                          {file.processing_kind.toUpperCase()} → {convertedFormat(file).toUpperCase()}
                        </small>
                      </span>
                    </div>
                  </td>
                  <td data-label="Status"><Status file={file} /></td>
                  <td data-label="Security">
                    <span className={`scan-state scan-state--${file.virus_scan_status}`}>
                      <ShieldCheck size={14} /> {statusLabel(file.virus_scan_status)}
                    </span>
                  </td>
                  <td data-label="Size" className="muted-cell">{formatBytes(file.size_bytes)}</td>
                  <td data-label="Added" className="muted-cell">{formatDate(file.created_at)}</td>
                  <td><FileActions file={file} onInspect={onInspect} onDownload={onDownload} onRetry={onRetry} onDelete={onDelete} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
