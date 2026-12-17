# Cognivue — Phased Implementation Plan

**Source:** Functional Specification Document v1.0 — AI-Assisted Technical Talent Assessment Platform (16-Dec-2026)
**Planning basis:** India-first web MVP, 20-week indicative build (FSD §17.1), one AI provider, three role templates, human-reviewed reports.
**Status:** Draft for stakeholder review

---

## 1. Planning approach

- **Build the trust-critical spine first.** Tenant isolation, RBAC and the audit trail underpin every other module (FR-001/002, §11.1, §14.1). They come first and are not retrofitted.
- **De-risk the AI Assessment Gateway early.** It is the product's main differentiator and its main risk (§8, §17.3 "AI gives too much of the answer"). It gets its own phase, which starts in parallel with the candidate workspace, and a policy test suite that grows across every later phase.
- **Ship vertical slices.** Each phase ends with a demonstrable end-to-end increment. A candidate can complete a (thin) assessment by the end of Phase 3.
- **Gate on evidence.** Each phase has exit criteria tied to FR IDs and to the acceptance criteria in §16.1. The final phase is gated on the pilot exit gates in §16.2.
- **Keep humans in charge by design.** The data model and the UI make it impossible to reach an automated hire/reject action (FR-037, §9.3).
- **Containerize everything with Docker and Docker Compose.** Every service, dependency, build, test run and deployment runs in Docker containers orchestrated by Docker Compose, from the first commit through the pilot. No component is installed or run directly on a host. The standard is in [§3](#3-containerization-standard-docker--docker-compose).

## 2. Timeline at a glance

| Phase | Name | Weeks | Main FRs |
|---|---|---|---|
| 0 | Discovery, architecture & foundations | 1–3 | Appendix B decisions, NFR baseline |
| 1 | Identity, tenancy, RBAC & audit | 3–6 | FR-001–005, §11.1 |
| 2 | Assessment authoring & versioning | 5–8 | FR-006–011 |
| 3 | Candidate journey & workspace | 7–11 | FR-012–019, §15 edge cases |
| 4 | AI Assessment Gateway | 8–13 | FR-020–029, §8 |
| 5 | Evidence, evaluation & human review | 12–16 | FR-030–038, §9, §10.1 |
| 6 | Subscription, metering & dashboards | 13–17 | FR-039–043, §10.2–10.3 |
| 7 | Hardening, compliance & pilot readiness | 16–20 | §13, §14, §16 |
| 8 | Pilot operation → Release 1.1 / 1.2 | 21+ | §16.2, §18 |

Phases overlap on purpose: work on independent modules runs in parallel, and each phase's exit gate is checked on its own.

```
Week:        1  2  3  4  5  6  7  8  9 10 11 12 13 14 15 16 17 18 19 20
P0 Discovery ████████
P1 Identity        ████████████
P2 Authoring             ████████████
P3 Candidate                   ███████████████
P4 Gateway                        ██████████████████
P5 Evaluation                                    ███████████████
P6 Billing                                          ███████████████
P7 Hardening                                                 ███████████████
```

---

## 3. Containerization standard (Docker & Docker Compose)

Everything in the platform is built, run, tested and deployed as Docker containers, orchestrated with Docker Compose. This applies to every environment (local development, CI, staging and the pilot) and to every phase below.

### 3.1 Rules

1. **One Dockerfile per service.** Multi-stage builds with separate `dev`, `test` and `prod` targets. Pinned base images (by digest in prod), non-root user, read-only root filesystem where possible, `HEALTHCHECK` defined.
2. **Docker Compose is the single entry point.** `docker compose up` starts the whole platform locally. A developer needs only Docker installed; no language runtimes, databases or tools on the host.
3. **Builds, tests and tooling run in containers.** Unit, integration, end-to-end, policy regression, linting and migrations all run through `docker compose run` or dedicated compose services, both locally and in CI, so results are identical everywhere.
4. **Same images in every environment.** CI builds each image once, tags it with the commit SHA and pushes it to a container registry. Staging and the pilot pull those exact images; nothing is rebuilt per environment.
5. **Configuration through environment, secrets never baked in.** Settings come from environment variables and per-environment `.env` files (not committed). Secrets are supplied at runtime as Docker/Compose secrets fed from the secrets vault, never in images, compose files or logs (FR-020, §14.1).
6. **Persistent data only in named volumes** (database, object storage, queue), with backup and restore procedures for each.
7. **Network segmentation in Compose.** Separate networks for the public edge, internal services and the data tier. The code-execution sandbox has no network at all.
8. **Every new service lands in Compose in the phase that introduces it.** A phase is not complete until its services build, start, pass health checks and pass tests under Docker Compose.

### 3.2 Compose file layout

| File | Purpose |
|---|---|
| `docker-compose.yml` | Base definition of all services, networks and volumes |
| `docker-compose.override.yml` | Local development: source mounts, hot reload, debug ports, seed data |
| `docker-compose.test.yml` | CI and local test runs: test runners, ephemeral databases, mock AI provider and mock email/OTP |
| `docker-compose.staging.yml` / `docker-compose.prod.yml` | Registry images by tag, resource limits, restart policies, TLS proxy, logging drivers, secrets |

Compose **profiles** keep optional parts out of the default start-up (for example `observability`, `sandbox`, `tools`).

### 3.3 Planned services

| Service (container) | Introduced in | Purpose |
|---|---|---|
| `proxy` (reverse proxy, TLS) | 0 | Single public entry point, TLS termination, routing |
| `web` | 0 | Admin, recruiter, interviewer and candidate front end |
| `api` | 0 | Core backend: identity, tenancy, authoring, candidates, billing |
| `postgres` | 0 | Primary database with row-level security |
| `redis` | 0 | Sessions, rate limits, queue backend |
| `object-storage` (S3-compatible; SeaweedFS, see ADR 0006) | 0 | Code artifacts, snapshots, report exports |
| `mailer` (local mail catcher in dev) | 1 | Invitation and OTP email; real provider in staging/prod |
| `audit` | 1 | Continuous verification of the append-only, hash-chained audit log (records are written in the API's transaction; see ADR 0005) |
| `worker` | 3 | Background jobs: autosave compaction, notifications, test runs |
| `sandbox-runner` | 3 | Launches isolated per-run code containers |
| `ai-gateway` | 4 | Candidate AI assistance gateway |
| `mock-llm` | 4 | Deterministic provider stub for tests and offline development |
| `evaluation` | 5 | Separate post-submission evaluation service |
| `scheduler` | 6 | Credit, usage, retention and deletion jobs |
| `observability` profile (logs, metrics, traces, dashboards) | 0 | Centralized logs, metrics, traces, alerting (§13) |

### 3.4 Code-execution sandbox under Docker

Candidate code runs in short-lived Docker containers launched by `sandbox-runner`, one container per run, with:

- a hardened runtime (gVisor `runsc` or equivalent) instead of the default runtime;
- `--network none`, CPU, memory and PID limits, a wall-clock timeout, a read-only image with a small writable `tmpfs` workspace, all Linux capabilities dropped, and a seccomp profile;
- language-specific runner images built and versioned like every other image.

`sandbox-runner` must not expose the host Docker socket to any other service. Phase 0 decides how it reaches a container engine: a dedicated rootless Docker engine, or a socket proxy limited to container create/start/kill. Escape and egress tests are part of the Phase 3 exit criteria.

### 3.5 Deployment

For staging and the pilot, the platform is deployed with Docker Compose on hardened cloud VMs using `docker-compose.prod.yml`. Rollout and rollback are done by changing the image tag. Managed equivalents (for example a managed PostgreSQL) may replace the `postgres`, `redis` or `object-storage` containers in production by configuration only. Moving to a container orchestrator for scale beyond the pilot is a post-MVP decision. The same images are reused, so it does not require rebuilding services.

---

## 4. Phase details

### Phase 0 — Discovery, architecture & foundations (Weeks 1–3)

**Objective:** Close the open decisions that block design, and stand up the engineering baseline.

**Decisions to close (FSD Appendix B):**

| Decision | Needed by | Default if not decided |
|---|---|---|
| First design-partner segment (agency / employer / both) | End of week 2 | Both; the data model is identical |
| Three MVP job families and languages | End of week 2 | Software developer (Python, JavaScript), QA automation (Python), data/platform engineering (SQL/Python) |
| Pause/resume policy | Phase 3 start | Continuous timer with a reconnect grace period |
| First AI provider and models (assistance vs evaluation) | Phase 4 start | Provider per FSD §12; separate model configs for the two services |
| Sandbox architecture/vendor | Phase 3 start | Per-run Docker containers with the gVisor runtime and no network, launched by `sandbox-runner` (§3.4) |
| How `sandbox-runner` reaches a container engine | Phase 3 start | Dedicated rootless Docker engine; the host socket is never shared |
| Credit deduction event | Phase 6 start | Assessment start (FR-040 recommendation), reversible |
| Retention periods and deletion process | Phase 7 start | Configurable per tenant; no indefinite transcript retention |
| Candidate-visible vs internal report fields | Phase 5 start | Status only for candidates |
| Human-review agreement threshold | Pilot start | Measured during pilot (§16.2); not invented upfront |

**Engineering deliverables**

- Architecture decision records (ADRs) for the service boundaries in §5.1, tenant isolation, sandboxing and the provider adapter.
- **Docker and Docker Compose foundation (§3):** Dockerfiles for `web` and `api`, the base, override and test compose files, `postgres`, `redis`, `object-storage`, `proxy` and the `observability` profile running under `docker compose up`. Container registry set up, and CI builds, scans, tags and pushes images on every merge.
- Proposed stack (to be confirmed in an ADR), every component running as a container:
  - TypeScript web app (React/Next.js) with the Monaco editor
  - Backend API (Node/NestJS or Python/FastAPI)
  - PostgreSQL with tenant-scoped row-level security
  - Redis for sessions and rate limits
  - Job queue for test runs and evaluation
  - S3-compatible encrypted object storage
  - A managed secrets vault, supplying Docker/Compose secrets at runtime
- Repositories, CI/CD (all jobs run inside containers through Docker Compose), linting, automated tests, separate dev/staging/prod environments defined as compose files, infrastructure as code for the VMs that host them.
- Observability baseline: centralized logs, metrics, traces, error alerting (§13).
- Threat model and data-flow diagram; kick off the legal/DPDP review (§14.2).
- UX: wireframes for the Appendix A screen inventory; accessibility baseline (keyboard-operable, contrast).
- Seed the **policy test corpus** (full-solution requests, prompt injection, hidden-test probing, overlong outputs). It is used from Phase 4 onward.

**Exit criteria:** Appendix B decisions logged (or defaults accepted); ADRs approved; a fresh clone starts the skeleton platform with a single `docker compose up` on a machine with only Docker installed; CI pipeline green, with every job running in containers; the skeleton deployed to staging from registry images with Docker Compose; wireframes signed off by the design partner.

---

### Phase 1 — Identity, tenancy, RBAC & audit (Weeks 3–6)

**Scope:** FR-001, FR-002, FR-003 (organization users), FR-004, FR-005 (session expiry framework), audit requirements in §11.1, onboarding workflow §6.1.

**Deliverables**

- Tenant model with isolation enforced in **both** the application layer and the data-access layer (Postgres RLS plus a tenant context on every query).
- Roles: Super Admin, Org Admin, Recruiter, Assessment Author, Interviewer, Support/Compliance. Candidates use a separate auth path built in Phase 3.
- Organization onboarding: tenant creation by Super Admin, activation link, org profile, user invitations, role assignment, deactivation.
- Login, password reset and recovery with security-event logging; MFA for privileged admins (§14.1).
- Session management with configurable inactivity expiry.
- **Append-only audit log service:** write-only for tenant users, tamper-evident (hash-chained or WORM-backed). Every later module uses it.
- Email service integration for invitations and notifications; a `mailer` mail-catcher container in development and tests.
- `audit` service added to Docker Compose (audit chain verifier).
- Screens: Login, User management, org settings (branding, retention placeholders, permitted model options).

**Exit criteria**

- Automated cross-tenant access tests pass, run under `docker-compose.test.yml`: a user from tenant A gets 403/404 for every tenant-B resource type.
- A role-permission matrix test suite covers every endpoint.
- §16.1 bullet 1 is demonstrable: an admin creates an org, invites users and assigns roles.

---

### Phase 2 — Assessment authoring & versioning (Weeks 5–8)

**Scope:** FR-006 to FR-011, workflow §6.2, default rubric §9.1.

**Deliverables**

- Assessment template CRUD: role, skill level, task statement, deliverables, allowed languages and tools, duration, instructions.
- **Stages** with stage-specific settings: assistance level cap (L1–L5), time and submission rules, explanation-checkpoint flag (AI disabled for that stage).
- Rubric builder: dimensions, weights, rating scale, evidence guidance. Pre-filled with the §9.1 default. **Publishing is blocked unless the weights total 100%.**
- Test cases: visible vs hidden. Hidden tests are stored separately and never serialized to candidate APIs or model context (FR-011).
- AI policy profile selection (concept guidance, progressive hints, restricted snippets) with maximum level and escalation rules. The gateway enforces these in Phase 4.
- **Immutable versioning:** publishing creates a frozen version, edits create a new draft, and invitations pin a version ID (FR-010).
- Template list: search, clone, version history, publish/archive. Global templates are managed by Super Admin.
- Author and calibrate the **three MVP role templates** with design-partner SMEs.

**Exit criteria:** an author can create, validate and publish a versioned template; an edit after publishing does not change existing versions (automated test); hidden tests are absent from every candidate-facing payload (automated test); the three role templates are drafted for SME review.

---

### Phase 3 — Candidate journey & workspace (Weeks 7–11)

**Scope:** FR-003 (candidate OTP), FR-005, FR-012 to FR-019, workflow §6.3, edge cases in §15.

**Deliverables**

- **Invitation flow:** create a candidate record (manual entry and CSV import), select the requisition, assessment version and availability window, then send a unique signed link. Invitation status lifecycle: Draft → Invited → Accessed → In Progress → Submitted / Expired / Cancelled.
- **Candidate verification:** OTP by email (and SMS if chosen in Phase 0). Tokens are single-use and time-limited; reused or expired tokens are rejected.
- **Instructions screen:** rules, candidate data notice (purpose, data captured, AI involvement, recipients, retention, contact), AI-use policy, accessibility options. A recorded acknowledgement is required before Start.
- **Window and timer:** Start is blocked before or after the window, with a clear message and a reschedule route. A server-authoritative timer starts at the actual start.
- **Workspace:** task panel, multi-file Monaco editor, notes, stage navigation, timer, AI chat panel (connected to a stub gateway until Phase 4), test runner, submit.
- **Autosave and checkpoints:** debounced autosave, periodic snapshots, offline queue with retry; recovery after reconnect within the grace period. Interruptions are recorded.
- **Sandboxed code execution** (FR-016): `sandbox-runner` and `worker` added to Docker Compose; a per-run Docker container (§3.4) with CPU, memory, time and filesystem limits and no network. Timeouts kill the process and return bounded diagnostics, and a resource-limit event is recorded.
- **Explanation checkpoint** (FR-017) with AI disabled server-side, not just hidden in the UI.
- **Final submission:** idempotent, timestamped, locked, with a confirmation screen; late-submission grace policy and flag; edits rejected after lock or expiry.
- Accommodations (FR-019): extra time and display preferences, applied consistently and recorded.
- Recruiter can cancel an invitation, which revokes access and is audited.

**Exit criteria:** §16.1 bullets 2, 3 and 6 are demonstrable end to end; every §15 scenario except the AI-specific ones has an automated test; a network-drop test loses no saved work; sandbox escape, egress and Docker-socket access tests fail as expected; the full candidate journey runs end to end under Docker Compose.

---

### Phase 4 — AI Assessment Gateway (Weeks 8–13)

**Scope:** FR-020 to FR-029, §8.1–8.4, AI rows of §15. This runs in parallel with Phase 3 and replaces the stub chat backend.

**Deliverables**

- **Server-side gateway service.** No provider keys or system policy reach the browser (FR-020). Keys are held in the vault.
- **Request pipeline (§8.3):**
  1. Authenticate the session.
  2. Resolve tenant, version, stage, policy and remaining budget.
  3. Classify intent (clarification, concept, hint, code review, debugging, full-solution request, off-topic or injection).
  4. Determine the permitted level (L1–L5) from the stage cap and escalation rules.
  5. Build the model request with task context and policy instructions. Hidden tests and the reference solution are never included.
  6. Call the provider.
  7. Validate the response.
  8. Approve it, regenerate it under stricter constraints, or replace it with a safe guided hint.
  9. Persist the interaction and the policy event.
- **Response validators:** code-block size and line caps, similarity check against the reference solution and hidden tests, full-solution heuristics, length limits, unsafe-content filter.
- **Progressive assistance** with escalation rules. Repeated full-solution requests get continued redirection and are logged as contextual evidence, not misconduct.
- **Budgets and rate limits** per assessment and per candidate, with warnings, throttling and controlled fallback (FR-028).
- `ai-gateway` and `mock-llm` added to Docker Compose. Tests and offline development use `mock-llm`; only scheduled policy runs call the real provider.
- **Normalized provider adapter** (FR-029): first provider per Phase 0, with a second adapter stub so the provider can change without touching the UI or schema.
- **Resilience:** request IDs, timeouts, retries with backoff, circuit breaker, candidate-safe error messages. Provider-outage handling follows the configured fairness rule (pause or extend the timer, notify the recruiter).
- **Interaction log** (FR-027): provider, model, prompt, response, policy version, tokens, latency, validation outcome.
- **Policy regression suite** built on the Phase 0 corpus and run in CI against the real model on a schedule. It reports leakage rate and false-refusal rate.

**Exit criteria:** §16.1 bullets 4 and 5 pass; the policy suite covers full-solution, prompt-injection, hidden-test and overlong-output cases (§16.2 AI-governance gate); leakage and false-refusal baselines are recorded and reviewed with SMEs; browser network traces show no secrets.

---

### Phase 5 — Evidence, evaluation & human review (Weeks 12–16)

**Scope:** FR-030 to FR-038, §8.5, §9, §10.1, workflow §6.4.

**Deliverables**

- **Event capture** (FR-030): a unified timestamped event stream (start, stage changes, prompts, responses, saves, test runs, errors, submission) linked to the candidate and assessment version. Instrumentation begins in Phase 3; this phase completes and normalizes it.
- **Final snapshot and checkpoint preservation** (FR-031), browsable in a timeline viewer.
- **Post-submission pipeline:**
  1. Run all tests, including hidden tests, plus static checks in the sandbox (FR-032).
  2. Build a curated **evidence bundle** with irrelevant personal information stripped.
  3. Send the bundle to the **separate evaluation service** (§8.5), which runs as its own `evaluation` container with its own instructions, permissions, credentials and model config, and no write access to candidate work.
- **Draft report** (FR-033 to FR-036): per-dimension scores, each with a rationale and traceable evidence references; AI-utilization observations (appropriate assistance vs dependency signals vs validation behaviour, §9.2); confidence and evidence-gap flags; follow-up interview questions linked to observations.
- **Report UI** (§10.1). Automated results, AI interpretation and human judgment are visually distinct (§9.3).
- **Human review:**
  - Status is *Pending Human Review* by default.
  - Reviewers can adjust a score only with a reason. The original score, reviewer, timestamp and reason are kept (FR-038).
  - Reviewers add notes and record a recommendation.
  - Reviewer assignment and a review queue are provided.
  - **No code path can mark an outcome as a hire or reject without a human action** (FR-037).
- Report export (PDF and CSV); report views are audited.

**Exit criteria:** §16.1 bullets 7, 8 and 9 pass; every score in a sample report links to evidence; SMEs review at least 10 dry-run reports for usefulness; a test proves the evaluation service cannot write to candidate artifacts.

---

### Phase 6 — Subscription, metering & dashboards (Weeks 13–17)

**Scope:** FR-039 to FR-043, §10.2, §10.3.

**Deliverables**

- `scheduler` container added to Docker Compose for credit, usage, retention and deletion jobs.
- Plans with monthly or annual terms and included credits; Super Admin manages plans.
- **Credit ledger** (an append-only transaction log): deduction at the configured event, admin reversal for defined failure cases, insufficient-credit enforcement that blocks new invites and starts but never active sessions (§15).
- AI usage and cost metering by tenant, assessment and role; budget alerts.
- Manual invoicing records and billing-event export (FR-042, MVP-level); payment gateway deferred.
- **Recruiter dashboard** (§10.2): status pipeline, filters (requisition, role, stage, status, date), completion and review queue, reviewer assignment, credit and usage alerts.
- **Organization dashboard** (§10.3): volume funnel, completion time and rate, AI cost by assessment and role, reviewer turnaround, plan, credits, overage.
- **Super Admin operations dashboard** (FR-043): tenant status, service errors and usage, **with no access to candidate content**.

**Exit criteria:** §16.1 bullet 10 passes; ledger reconciliation tests pass; a Super Admin access test confirms candidate content is not reachable.

---

### Phase 7 — Hardening, compliance & pilot readiness (Weeks 16–20)

**Scope:** §13 non-functional requirements, §14 security, privacy and fairness, §16 acceptance.

**Deliverables**

- **Container hardening:** image vulnerability scanning in CI with a block on critical findings, minimal base images, non-root users, read-only filesystems, resource limits and restart policies in `docker-compose.prod.yml`, Docker host hardening (CIS Docker benchmark), image signing.
- **Security:** vulnerability scanning, third-party penetration test, remediation of all critical and high findings, incident-response tabletop exercise, secrets rotation.
- **Privacy:** finalized candidate notice, retention and deletion jobs by data category, legal-hold support, data export and deletion audit, DPDP review sign-off by counsel, provider data-processing terms reviewed.
- **Fairness:** accessibility audit of the keyboard-operable core flows and contrast; accommodation path tested; scoring consistency check (run the same submissions repeatedly and compare variance); bias review plan for the pilot.
- **Performance and reliability:** load test against the Docker Compose production stack at the agreed pilot concurrency; portal p95 under 2 s excluding model and execution time; backup and restore drills for every named Docker volume, recovery drills including a full stack rebuild from registry images; 99.5% availability monitoring and alerting.
- Cost-per-assessment measurement at representative usage (§16.2 unit-economics gate).
- UAT with design-partner recruiters, SMEs and pilot candidates; support runbooks; Support/Compliance role with logged access.
- API documentation and an operations handbook covering Docker Compose deployment, image-tag rollout and rollback, scaling services, and log access.

**Exit criteria (MVP launch to pilot):** all §16.1 acceptance criteria pass in staging running on Docker Compose; the pilot environment is deployed from the same signed images; no unresolved critical security or data-loss defects; legal sign-off received; design partner accepts UAT.

---

### Phase 8 — Pilot and roadmap (Week 21 onward)

- **Pilot:** run real assessments with human review; measure the §1.2 outcomes (reviewer agreement, interviewer hours saved, completion rate and satisfaction, cost per assessment, report usefulness, fairness indicators). Set the numeric thresholds from baseline data, as the FSD requires.
- **Pilot exit gates (§16.2):** technical reliability, AI governance, assessment validity, candidate fairness, commercial viability, unit economics.
- **Release 1.1:** second model provider (activate the adapter), improved analytics, more languages, richer authoring, ATS integration.
- **Release 1.2:** enterprise SSO, advanced billing with a payment gateway, customer-configurable retention, more assessment types.

---

## 5. Requirements traceability

| FR range | Phase | Notes |
|---|---|---|
| FR-001–005 | 1 (candidate parts in 3) | Isolation tests are a release blocker |
| FR-006–011 | 2 | Hidden-test isolation verified again in 4 |
| FR-012–019 | 3 | FR-019 (Should) is in scope; descoped first if time is short |
| FR-020–029 | 4 | FR-029 (Should): adapter built, second provider in R1.1 |
| FR-030–038 | 5 (instrumentation starts in 3) | FR-038 (Should) is in scope: needed for auditability |
| FR-039–043 | 6 | FR-042 (Should): manual invoicing only in MVP |

**Descoping order if the schedule slips:** FR-042 payment gateway (already deferred) → FR-019 advanced accommodations beyond extra time → FR-004 self-service recovery (admin-assisted reset instead) → organization dashboard analytics depth.

**Never descoped:** tenant isolation, the gateway and its validation, human review, audit trail, and the Docker / Docker Compose standard (§3).

## 6. Team and workstreams (indicative)

| Role | FTE | Focus |
|---|---|---|
| Product manager / BA | 1 | Discovery, backlog, design partner, UAT |
| Tech lead / architect | 1 | ADRs, security design, reviews |
| Backend engineers | 3 | Identity, authoring, gateway, evaluation, billing |
| Frontend engineers | 2 | Admin and recruiter apps, candidate workspace |
| AI/ML engineer | 1 | Gateway policy, validators, evaluation prompts, policy suite |
| QA / automation | 1 | Test automation, policy regression, accessibility |
| DevOps / SRE | 1 | Docker images and Compose files, container registry, CI, sandbox, observability, security tooling |
| UX designer | 0.5 | Wireframes, accessibility, candidate experience |
| Security, legal, SMEs | As needed | Pen test, DPDP review, task and rubric calibration |

Check this staffing against the ₹55–70 lakh approval range (FSD §17.1) during Phase 0 estimation.

## 7. Critical path and key dependencies

1. **Phase 0 decisions** on provider, sandbox and languages unblock Phases 3 and 4.
2. **Tenant, RBAC and audit (Phase 1)** comes before any candidate data is stored.
3. **Gateway policy quality (Phase 4)** is the highest technical risk, so it starts early and gets continuous regression testing.
4. **SME availability** for tasks, hidden tests and rubric calibration (Phases 2 and 5) is the most likely external delay.
5. **Legal and security sign-off (Phase 7)** comes before live candidate data. Start the review in Phase 0 so it does not become the final blocker.

## 8. Risk controls built into the plan

| Risk (FSD §17.3) | Built-in control |
|---|---|
| AI gives too much of the answer | Layered gateway (Phase 4), staged tasks and explanation checkpoint (Phases 2–3), policy regression suite in CI |
| AI scoring inaccurate or biased | Evidence-linked scoring, mandatory human review, SME dry-run review (Phase 5), consistency check (Phase 7) |
| External AI use | Transparent rules and notice, no claim of total prevention, follow-up questions for oral verification |
| Cost growth | Per-session budgets, output caps, cost metering and alerts (Phases 4 and 6) |
| Environment drift between dev, CI and production | One set of Docker images promoted unchanged through every environment; all builds and tests run under Docker Compose (§3) |
| Privacy concern | Notice, purpose limitation, retention jobs, restricted and audited access (Phases 1, 3 and 7) |
| Low adoption | Design partner involved at Phase 0 wireframes, Phase 5 dry runs and Phase 7 UAT |
