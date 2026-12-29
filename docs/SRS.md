# Software Requirements Specification (SRS)

**Project:** AI-Powered Workflow Automation (FlowForge in parts of the UI)  
**Version:** 1.0  
**Status:** Draft, based on the repository implementation  
**Date:** 2026-11-30

## 1. Introduction

### 1.1 Purpose

This SRS defines the functional and non-functional requirements for the current software in this repository. It is intended for developers, reviewers, testers, and project stakeholders. Requirements describe implemented behavior where verified; proposed or incomplete features are identified separately.

### 1.2 Product scope

The system is a web application for authenticated users to manage tenant-scoped workflows, receive text through workflow webhooks, process the text asynchronously with AI summarization, and inspect execution records. The primary architecture consists of a Next.js frontend, FastAPI API, PostgreSQL database, Redis queue, and Celery worker.

### 1.3 Definitions

| Term | Definition |
|---|---|
| Tenant | Workspace boundary that owns users, workflows, and usage records. |
| Workflow | Named definition containing a webhook trigger and ordered processing steps. |
| Webhook key | Workflow-specific identifier used to address its webhook endpoint; treat as a secret. |
| Execution | Persisted record of a single submitted workflow run. |
| Worker | Background Celery process that executes queued workflow work. |
| BSR/BRS | Business Requirements Specification; see `docs/BSR.md`. |

### 1.4 References

- `README.md`
- `docs/API_REFERENCE.md`
- `docs/WORKFLOW_SCHEMA.md`
- `docs/ARCHITECTURE.md` (contains legacy/aspirational material; the README and current source are authoritative for implemented stack)
- `IMPLEMENTATION_AUDIT.md`

## 2. Overall description

### 2.1 Product perspective

The frontend communicates with the primary FastAPI backend over HTTP. The API persists users, tenants, workflows, execution records, keys, tokens, and usage in PostgreSQL. Webhook requests create execution records and enqueue work through Redis/Celery. A worker evaluates supported steps and stores the final result or error.

### 2.2 User classes

- **Authenticated tenant user:** manages workflows, keys, and execution history for their tenant.
- **Tenant administrator / platform administrator:** accesses role-appropriate team or administrative views where implemented.
- **External webhook caller:** submits workflow input using the workflow webhook key.
- **Operator:** configures and monitors API, database, Redis, worker, and optional AI provider.

### 2.3 Operating environment

- Frontend: Next.js 14, React 18, TypeScript, Tailwind CSS.
- Backend: Python 3.11+, FastAPI, SQLAlchemy, PostgreSQL, Celery, Redis.
- Optional AI dependency: OpenAI API; a local fallback is available.
- The legacy Express/Prisma service under `infra/api-legacy` is outside the primary system boundary.

### 2.4 Design and implementation constraints

- A running PostgreSQL database is required for normal API persistence.
- Redis and a Celery worker are required for asynchronous workflow execution.
- Backend secrets and service URLs are supplied through environment configuration.
- Webhook text size and workflow-definition size are bounded by validation.
- The workflow engine currently supports only AI summarize steps; HTTP steps are represented in the schema but not executable.

### 2.5 Assumptions and dependencies

- The user has a supported browser and network connectivity to the frontend/API.
- The API, database, queue, and worker are deployed with compatible configuration.
- Optional OpenAI operation requires valid server-side credentials and external connectivity.
- API and UI capabilities may differ in completeness; backend behavior defines the authoritative contract.

## 3. External interface requirements

### 3.1 User interface

The frontend shall provide pages for authentication/onboarding and a dashboard with workflow, execution, integration, analytics, account, team, billing-placeholder, and administrative views as represented by the application. Pages shall communicate loading, empty, and error states where implemented. UI availability does not imply that every page has a complete production backend capability.

### 3.2 API interface

The backend shall expose JSON HTTP endpoints under its configured API prefix for authentication, workflows, webhook submission, executions, API keys, analytics, organizations, team, and administration. Health endpoints include `/health`, `/health/live`, and `/health/ready` (prefix behavior depends on application routing).

The webhook request body shall include a `text` string. A successful accepted request shall return an acknowledgement with execution/job identity and pending status. Authenticated resource operations shall use the API's token-based authentication and tenant scoping.

### 3.3 Software interfaces

- PostgreSQL: durable relational persistence through SQLAlchemy.
- Redis: Celery broker and queue transport.
- Celery: background workflow dispatch and processing.
- OpenAI API: optional server-side AI summarization provider.

### 3.4 Communications

