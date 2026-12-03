# Security, Architecture, and UI Remediation Report

## 1. Overview
This document details the security, data-integrity, performance, infrastructure, and user-experience fixes implemented across the Mazdoori platform. Every change follows OWASP ASVS / Top 10 guidelines and REST API best practices.

---

## 2. Critical Security Fixes

### 2.1 Account Takeover in `/userauth/check_phone` (OWASP A07: Identification and Authentication Failures)
- **Root Cause**: `POST /userauth/check_phone` previously queried `users` by phone number and immediately returned a signed JWT `access_token` whenever the phone existed in the database, bypassing OTP verification completely. Any attacker knowing a registered phone number could impersonate that user.
- **Fix**:
  - `POST /userauth/check_phone` now **never** issues a JWT. It unconditionally initiates OTP delivery via `sendotp()` and returns `{ message, phone, is_registered }` with `Cache-Control: no-store`.
  - Added `POST /userauth/verify-login` to authenticate existing users only after verifying a valid OTP.
  - Updated `POST /userauth/verify-register` to return `409 Conflict` if an already-registered phone attempts re-registration.
  - Updated frontend (`Login.jsx`, `OTP.jsx`, `api.js`) so returning users complete OTP verification before receiving a session token.

### 2.2 OTP Generation, Storage, Rate Limiting, and Logging (OWASP A02, A07, A09)
- **Root Cause**:
  - OTPs were stored in a process-local Python dictionary (`OTP_STORE`), losing state on server restart and failing across multiple Uvicorn workers.
  - OTPs were generated with `random.randint()`, which uses a non-cryptographic PRNG (Mersenne Twister).
  - There was no verification attempt limit (enabling brute-force of 6-digit OTPs) and no resend rate limit (enabling SMS flooding).
  - Plaintext phone numbers and full TextBee API responses were printed to stdout.
- **Fix**:
  - **Database Persistence (`app/models/otp.py`)**: Created the `otp_records` table to store OTP state across restarts and worker processes.
  - **Cryptographic Randomness (`app/utils/otp_service.py`)**: Replaced `random` with `secrets.choice("0123456789")`.
  - **Hashed OTP Storage & Constant-Time Comparison**: OTPs are stored as HMAC-SHA256 digests (`_hash_otp`) and verified using `hmac.compare_digest()` to prevent timing attacks and plaintext exposure in the database.
  - **Brute-Force & Flood Protection**: Enforced `MAX_OTP_ATTEMPTS = 5` (invalidating the OTP on the 5th failure and returning `429 Too Many Requests`), a 60-second resend cooldown (`OTP_RESEND_COOLDOWN_SECONDS`), and a 5-request-per-15-minute window (`OTP_MAX_SENDS_PER_WINDOW`), returning HTTP `429` with `Retry-After`.
  - **Sanitized Logging**: Replaced `print()` statements with Python `logging`, masking phone numbers (e.g., `******3210`) and never logging OTP codes or raw third-party API payloads.

---

## 3. Data Integrity, Performance, and Lifecycle Fixes

### 3.1 Geospatial Job Search Scalability & Filtering (`app/routes/JobMatchingLogic.py`)
- **Root Cause**: `find_jobs` executed `db.query(Job).all()`, loading the entire `jobs` table into Python memory, and returned expired or already-filled jobs.
- **Fix**:
  - Added `compute_bounding_box()` to calculate `min_lat/max_lat/min_lon/max_lon` for the 5 km radius and filter candidates in SQL using indexed `latitude` and `longitude` columns (`ix_jobs_lat_lon`).
  - Added `end_date` (`Job.end_date`, indexed) computed at job creation (`start_date + duration_days - 1`) and excluded expired jobs (`end_date < today`) in SQL.
  - Excluded full jobs in SQL via an aggregated `APPROVED` count subquery (`approved_count < Job.required_workers`).
  - Sorted matched jobs by exact Haversine distance and included `distance_km` and `spots_remaining` in the response.

