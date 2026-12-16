# QualityOps AI portfolio and interview guide

## Project explanation

I built QualityOps AI to connect test design, controlled automation, evidence, defect follow-up, and operational checks in one workspace. FastAPI, PostgreSQL, Redis, and Celery support the execution lifecycle. React exposes both the engineering workspace and a password-free read-only recruiter view. A controlled checkout example reproduces a $900 total against an $800 expectation, while an independent data-quality workflow reconciles 541,909 Online Retail rows.

## 30-second introduction

“I built a QA platform that follows a test from its specification to its execution, evidence, and defect. It supports API, Chromium, and PostgreSQL validations against an isolated sample application. In local verification, 38 API scenarios and 22 browser scenarios passed. I also built a recruiter demo that shows verified aggregates, sample records, and a controlled checkout failure without granting engineering permissions.”

## Two-minute technical explanation

“The React workspace calls FastAPI. Authentication uses Argon2, JWT access tokens, and rotating browser refresh cookies. Role and project checks apply on the server, including evidence downloads. An engineer selects a predefined runner. PostgreSQL records the job and the dispatcher passes it through Redis to Celery. Worker leases and attempt IDs prevent late delivery from overwriting a completed attempt. Results persist in PostgreSQL, and equivalent assertion failures are grouped by a deterministic defect fingerprint.

“QualityShop isolates the automation target. It has an isolated operational database and a separate historical retail import. Reconciliation found 541,909 rows. Quality checks retain duplicate candidates and missing IDs as historical findings. The local runtime also supports a bounded Locust workload and private Prometheus/Grafana metrics. The AI workspace accepts test requirements or a stored result reference, but external provider payloads are built from coarse predefined descriptors. Offline suggestions are labeled rule based, and review is required before saving draft cases.”

## Five-minute walkthrough

| Time | Show | Explain |
| --- | --- | --- |
| 0:00–0:40 | Landing and one-click demo | State the QA problem and identify the recruiter scope. |
| 0:40–1:25 | Test Cases and Executions | Show specifications and distinguish synthetic fixtures from verified aggregate copies. |
| 1:25–2:25 | Defect example | Compare expected $800, observed $900, corrected $800. Discuss evidence and occurrence counts. |
| 2:25–3:15 | Data Quality | Explain 541,909 reconciled rows and why duplicate candidates are retained for review. |
| 3:15–4:15 | AI and Performance | Show the offline rule label, draft approval, and measured local load profile. |
| 4:15–5:00 | Architecture and safeguards | Discuss dispatch, idempotency, scoped evidence, private monitoring, and what stays local. |

## Resume bullets by role

**Full-stack:** Built a React and FastAPI quality workspace integrating test management, execution history, defect evidence, and a restricted password-free recruiter demo.

**SDET:** Automated 38 API and 22 Chromium scenarios against an isolated QualityShop target. Persisted results and reproduced a checkout amount mismatch that failed against $800 expected and passed after correction.

**Backend:** Implemented PostgreSQL job persistence and Celery execution with idempotency, lease recovery, cancellation, project-level access, and scoped artifact downloads.

**Data QA:** Reconciled 541,909 UCI Online Retail records and implemented 25 quality rules. Preserved 4,881 candidate duplicate groups and distinguished historical findings from operational assertion defects.

**DevOps:** Containerized the API, private worker services, and supporting infrastructure. Provisioned a Prometheus/Grafana dashboard and prepared isolated CI services and a same-origin Railway portfolio image.

**AI:** Built typed test-generation and failure-analysis workflows with deterministic offline evaluation, validated output, provenance, and an engineer approval step. External model requests use fixed descriptors instead of private requirements or failure logs. Discuss live LLM results only if later measured.

## Interview questions and answers

1. **What problem does the platform solve?** It links test intent, outcomes, permitted evidence, and defect follow-up in one workspace.
2. **Why FastAPI and React?** FastAPI supplies typed HTTP contracts, while React provides role-specific workspace views and API-driven navigation.
3. **Why PostgreSQL as well as Redis?** PostgreSQL owns durable job and result state. Redis handles broker delivery and short-lived rate-limit counters.
4. **What makes a job idempotent?** A project, requester, and request key uniquely identify a submission. Replaying the same request returns the original execution.
5. **How does worker recovery work?** The dispatcher finds expired leases and requeues eligible jobs. A stale worker cannot finalize an attempt it no longer owns.
6. **What recovery case was verified?** A live dispatcher recovered an injected expired lease and honored cancellation. A forced Docker crash was not tested.
7. **How do you prevent arbitrary target traffic?** Approved runners use fixed QualityShop targets and operations. API users cannot submit command lines, URLs, or SQL.
8. **How do you prevent defect duplicates?** A fingerprint derived from controlled failure characteristics is unique in the project. Repeat assertions increment its occurrence count.
9. **Why separate assertion failures and infrastructure errors?** Infrastructure issues may be retried and require operational investigation. Failed assertions are candidates for application defects.
10. **What did the checkout fixture demonstrate?** The incorrect run returned $900 against $800 expected, and the corrected path returned $800.
11. **Where are evidence files stored?** Workers write execution-scoped artifacts. Downloads require project access, path containment, and integrity checks.
12. **How are passwords stored?** Argon2 hashes passwords. Public registration and default credentials are absent.
13. **Where do browser tokens live?** Access tokens stay in memory. Refresh credentials use a rotating HttpOnly cookie.
14. **How do guests differ from viewers?** The guest gets one designated demo project and approved snapshots. A viewer is a real account whose read access follows its project memberships.
15. **How are editor changes tracked?** Test case versions snapshot the previous fields before an update or archive.
16. **Why not drop duplicate sales automatically?** A matching candidate is not proof of a duplicate business event. The original data remains available for reconciliation.
17. **How are cancellations handled in retail data?** Historical classifications distinguish cancellation, returns, invalid values, and ordinary sales.
18. **What did COPY testing verify?** An isolated first-5,000-row sample checked value reconciliation and rollback. The original full import used batched inserts.
19. **What is P95 latency?** The measured threshold at the 95th percentile of observed response times under the stated workload.
20. **Is the Locust result a capacity claim?** No. It describes a brief controlled local workload capped at two concurrent users.
21. **What monitoring is available?** API request rates, 5xx rates, latency, dependency health, worker heartbeats, and platform-supported process metrics.
22. **What data leaves for an LLM?** Only predefined feature descriptors or failure category codes. The app validates every structured response.
23. **Can AI-generated tests run automatically?** No. They require engineer review and become draft specifications. Approved runners execute their own controlled definitions.
24. **How are exports protected?** They query authorized data, escape HTML, protect CSV cells from formula interpretation, and avoid raw artifact publication.
25. **What would you improve next?** Verify hosted runtime with a confirmed budget, test forced worker termination in isolation, and evaluate a live model against a documented quality rubric.
