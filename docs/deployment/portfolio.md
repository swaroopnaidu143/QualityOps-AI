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

Railway's Hobby plan minimum is **US$5/month**. The pricing page lists approximately $10 per GB-month of RAM, $20 per vCPU-month, $0.15 per GB-month of volume, and $0.05 per GB of egress at current rates. A lightweight deployment averaging 0.55–0.9 GB of combined RAM, 0.03–0.10 vCPU, and around 1 GB of disk projects **roughly US$6–12/month before taxes or larger traffic**. This is an estimate from assumed usage, not a measured bill. Running workers or observability continuously raises costs. Set the workspace's spending controls before adding services. [Railway pricing](https://railway.com/pricing).

Repository publication and paid deployment require explicit approval. GitHub authentication succeeded for `swaroopnaidu143`, but the target repository was not found. After approval, create the separate repository, review the history secret scan, add the verified remote, and push. Verify the remote CI run before deploying.

## Local image variants

The optional Nginx image proxies `/api/` to the backend using Docker DNS with periodic resolution. It does not serve `/internal/`. The production portfolio image serves React and FastAPI on one origin, which keeps the hosted application at three services. Expose HTTPS at the platform edge and keep internal service domains private.

## Release checklist

Check HTTPS, readiness, the landing page, one-click demo, synthetic versus published labeling, test cases, reports, the checkout example, and guest mutation denial. Confirm PostgreSQL, Redis and Grafana have no public address. Record the actual published URL and remote CI result only after they pass.
