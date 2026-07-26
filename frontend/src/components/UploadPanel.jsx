import { useRef, useState } from 'react'
import {
  ArrowUp,
  FileArchive,
  FileJson,
  FileSpreadsheet,
  FileText,
  Image,
  ShieldCheck,
  X,
} from 'lucide-react'
import { formatBytes } from '../utils/format.js'
import FormatSelect from './FormatSelect.jsx'

const MAX_UPLOAD_BYTES = 25 * 1024 * 1024
const EXTENSIONS = [
  'jpg',
  'jpeg',
  'png',
  'webp',
  'gif',
  'bmp',
  'tif',
  'tiff',
  'pdf',
  'csv',
  'json',
  'xlsx',
  'txt',
  'md',
  'docx',
]
const CONVERSION_OPTIONS = {
  image: [
    { value: 'webp', label: 'WebP', detail: 'Optimized web image' },
    { value: 'png', label: 'PNG', detail: 'Lossless image' },
    { value: 'jpeg', label: 'JPEG', detail: 'Compact photo' },
    { value: 'gif', label: 'GIF', detail: 'Widely compatible image' },
    { value: 'bmp', label: 'BMP', detail: 'Uncompressed bitmap' },
    { value: 'tiff', label: 'TIFF', detail: 'High-quality image' },
    { value: 'pdf', label: 'PDF', detail: 'Single-page document' },
  ],
  pdf: [
    { value: 'pdf', label: 'PDF report', detail: 'Validation summary' },
    { value: 'txt', label: 'Plain text', detail: 'Extract readable text' },
    { value: 'docx', label: 'DOCX', detail: 'Editable extracted text' },
  ],
  csv: [
    { value: 'csv', label: 'Clean CSV', detail: 'Validated and normalized' },
    { value: 'json', label: 'JSON', detail: 'Array of row objects' },
    { value: 'xlsx', label: 'XLSX', detail: 'Excel workbook' },
  ],
  json: [
    { value: 'json', label: 'Clean JSON', detail: 'Validated row objects' },
    { value: 'csv', label: 'CSV', detail: 'Spreadsheet-compatible data' },
    { value: 'xlsx', label: 'XLSX', detail: 'Excel workbook' },
    { value: 'txt', label: 'Plain text', detail: 'Readable formatted data' },
  ],
  spreadsheet: [
    { value: 'xlsx', label: 'Clean XLSX', detail: 'Normalized workbook' },
    { value: 'csv', label: 'CSV', detail: 'First worksheet as rows' },
    { value: 'json', label: 'JSON', detail: 'First worksheet as objects' },
  ],
  text: [
    { value: 'txt', label: 'Plain text', detail: 'Normalized UTF-8 text' },
    { value: 'pdf', label: 'PDF', detail: 'Shareable document' },
    { value: 'docx', label: 'DOCX', detail: 'Editable document' },
  ],
  document: [
    { value: 'txt', label: 'Plain text', detail: 'Extract document text' },
    { value: 'pdf', label: 'PDF', detail: 'Shareable document' },
    { value: 'docx', label: 'Clean DOCX', detail: 'Normalized document' },
  ],
}

function fileKind(name) {
  if (/\.(jpg|jpeg|png|webp|gif|bmp|tif|tiff)$/i.test(name)) return 'image'
  if (/\.pdf$/i.test(name)) return 'pdf'
  if (/\.json$/i.test(name)) return 'json'
  if (/\.xlsx$/i.test(name)) return 'spreadsheet'
  if (/\.(txt|md)$/i.test(name)) return 'text'
  if (/\.docx$/i.test(name)) return 'document'
  return 'csv'
}

function fileIcon(name) {
  if (/\.(jpg|jpeg|png|webp|gif|bmp|tif|tiff)$/i.test(name)) return <Image size={23} />
  if (/\.pdf$/i.test(name)) return <FileArchive size={23} />
  if (/\.json$/i.test(name)) return <FileJson size={23} />
  if (/\.(csv|xlsx)$/i.test(name)) return <FileSpreadsheet size={23} />
  return <FileText size={23} />
}

