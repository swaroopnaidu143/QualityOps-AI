# Portfolio deployment

## Smallest hosted configuration

Use a new Railway project named QualityOpsAI. Deploy the same-origin portfolio service from the repository root with `Dockerfile.portfolio` and `railway.json`. Add a private PostgreSQL service and a private Redis service. Generate a domain only for the portfolio service. Keep PostgreSQL and Redis TCP proxies disabled. Do not link the workspace to an existing application project.

The portfolio image builds React from the lockfile and runs FastAPI as an unprivileged user. The Railway plan uses the pre-deploy command to apply Alembic migrations before the service becomes healthy. The public build serves reviewed execution and data-quality aggregates plus a bounded local performance snapshot. General and Chromium workers, full retail transactions, Prometheus, and Grafana can remain local.

## Variables

| Variable | Value source |
| --- | --- |
| `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | References to the new PostgreSQL service's private variables |
| `REDIS_HOST`, `REDIS_PORT`, `REDIS_PASSWORD` | References to the new Redis service's private variables |
| `JWT_SECRET_KEY` | Unique random value from the host secret store |
| `APP_ENV` | `production` |
| `PUBLIC_ORIGIN` | Exact generated HTTPS origin, with no trailing slash |
| `WORKER_EXECUTION_ENABLED` | `false` on the portfolio service |
| `DEMO_ENABLED` | `true` after authorization to share the recruiter workspace |
| `AI_ENABLED` | `false` for deterministic offline examples |

Never paste local secrets into a GitHub workflow or source file. Create the separate database and Redis inside the QualityOpsAI project. Apply migrations using the Railway pre-deploy command. Once the generated origin is set, run this one-off command in the portfolio environment:

```text
python -m backend.app.scripts.seed_demo --portfolio-service-owner
```

This creates a disabled seed identity when no administrator exists. Public self-registration stays disabled. If administrators are needed, use the interactive `python -m backend.app.scripts.create_admin` command in the private environment.

## Cost estimate and approval

Start by checking Free plan eligibility in the QualityOpsAI workspace. Railway lists a $0 monthly plan with $5 in included usage, services that wake on request, and limits of 1 vCPU, 0.5 GB RAM, and 0.5 GB of volume storage per service. Use one replica per service, Railway's generated HTTPS domain, and only the demo records. Verify memory, database size, wake-up behavior, and included usage before relying on Free for a public demo. [Railway pricing](https://railway.com/pricing).

If the measured footprint or availability requirements exceed Free plan limits, Hobby starts at **US$5/month**. At an assumed 0.55–0.9 GB of combined average RAM, 0.03–0.10 vCPU, and about 1 GB of disk, budget **roughly US$6–12/month** before tax and additional traffic. Set the workspace spending controls to the approved limit before provisioning. Keep workers and observability local. [Railway pricing](https://railway.com/pricing).

Verify GitHub Actions on the published commit before deploying. Create a new Railway project in a workspace with an approved spending limit and leave other projects untouched.

## Local image variants

The optional Nginx image proxies `/api/` to the backend using Docker DNS with periodic resolution. It does not serve `/internal/`. The production portfolio image serves React and FastAPI on one origin, which keeps the hosted application at three services. Expose HTTPS at the platform edge and keep internal service domains private.

## Release checklist

Check HTTPS, readiness, the landing page, one-click demo, synthetic versus published labeling, test cases, reports, the checkout example, and guest mutation denial. Confirm PostgreSQL, Redis and Grafana have no public address. Record the actual published URL and remote CI result only after they pass.