### 3.2 Database-Level Uniqueness & Non-Overlapping Booking Constraints
- **Root Cause**: Duplicate job applications and overlapping worker bookings were only checked in Python application code, leaving race conditions open under concurrent requests.
- **Fix**:
  - Added `UniqueConstraint("job_id", "worker_id", name="uq_job_worker_application")` and non-nullable foreign keys on `JobApplication` (`app/models/job_applications.py`).
  - Added `UniqueConstraint("worker_id", "job_id", name="uq_worker_job_availability")` and a PostgreSQL `EXCLUDE USING gist (worker_id WITH =, daterange(start_date, end_date, '[]') WITH &&)` constraint (using `btree_gist`) on `WorkerAvailability` (`app/models/worker_availability.py` and Alembic migration).
  - Locked the worker row (`with_for_update()`) in `apply_for_job` and handled `sqlalchemy.exc.IntegrityError` with rollback and `409 Conflict`.

### 3.3 Application State Machine, Capacity Checks, and Availability Release (`app/routes/JobApplicationStatusUpdation.py`)
- **Root Cause**: `update_job_application_status` allowed arbitrary status transitions, did not check `required_workers` before approving, and never deleted `WorkerAvailability` when rejecting an application.
- **Fix**:
  - **Strict State Machine**: Only `pending -> approved` and `pending -> rejected` transitions are permitted. Attempting to mutate an `approved`/`rejected` application returns `409 Conflict`; attempting to set status back to `pending` returns `400 Bad Request`.
  - **Capacity Enforcement**: Locked the `Job` and `JobApplication` rows (`with_for_update()`), verified the job is not expired, and rejected approvals with `409 Conflict` once `approved_count >= job.required_workers`.
  - **Availability Release**: Rejecting an application now deletes the worker's `WorkerAvailability` record for that job, immediately freeing those dates for other jobs.

---

## 4. Infrastructure, CORS, Migrations, and Containerization
- **CORS & Security Headers (`main.py`)**: Replaced `allow_origins=["*"]` with `ALLOWED_ORIGINS` environment configuration (defaulting to local Vite origins), restricted `allow_methods` and `allow_headers`, and added OWASP response headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`).
- **Alembic-Only Schema Management**: Removed `Base.metadata.create_all(bind=engine)` from `main.py` and added Alembic migration `alembic/versions/20261125_security_and_constraints.py` (`security_and_constraints_001`).
- **Containerization**: Added backend `Dockerfile` (non-root user, Alembic migration on startup, `/health` check), frontend multi-stage `app-frontend/Dockerfile` + `nginx.conf`, `.dockerignore`, and `docker-compose.yml`.

---

## 5. UI/UX Revamp (`app-frontend/`)
- **Secure & Complete Auth Flow**: Updated `Welcome.jsx`, `LocationPrompt.jsx`, `Login.jsx`, and `OTP.jsx` to support 6-digit OTPs, a 60-second resend cooldown timer, direct login for returning users, and clear error banners.
- **Actionable Dashboards**:
  - `WorkerDashboard.jsx` now displays exact `distance_km`, `spots_remaining`, and inline conflict/error feedback.
  - `FarmerDashboard.jsx` displays `Hired: X / Y`, `Full`/`Expired` badges, capacity error alerts in the Applicants sheet, a step indicator in the Job Creation modal, and a working Profile drawer.

---

## 6. Automated Test Suite (`tests/`)
- **Unit Tests (`tests/test_unit.py`)**: Cryptographic OTP generation, HMAC hashing, expiry, 5-attempt lockout, cooldown rate limiting, log PII redaction, Haversine/bounding box math, and JWT lifecycle.
- **Integration Tests (`tests/test_integration.py`)**: End-to-end Farmer/Worker job lifecycle, RBAC/ownership checks, CORS, and OWASP security headers.
- **Regression Tests (`tests/test_regression.py`)**: Dedicated tests guarding every fixed vulnerability and concurrency/lifecycle bug.