function validateFile(file) {
  if (!file) return 'Choose a file to continue'
  const extension = file.name.split('.').pop()?.toLowerCase()
  if (!EXTENSIONS.includes(extension)) {
    return 'Use a supported image, PDF, Office, JSON, CSV, Markdown, or text file'
  }
  if (file.size === 0) return 'The selected file is empty'
  if (file.size > MAX_UPLOAD_BYTES) return 'The file exceeds the 25 MB upload limit'
  return ''
}

export default function UploadPanel({ onUpload, uploading }) {
  const inputRef = useRef(null)
  const [selected, setSelected] = useState(null)
  const [targetFormat, setTargetFormat] = useState('')
  const [dragging, setDragging] = useState(false)
  const [error, setError] = useState('')

  function chooseFile(file) {
    const validationError = validateFile(file)
    setError(validationError)
    setSelected(validationError ? null : file)
    setTargetFormat(validationError || !file ? '' : CONVERSION_OPTIONS[fileKind(file.name)][0].value)
  }

  function clearSelection() {
    setSelected(null)
    setTargetFormat('')
    setError('')
    if (inputRef.current) inputRef.current.value = ''
  }

  async function submit() {
    const validationError = validateFile(selected)
    if (validationError) {
      setError(validationError)
      return
    }
    const succeeded = await onUpload(selected, targetFormat)
    if (succeeded) {
      clearSelection()
    }
  }

  const options = selected ? CONVERSION_OPTIONS[fileKind(selected.name)] : []

  return (
    <section className="upload-panel">
      <div className="section-heading">
        <div><p className="eyebrow">New conversion job</p><h2>Upload &amp; convert</h2></div>
        <span className="secure-label"><ShieldCheck size={15} /> Private &amp; scanned</span>
      </div>

      <input
        ref={inputRef}
        className="visually-hidden"
        type="file"
        accept=".jpg,.jpeg,.png,.webp,.gif,.bmp,.tif,.tiff,.pdf,.csv,.json,.xlsx,.txt,.md,.docx"
        onChange={(event) => chooseFile(event.target.files?.[0])}
      />

      {!selected ? (
        <button
          type="button"
          className={`dropzone${dragging ? ' is-dragging' : ''}`}
          onClick={() => inputRef.current?.click()}
          onDragEnter={(event) => { event.preventDefault(); setDragging(true) }}
          onDragOver={(event) => event.preventDefault()}
          onDragLeave={(event) => { event.preventDefault(); setDragging(false) }}
          onDrop={(event) => {
            event.preventDefault()
            setDragging(false)
            chooseFile(event.dataTransfer.files?.[0])
          }}
        >
          <span className="dropzone__icon"><ArrowUp size={22} /></span>
          <strong>Drop a file here</strong>
          <span>or click to choose from your computer</span>
          <small>Images, PDF, Office, JSON, CSV, or text · up to 25 MB</small>
        </button>
      ) : (
        <div className="selected-file">
          <span className="selected-file__icon">{fileIcon(selected.name)}</span>
          <span className="selected-file__copy">
            <strong title={selected.name}>{selected.name}</strong>
            <small>{formatBytes(selected.size)} · Ready to upload</small>
          </span>
          <button
            className="icon-button"
            type="button"
            onClick={clearSelection}
            aria-label="Remove selected file"
            disabled={uploading}
          >
            <X size={17} />
          </button>
          <div className="selected-file__conversion">
            <label>
              <span>Convert to</span>
              <FormatSelect
                options={options}
                value={targetFormat}
                onChange={setTargetFormat}
                disabled={uploading}
              />
            </label>
            <button className="primary-button" type="button" onClick={submit} disabled={uploading}>
              {uploading ? 'Uploading' : `Convert to ${targetFormat.toUpperCase()}`}
            </button>
          </div>
        </div>
      )}
      {error && <p className="upload-error" role="alert">{error}</p>}
      <p className="upload-note">
        Conversions run in an isolated worker after malware scanning, with expiring result links
      </p>
    </section>
  )
}
