# Stage 2 API

Base path: `/api/v1`. Protected routes require `Authorization: Bearer <access-token>`. Login and browser-cookie operations require an exact allowed `Origin`. Refresh tokens are only returned in the HttpOnly cookie; never copy them into a request body. Error responses use the project’s `error` envelope and do not expose driver errors or secrets.

## Authentication

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/auth/login` | Public, rate-limited | Verify credentials; return access token and set refresh cookie |
| POST | `/auth/refresh` | Refresh cookie + trusted origin | Rotate refresh token and issue access token |
| POST | `/auth/logout` | Authenticated + trusted origin | Revoke current session |
| POST | `/auth/logout-all` | User + trusted origin | Revoke every session for current user |
| GET | `/auth/me` | Authenticated | Return current safe profile or synthetic demo identity |
| POST | `/auth/demo` | Public, feature flag and rate limit | Create a restricted viewer demo session |

There is no public user registration.

## Administration and audit

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET/POST | `/users` | ADMIN | Paginated/searchable users; create a managed account |
| GET/PATCH | `/users/{user_id}` | ADMIN | Read/update account identity, role or active state |
| PUT/DELETE | `/users/{user_id}/projects/{project_id}` | ADMIN | Assign/remove project membership |
| GET | `/audit-logs` | ADMIN | Paginated audit search by action, actor, resource and time |

Create the first local administrator interactively with `python -m backend.app.scripts.create_admin`. There is no default account or password.

## Projects and test definitions

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST/GET | `/projects` | ADMIN / authorized project readers | Create or list within the caller’s scope |
| GET/PATCH/DELETE | `/projects/{project_id}` | ADMIN / authorized readers; ADMIN mutations | Retrieve, update, or archive |
| POST/GET | `/test-cases` | ENGINEER / project readers for GET | Create or filter/search/sort/paginate test cases |
| GET/PATCH/DELETE | `/test-cases/{case_id}` | Project readers; ENGINEER writes | Retrieve, versioned update, or archive |
| POST/GET | `/test-suites` | ENGINEER / project readers for GET | Create or list suites |
| GET/PATCH/DELETE | `/test-suites/{suite_id}` | Project readers; ENGINEER writes | Retrieve, update, or archive |
| GET/POST | `/test-suites/{suite_id}/cases` | Project readers / ENGINEER writes | List ordered cases or add a case |
| PATCH/DELETE | `/test-suites/{suite_id}/cases/{case_id}/order` / `.../{case_id}` | ENGINEER | Reorder or remove suite membership |
| POST/GET | `/test-plans` | ENGINEER / project readers for GET | Create or list plans |
| GET/PATCH/DELETE | `/test-plans/{plan_id}` | Project readers; ENGINEER writes | Retrieve, update, or archive |
| GET/POST | `/test-plans/{plan_id}/suites` | Project readers / ENGINEER writes | List ordered suites or attach a suite |
| DELETE | `/test-plans/{plan_id}/suites/{suite_id}` | ENGINEER | Detach a suite |

Cases accept inert structured steps. They do not accept executable scripts or SQL. Priorities are `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`; categories include `POSITIVE`, `NEGATIVE`, `BOUNDARY`, `SMOKE`, `SANITY`, and `REGRESSION`; automation types are `MANUAL`, `API`, `UI`, `DATABASE`, `PERFORMANCE`.

## History and dashboards

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/test-runs` | Project readers | Filter stored run history |
| GET | `/test-runs/{run_id}` | Project readers | Retrieve derived totals and percentages |
| GET | `/test-runs/{run_id}/results` | Project readers | Paginate recorded result snapshots |
| GET | `/dashboard/summary` | Project readers | Return actual and synthetic metrics separately |

Stage 2 deliberately has no POST test-run or public test-execution endpoint. Results marked `SYNTHETIC` are seeded demonstration examples, not automated test outcomes. Pass percentage excludes skipped results; blocked results remain in the denominator. Empty data returns a `null` percentage.
