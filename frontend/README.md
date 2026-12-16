# QualityOps AI frontend

From the repository root, launch the local frontend and API with the restricted recruiter demo.

```powershell
.\scripts\start-frontend.ps1 -Demo
```

Open http://127.0.0.1:5174. Use `-WithBackend` for account sign-in without enabling the demo in a new backend process. A backend that is already running keeps its own demo configuration. Configure a custom API base URL in `frontend/.env.local` using `.env.example` as a reference. Use the same hostname on both ports so the browser can send the HttpOnly refresh cookie.

Run `npm.cmd ci`, `npm.cmd run typecheck`, `npm.cmd run lint`, `npm.cmd test`, and `npm.cmd run build` from `frontend/`. With the local demo running, run the live Chromium suite from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pytest frontend/tests/browser/test_stage5.py -q --browser chromium
```

Screenshots are saved under `artifacts/frontend-stage5a/`. Demo sessions are read-only and use synthetic history. Signed-in users see authorized engineering records. Access tokens remain in memory and signed-in sessions can restore in the same browser tab through the backend refresh cookie.

Stage 5B adds the test catalog, execution and defect views, Data Quality, and an administrator-only directory. Start approved workers with `./scripts/start-workers.ps1` when testing queued jobs. Suites identify the project and execution record. Approved runners use the built-in QualityShop verification scenarios.

The Data Quality and recruiter showcase pages read the published verification snapshot. `scripts/publish-stage5b-snapshot.ps1` rebuilds it from the reviewed Stage 3 reports, exporting only aggregate metrics and the controlled checkout comparison.
