# FileFlow — asynchronous file processing service

[![Verify](https://github.com/Romanencocmd/file-processing-service/actions/workflows/ci.yml/badge.svg)](https://github.com/Romanencocmd/file-processing-service/actions/workflows/ci.yml)

FileFlow is a cloud-oriented FastAPI service for securely uploading images, documents, spreadsheets, PDFs, and structured data, processing them outside the web request, tracking progress, and returning private expiring download links.

## Implemented features

- Email-verified registration and JWT login with Argon2id password hashing
- Cloudflare Turnstile CAPTCHA with mandatory server-side token validation
- Single-use, SHA-256-hashed email verification tokens with expiry and secure resend
- Per-user file and notification isolation
- Size-limited multipart uploads with SHA-256 checksums
- File-extension and content-signature matching before object storage
- Redis-backed authentication, upload, retry, download, and delete rate limits
- Private MinIO or AWS S3-compatible object storage
- Redis-backed Celery task queue and result backend
- PostgreSQL metadata, progress, status, result metadata, and notifications
- Optional ClamAV network scanning before processing or download
- Image validation, EXIF normalization, resizing, and WebP, PNG, JPEG, GIF, BMP, TIFF, or PDF conversion
- Strict CSV, JSON, and XLSX validation with row limits, formula neutralization, and cross-format conversion
- PDF signature validation, page limits, metadata inspection, PDF report generation, and TXT or DOCX extraction
- UTF-8 TXT and Markdown conversion to normalized text, PDF, or DOCX
- DOCX validation and conversion to TXT, PDF, or a normalized DOCX
- ZIP-bomb, encrypted-file, macro, entry-count, and expanded-size checks for Office documents
- Retry, delete, status filtering, pagination, and processed/original download endpoints
- Short-lived presigned URLs and security response headers
- Docker Compose health checks, loopback-only published ports, read-only API/worker filesystems, and dropped Linux capabilities
- Automated processor, token, password, and ownership-isolation tests
- Responsive React and JavaScript workspace for authentication, uploads, live progress, downloads, and notifications

## Architecture

```mermaid
flowchart LR
    Client["React workspace"] -->|"CAPTCHA, JWT, multipart upload"| API["FastAPI"]
    API -->|"verification email"| Mail["SMTP provider / Mailpit"]
    API -->|"metadata"| DB[("PostgreSQL")]
    API -->|"private object"| S3[("MinIO / S3")]
    API -->|"task ID"| Redis[("Redis")]
    Redis --> Worker["Celery worker"]
    Worker --> Scanner["ClamAV"]
    Worker --> S3
    Worker --> DB
    Client -->|"poll status / notifications"| API
    API -->|"expiring signed URL"| Client
```

The API stores the upload and creates a queued database record. Celery performs the expensive validation and transformation, persists progress at stable milestones, writes the derived artifact to private storage, and creates a notification. The API never proxies completed file bytes; it returns a time-limited S3 signature.

## Project structure

```text
backend/
  app/
    main.py           HTTP API, upload limits, ownership checks, health endpoints
    models.py         Users, file assets, progress, results, and notifications
    storage.py        S3-compatible private storage and presigned downloads
    celery_app.py     Durable worker configuration
    tasks.py          Asynchronous scan/transform/notify workflow
    processing/       Image, PDF, Office, text, and structured-data processors
  tests/              Processor, security, and isolation tests
frontend/
  src/
    components/       Authentication, upload, files, notifications, and dialogs
    api/client.js      Error handling and authenticated API requests
    App.jsx            Session and workspace orchestration
  Dockerfile           Vite production build served through Nginx
docker-compose.yml    UI, API, worker, PostgreSQL, Redis, MinIO, ClamAV, and Mailpit
```

## Start with Docker Compose

Docker Desktop with Compose v2 is required.

```powershell
Copy-Item .env.example .env
```

Replace every placeholder password and `FILEFLOW_JWT_SECRET` in `.env`, then run:

```powershell
docker compose up --build
```

Services:

| Service | Address |
| --- | --- |
| React workspace | `http://127.0.0.1:5173` |
| API | `http://127.0.0.1:8002` |
| Swagger UI | `http://127.0.0.1:8002/docs` |
| Development email inbox | `http://127.0.0.1:8025` |
| MinIO S3 API | `http://127.0.0.1:9000` |
| MinIO console | `http://127.0.0.1:9001` |

PostgreSQL and Redis are intentionally not exposed to the host.

The frontend container serves the production Vite build and proxies `/api` to FastAPI, so browser credentials are not sent to a cross-origin API. JWT access tokens are issued only after email verification, kept in `sessionStorage`, and removed when the browser session ends or the token expires. Local verification messages appear in Mailpit.

Stop the platform without deleting data:

```powershell
docker compose down
```

To explicitly delete local development volumes:

```powershell
docker compose down --volumes
```

## Frontend development

The interface uses React 19, JavaScript, Vite, and Lucide icons. To run it with hot module replacement while the backend Compose services are available:

```powershell
cd frontend
npm install
npm run dev
```

Vite serves `http://127.0.0.1:5173` and proxies API requests to `http://127.0.0.1:8002`. Quality checks are:

```powershell
npm run lint
npm run build
```

## API workflow

### 1. Register and verify

The normal development workflow is:

1. Open the React workspace
2. Complete the Turnstile check and create an account
3. Open Mailpit at `http://127.0.0.1:8025`
4. Follow the single-use verification link
5. Sign in to receive a JWT

### 2. Upload

PowerShell 7 supports multipart form data through `-Form`:

```powershell
$headers = @{ Authorization = "Bearer $token" }
$upload = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8002/api/v1/files `
  -Headers $headers `
  -Form @{
    file = Get-Item .\example.csv
    target_format = "json"
  }
```

Conversion targets are allowlisted by source type:

| Source | Available outputs |
| --- | --- |
| JPEG, PNG, WebP, GIF, BMP, TIFF | WebP, PNG, JPEG, GIF, BMP, TIFF, PDF |
| PDF | PDF validation report, TXT, DOCX |
| CSV | Normalized CSV, JSON, XLSX |
| JSON objects | Normalized JSON, CSV, XLSX, TXT |
| XLSX | Normalized XLSX, CSV, JSON |
| TXT, Markdown | Normalized TXT, PDF, DOCX |
| DOCX | TXT, PDF, normalized DOCX |

### 3. Poll progress

```powershell
Invoke-RestMethod `
  -Uri "http://127.0.0.1:8002/api/v1/files/$($upload.id)" `
  -Headers $headers
```

Statuses are `queued`, `processing`, `completed`, and `failed`. Progress is persisted from 0 to 100 so it survives API restarts.

### 4. Create an expiring download link

```powershell
Invoke-RestMethod `
  -Uri "http://127.0.0.1:8002/api/v1/files/$($upload.id)/download?variant=processed" `
  -Headers $headers
```

The default link expires after 15 minutes. Set `FILEFLOW_S3_PUBLIC_ENDPOINT_URL` to the S3 address reachable by the browser; the internal Docker hostname cannot be used outside the Compose network.

## API surface

| Method | Route | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/auth/register` | Create an unverified account and send a verification email |
| `POST` | `/api/v1/auth/verify-email` | Redeem a single-use email verification token |
| `POST` | `/api/v1/auth/resend-verification` | Rotate and resend a verification token |
| `POST` | `/api/v1/auth/login` | Validate CAPTCHA and issue a JWT to a verified user |
| `GET` | `/api/v1/auth/me` | Read the current account |
| `POST` | `/api/v1/files` | Upload and queue a file with a validated conversion target |
| `GET` | `/api/v1/files` | List owned files with filtering and pagination |
| `GET` | `/api/v1/files/{id}` | Read progress and result metadata |
| `POST` | `/api/v1/files/{id}/retry` | Retry a safe failed file |
| `GET` | `/api/v1/files/{id}/download` | Create an original or processed signed URL |
| `DELETE` | `/api/v1/files/{id}` | Delete metadata and stored objects |
| `GET` | `/api/v1/notifications` | List completion and failure notifications |
| `POST` | `/api/v1/notifications/{id}/read` | Mark a notification read |
| `GET` | `/health/live` | Process liveness |
| `GET` | `/health/ready` | PostgreSQL, Redis, and storage readiness |

## Run unit tests without Docker

The unit tests do not require live cloud services.

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements-dev.txt
python -m ruff check app tests
python -m pytest -q
```

## Security model

- File ownership is derived from the validated JWT, never from an upload field.
- Database lookups scope every file and notification by the current user and return `404` across user boundaries.
- Object keys contain generated UUIDs under a server-selected user prefix; filenames cannot choose storage paths.
- Files remain private, and downloads are blocked until scanning is clean or explicitly disabled.
- Image, PDF, Office, text, and structured-data parsers enforce format-specific limits to reduce decompression, archive-expansion, page-count, row-count, and oversized-cell abuse.
- CSV and XLSX exports neutralize formula-prefixed cells, and Office inputs reject encrypted or macro-enabled archives.
- Conversion routes use explicit source/target allowlists; uploaded extensions cannot invoke arbitrary system converters.
- Authentication and sensitive file actions use Redis-backed fixed-window rate limits and fail closed if the rate-limit service is unavailable.
- Registration, login, and verification resends require a server-validated Cloudflare Turnstile token; client-only CAPTCHA results are never trusted.
- Verification tokens are random, stored only as SHA-256 hashes, expire after 30 minutes by default, rotate on resend, and are single-use.
- Unverified accounts cannot receive JWT access tokens, and successful resend responses do not confirm whether an account exists.
- JWT decoding pins `HS256` and requires issuer, audience, subject, timestamps, token ID, and token type.
- JWT sessions expire in the browser at the signed expiry time, and Argon2 hashes are upgraded automatically when hashing parameters change.
- Production startup rejects wildcard hosts/origins, insecure CORS origins, disabled virus scanning, automatic schema creation, and development secrets.
- Secrets are environment-only. `.env`, local databases, caches, and logs are ignored by Git.

## Production checklist

This is a strong learning project and deployable foundation, not a claim of complete security. Before processing real customer files:

- Replace automatic schema creation with Alembic migrations and test rollbacks.
- Configure a real authenticated SMTP provider, encrypted SMTP transport, SPF, DKIM, and DMARC.
- Create production Turnstile keys, restrict the widget to the production hostname, and keep the secret only in the backend secret manager.
- Use AWS IAM roles or workload identity instead of long-lived S3 keys.
- Use separate upload quarantine and clean buckets, object retention rules, encryption with managed keys, and lifecycle cleanup.
- Put the API behind TLS, a WAF, strict host/origin rules, request-rate limits, and centralized authentication throttling.
- Add refresh-token rotation or secure `HttpOnly` cookie sessions with CSRF protection.
- Move task retries and dead-letter handling into an explicit reliability policy; alert on stuck jobs and queue age.
- Set worker CPU, memory, file descriptor, process, and temporary-disk limits. Run high-risk converters in a stronger sandbox.
- Pin and scan container images by digest, generate an SBOM, sign images, and enable dependency/secret scanning.
- Centralize structured logs, metrics, traces, immutable audit events, backups, and restore drills.
- Review privacy, retention, deletion, and regional-storage requirements, and commission an independent security assessment.