Browser-to-API and external caller-to-webhook communication use HTTP/JSON; deployments intended for network exposure should use HTTPS. Redis, PostgreSQL, and AI-provider connectivity are configured by the operator.

## 4. Functional requirements

### 4.1 Authentication and account

- **FR-001:** The system shall allow a user to register with email, password, first name, and last name.
- **FR-002:** The system shall allow a registered user to authenticate and obtain an access token.
- **FR-003:** The system shall support refresh and logout operations for user sessions.
- **FR-004:** The system shall associate users with a tenant and enforce active-account checks for protected operations.
- **FR-005:** The system shall support password reset endpoints/UI; delivery of reset email is outside the verified current capability.

### 4.2 Tenant and authorization

- **FR-010:** The system shall associate workflows and execution records with a tenant.
- **FR-011:** The system shall restrict authenticated workflow and execution queries to the caller's authorized tenant.
- **FR-012:** The system shall support user/admin roles as defined by the backend model.
- **FR-013:** The system shall scope API keys to their owning user and tenant and support key activation/revocation where exposed by the API.

### 4.3 Workflow management

- **FR-020:** An authenticated user shall be able to create a workflow with a name and optional definition.
- **FR-021:** The system shall assign each workflow a unique identifier and webhook key.
- **FR-022:** An authenticated user shall be able to list and retrieve workflows visible to their tenant.
- **FR-023:** An authenticated user shall be able to update workflow name, active state, or definition through supported update operations.
- **FR-024:** An authenticated user shall be able to delete a workflow through the supported API.
- **FR-025:** A workflow definition shall contain a webhook trigger and between 1 and 20 ordered steps.
- **FR-026:** Each step shall have a unique identifier and a supported schema step type (`ai` or `http`).
- **FR-027:** The system shall reject workflow definitions with duplicate step identifiers or invalid field constraints.

### 4.4 Webhook intake and execution

- **FR-030:** The system shall accept webhook requests addressed by workflow webhook key.
- **FR-031:** The webhook payload shall include non-empty text of no more than 20,000 characters.
- **FR-032:** The system shall reject requests for missing, inactive, or invalid workflows according to API behavior.
- **FR-033:** For an accepted request, the API shall persist a pending execution record before dispatching background work.
- **FR-034:** The API shall enqueue execution processing and return without waiting for completion.
- **FR-035:** The worker shall mark an execution as processing when work begins and increment its attempt count.
- **FR-036:** The worker shall process supported steps in declaration order, passing each step's output to the next.
- **FR-037:** The worker shall perform AI summarization for supported AI summarize steps.
- **FR-038:** If the configured AI provider is unavailable or not configured, the AI service shall use its implemented fallback behavior where applicable.
- **FR-039:** On successful completion, the worker shall persist output, success status, and updated timestamp.
- **FR-040:** On terminal failure, the worker shall persist failed status and an error message.
- **FR-041:** The worker shall retry failed processing according to its configured Celery retry policy, currently up to three retries.
- **FR-042:** The worker shall update tenant usage totals for successful and terminally failed executions.
- **FR-043:** The worker shall fail an HTTP step as unsupported in the current implementation.

### 4.5 Execution history and usage

- **FR-050:** An authenticated user shall be able to list execution records visible to their tenant.
- **FR-051:** An authenticated user shall be able to retrieve an execution detail visible to their tenant.
- **FR-052:** Execution detail shall expose available input, output, status, timestamps, attempts, and error information.
- **FR-053:** The system shall provide usage/analytics information based on stored usage data.
- **FR-054:** The system shall expose retry/cancel operations only according to implemented API behavior and authorization checks; these operations require security review before public deployment.

### 4.6 Operations and administration

- **FR-060:** The system shall provide a basic health endpoint.
- **FR-061:** The liveness endpoint shall indicate that the API process is responsive.
- **FR-062:** The readiness endpoint shall check database and Redis connectivity.
- **FR-063:** Administrative API/UI features shall be limited to authorized roles where implemented.

## 5. Data requirements

### 5.1 Core entities

- **User:** tenant association, unique email, password hash, name, role, active state, creation timestamp.
- **Tenant:** name, unique slug, creation timestamp.
- **Workflow:** tenant and owner association, name, unique webhook key, active state, JSON definition, timestamps.
- **Execution/log entry:** tenant and workflow association, input text, optional output, status, optional error, attempts, timestamps.
- **API key:** tenant and user association, display prefix, stored key hash, active state, creation timestamp.
- **Usage summary:** tenant, plan enum, total/success/failed execution counters, update timestamp.

### 5.2 Data integrity

