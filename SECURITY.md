# Security policy

Do not report vulnerabilities in public issues. Use a [private GitHub security advisory](https://github.com/Romanencocmd/file-processing-service/security/advisories/new) and include reproduction steps, the affected endpoint or worker stage, and the possible data exposure.

Never include real files, access tokens, database passwords, MinIO credentials, or presigned URLs in a report.

The API is the ownership boundary: every file and notification query must include the authenticated user ID. Stored objects are private and use generated keys rather than user-controlled paths. Downloads are delivered through short-lived presigned URLs only after virus scanning is complete.

This repository is a development foundation, not a guarantee of production security. Review the production checklist in `README.md` before handling untrusted or regulated data.
