# Role-Based Access Control (RBAC) & Security Architecture

Implemented in `backend/app/core/security.py` and `backend/app/api/routes/auth.py`.

> **Phase 8.1 Security & Account Identity:** Authentication identities (`user_accounts`,
> Argon2id password hashes via `argon2-cffi`, token revocation via `revoked_tokens`) are stored
> separately from clinical profile tables (`patients`, `physiotherapists`). Before handling real
> patient PII/PHI in production, connect an enterprise OIDC/OAuth2 provider with MFA, TLS
> termination, email delivery for password recovery, and a rotated high-entropy `AUTH_SECRET_KEY`.
> `AUTH_ENFORCE=true` is enabled in `.env` and `.env.example`.

## Roles & Principal Scope

| Role | `actor_id` | Scope & Permissions |
|------|-----------|---------------------|
| `patient` | `patients.id` | Read/update own patient record, read own sessions/samples/metrics/baseline/anomalies/predictions, log own symptoms, trigger own session processing. Blocked (`403`) from other patients, physiotherapist caseloads, device registration, and anomaly review triage. |
| `physiotherapist` | `physiotherapists.id` | Read own caseload (`GET /physiotherapists/{id}/patients`), read/process/compare/review anomalies/generate forecasts for **actively assigned** patients only. Blocked (`403`) from unassigned patients, other physiotherapists' caseloads, and creating new physiotherapist accounts. |
| `admin` | `None` | Full access across patients, physiotherapists, assignments, devices, and analytics. |

## Environment Configuration

- `AUTH_ENFORCE` (default `false` in `.env.example` for local developer convenience):
  - When `true`, any request without a valid `Authorization: Bearer <token>` to protected routes
    returns `401 Unauthorized` (health probes `/health`, `/health/ready`, and `/auth/token` stay
    accessible).
  - Even when `AUTH_ENFORCE=false`, any supplied `Authorization: Bearer <token>` is **always**
    cryptographically verified and strictly enforced.
- `AUTH_SECRET_KEY`: HMAC-SHA256 signing secret.
- `AUTH_TOKEN_TTL_MINUTES`: token lifetime (default `480` minutes).

## Endpoint Authorization Matrix

| Endpoint Group | `patient` | `physiotherapist` | `admin` |
|---|---|---|---|
| `GET /health`, `GET /health/ready`, `POST /auth/token` | Open | Open | Open |
| `GET /auth/me` | Self | Self | Self |
| `POST /patients`, `POST /assignments`, `POST /devices` | `403` | Allowed | Allowed |
| `POST /physiotherapists` | `403` | `403` | Allowed |
| `GET /physiotherapists/{id}/patients` | `403` | Self only | Allowed |
| `GET /patients`, `GET /sessions` | Own records only | Assigned caseload only | All |
| `GET/PATCH /patients/{id}`, `GET /patients/{id}/*`, `GET/PATCH /sessions/{id}`, `/samples/*`, `/symptoms`, `/process`, `/anomalies/detect`, `/compare/*` | Own records only | Active assignment only | Allowed |
| `PATCH /anomalies/{id}/review` | `403` | Active assignment only | Allowed |
| `POST /auth/register/patient`, `POST /auth/login`, `POST /auth/forgot-password` | Open | Open | Open |
| `POST /auth/logout` | Self (revokes token `jti`) | Self (revokes token `jti`) | Self (revokes token `jti`) |
| `POST /auth/token` (dev-only) | Dev only (`APP_ENV=development`) | Dev only | Dev only |
| `POST /plans`, `PATCH /plans/{id}` | `403` | Active assignment only | Allowed |
| `GET /patients/{id}/plans`, `GET /plans/{id}`, `GET /sessions/{id}/summary`, `WS /ws/sessions/{id}/live` | Own records only | Active assignment only | Allowed |
