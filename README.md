# FileFlow — asynchronous file processing service

FileFlow is a cloud-oriented FastAPI service for securely uploading images, PDFs, and CSV files, processing them outside the web request, tracking progress, and returning private expiring download links.

## Implemented features

- JWT registration and login with Argon2id password hashing
- Per-user file and notification isolation
- Size-limited multipart uploads with SHA-256 checksums
- Private MinIO or AWS S3-compatible object storage
- Redis-backed Celery task queue and result backend
- PostgreSQL metadata, progress, status, result metadata, and notifications
- Optional ClamAV network scanning before processing or download
- Image validation, EXIF normalization, resizing, and WebP conversion
- Strict CSV validation, UTF-8 normalization, row limits, and formula-cell warnings
- PDF signature validation, page limits, metadata inspection, and PDF report generation
- Retry, delete, status filtering, pagination, and processed/original download endpoints
- Short-lived presigned URLs and security response headers
- Docker Compose health checks and non-root API/worker containers
- Automated processor, token, password, and ownership-isolation tests

## Architecture

```mermaid
flowchart LR
    Client["API client"] -->|"JWT + multipart upload"| API["FastAPI"]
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
    processing/       Image, PDF, and CSV processors
  tests/              Processor, security, and isolation tests
docker-compose.yml    API, worker, PostgreSQL, Redis, MinIO, and ClamAV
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
| API | `http://127.0.0.1:8002` |
| Swagger UI | `http://127.0.0.1:8002/docs` |
| MinIO S3 API | `http://127.0.0.1:9000` |
| MinIO console | `http://127.0.0.1:9001` |

PostgreSQL and Redis are intentionally not exposed to the host.

Stop the platform without deleting data:

```powershell
docker compose down
```

To explicitly delete local development volumes:

```powershell
docker compose down --volumes
```

## API workflow

### 1. Register

```powershell
$account = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8002/api/v1/auth/register `
  -ContentType application/json `
  -Body '{"email":"developer@example.com","password":"CloudFiles!2026"}'
$token = $account.access_token
```

### 2. Upload

PowerShell 7 supports multipart form data through `-Form`:

```powershell
$headers = @{ Authorization = "Bearer $token" }
$upload = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8002/api/v1/files `
  -Headers $headers `
  -Form @{ file = Get-Item .\example.csv }
```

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
| `POST` | `/api/v1/auth/register` | Create an account and receive a JWT |
| `POST` | `/api/v1/auth/login` | Authenticate |
| `GET` | `/api/v1/auth/me` | Read the current account |
| `POST` | `/api/v1/files` | Upload and queue a file |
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
- Image, PDF, and CSV parsers enforce format-specific limits to reduce decompression, page-count, row-count, and oversized-cell abuse.
- JWT decoding pins `HS256` and requires issuer, audience, subject, timestamps, token ID, and token type.
- Secrets are environment-only. `.env`, local databases, caches, and logs are ignored by Git.

## Production checklist

This is a strong learning project and deployable foundation, not a claim of complete security. Before processing real customer files:

- Replace automatic schema creation with Alembic migrations and test rollbacks.
- Use AWS IAM roles or workload identity instead of long-lived S3 keys.
- Use separate upload quarantine and clean buckets, object retention rules, encryption with managed keys, and lifecycle cleanup.
- Put the API behind TLS, a WAF, strict host/origin rules, request-rate limits, and centralized authentication throttling.
- Add refresh-token rotation or secure `HttpOnly` cookie sessions with CSRF protection.
- Move task retries and dead-letter handling into an explicit reliability policy; alert on stuck jobs and queue age.
- Set worker CPU, memory, file descriptor, process, and temporary-disk limits. Run high-risk converters in a stronger sandbox.
- Pin and scan container images by digest, generate an SBOM, sign images, and enable dependency/secret scanning.
- Centralize structured logs, metrics, traces, immutable audit events, backups, and restore drills.
- Review privacy, retention, deletion, and regional-storage requirements, and commission an independent security assessment.