- Primary identifiers shall be unique.
- Email, tenant slug, webhook key, and API key hash shall be unique as enforced by the data model.
- Foreign-key relationships shall preserve tenant/user/workflow ownership relationships.
- Workflow and execution data shall be queried with tenant ownership constraints.

### 5.3 Retention and privacy

Retention periods, deletion schedules, data export, and privacy classification are not defined in the repository and shall be specified by the product owner before production operation.

## 6. Non-functional requirements

### 6.1 Security

- **NFR-SEC-001:** Passwords shall be stored as hashes, never as plaintext.
- **NFR-SEC-002:** Access to protected APIs shall require valid authentication.
- **NFR-SEC-003:** Tenant-owned resources shall be authorized by tenant ownership on every relevant request.
- **NFR-SEC-004:** API keys shall be stored as hashes, with only a prefix retained for identification.
- **NFR-SEC-005:** Secrets, including JWT secrets and AI credentials, shall be configured outside source control.
- **NFR-SEC-006:** Webhook keys shall be treated as credentials and kept out of public logs and source code.
- **NFR-SEC-007:** Execution retry and cancel endpoints shall enforce tenant authorization before accessing or mutating execution state; current audit notes identify a gap requiring correction.

### 6.2 Reliability and availability

- **NFR-REL-001:** Accepted webhook requests shall have a durable execution record before asynchronous dispatch.
- **NFR-REL-002:** Background processing failures shall be represented in persisted execution state after retry exhaustion.
- **NFR-REL-003:** Production availability and recovery objectives are TBD; aspirational values in the blueprint are not verified service commitments.

### 6.3 Performance and capacity

- **NFR-PERF-001:** Webhook acknowledgement shall not wait for AI processing completion.
- **NFR-PERF-002:** Request payload and workflow sizes shall remain within validation bounds.
- **NFR-PERF-003:** Quantitative latency, throughput, concurrency, and retention targets are TBD and require load testing and owner approval.

### 6.4 Usability and accessibility

- **NFR-USE-001:** The dashboard shall make workflow and execution status understandable to the user.
- **NFR-USE-002:** The UI shall provide feedback for loading, empty, successful, and failed operations where applicable.
- Accessibility conformance targets are TBD.

### 6.5 Maintainability and portability

- **NFR-MNT-001:** Frontend, API, persistence, and background processing shall remain separable deployable components.
- **NFR-MNT-002:** Workflow definitions shall be validated at API boundaries.
- **NFR-MNT-003:** New workflow step types should be addable without changing the public execution-record concept.
- **NFR-MNT-004:** Local setup and deployment documentation shall match the actual repository paths and service topology.

## 7. Workflow status model

Persisted execution statuses in the current data model are:

| Status | Meaning |
|---|---|
| `PENDING` | Recorded and waiting for background processing. |
| `PROCESSING` | Worker has started execution. |
| `SUCCESS` | All supported configured steps completed and output was saved. |
| `FAILED` | Processing failed after retry policy was exhausted. |

## 8. Acceptance criteria

The current system satisfies its core demonstration scenario when:

1. A user can register or sign in and create a workflow in their tenant.
2. The workflow has a webhook key and a valid definition containing an AI summarize step.
3. A valid webhook payload receives an acknowledgement and creates a pending execution.
4. With Redis and a worker running, the execution progresses to success and contains output, or reaches failed with an error when processing cannot complete.
5. The authorized user can retrieve the execution and usage view.
6. A user from another tenant cannot access the workflow or execution through normal tenant-scoped read operations.

## 9. Traceability summary

| Business requirement | Related SRS requirements |
|---|---|
| BR-01 | FR-001–005, FR-020–024 |
| BR-02 | FR-010–013, FR-050–052, NFR-SEC-003, NFR-SEC-007 |
| BR-03 | FR-020–027 |
| BR-04 | FR-030–032 |
| BR-05 | FR-033–034, NFR-PERF-001 |
| BR-06 | FR-035–043 |
| BR-07 | FR-039–041, FR-050–052 |
| BR-08 | FR-050–053 |
| BR-09 | FR-060–062 |
| BR-10 | NFR-MNT-003 |

## 10. Items requiring stakeholder decision

- Final product name (repository uses both AI-Powered Workflow Automation and FlowForge).
- Supported roles and team administration permissions.
- Execution retry/cancel contract and authorization remediation.
- Data retention, privacy, user deletion, and AI-provider data policy.
- Production security controls, deployment topology, backup/restore, and operational objectives.
- Whether HTTP steps, scheduling, additional AI operations, email, and billing are committed roadmap scope.
- API versioning and compatibility policy.

