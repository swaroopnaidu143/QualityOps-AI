# Authentication and authorization

## User sessions

Passwords are hashed with Argon2id using `argon2-cffi`. Login uses a dummy Argon2 hash for unknown email addresses and returns the same generic error for unknown, disabled, and incorrect-password accounts. Email is stripped and case-folded before lookup; PostgreSQL adds a unique `lower(email)` index.

The API issues HS256 JWT access tokens with a 15 minute default lifetime. The token includes issuer, audience, subject, session UUID, token ID, type, issue time, not-before time, expiry and an explicit demo flag. Every authenticated request checks the corresponding session and current user record in PostgreSQL, so revocation and account disablement take effect immediately.

Refresh tokens are cryptographically random, returned only in an HttpOnly cookie, and stored as SHA-256 hashes. Each refresh rotates the token. Reuse of a previously rotated token revokes the complete token family. Logout revokes one session; logout-all revokes every user session. Refresh and logout endpoints require an exact configured local `Origin` and use SameSite=Lax cookies. Production cookie settings enforce Secure.

```mermaid
sequenceDiagram
    participant Browser
    participant API
    participant PostgreSQL
    Browser->>API: POST /auth/login (origin, email, password)
    API->>PostgreSQL: Verify Argon2 hash; store session + refresh hash
    API-->>Browser: Short-lived access JWT + HttpOnly refresh cookie
    Browser->>API: Authorization: Bearer access JWT
    API->>PostgreSQL: Validate session and current account role
    API-->>Browser: Authorized resource response
    Browser->>API: POST /auth/refresh (cookie + trusted origin)
    API->>PostgreSQL: Rotate refresh hash; retain old hash for replay detection
    API-->>Browser: New access JWT + rotated HttpOnly cookie
```

## Role matrix

| Capability | ADMIN | ENGINEER | VIEWER | Demo guest |
|---|---:|---:|---:|---:|
| Manage users and roles | Yes | No | No | No |
| Manage projects | Yes | No | No | No |
| View project | All active | Assigned | Assigned | Designated demo project only |
| Create/update test specifications | All projects | Assigned projects | No | No |
| View runs and results | All projects | Assigned projects | Assigned projects | Demo project only |
| Start an execution | No Stage 2 endpoint | No Stage 2 endpoint | No | No |
| View audit logs | Yes | No | No | No |

Unassigned project reads return 404 to avoid resource discovery. Role-protected management routes return 403 to authenticated users without the required role. Authorization reads role and memberships from PostgreSQL; clients cannot submit role claims as authority.

## Recruiter demo

`POST /api/v1/auth/demo` is unavailable unless `DEMO_ENABLED=true` and an explicitly designated active project exists. It creates a short-lived, no-refresh session whose principal is viewer-equivalent. The session can read only the project with the configured demo slug and `is_demo_visible=true`. The guest has no user profile, user management, audit access, writes, or execution endpoint. Seeded run history carries the `SYNTHETIC` source and is returned separately from actual execution data. Stored environment URLs remain inert.

## Rate limits and audit

Login, refresh, demo session creation and administrative reads/writes use atomic Redis fixed-window counters keyed by operation, socket peer address and a one-way identity digest. Forwarded client IP headers are ignored. If Redis cannot enforce a sensitive endpoint’s limit, the request fails closed with 503. Audit metadata is key-allowlisted and secret-like fields are dropped before persistence. Authentication and sensitive management events include request IDs when available.
