# Business Requirements Specification (BRS)

**Project:** AI-Powered Workflow Automation (FlowForge in parts of the UI)  
**Version:** 1.0  
**Status:** Draft, based on the repository implementation  
**Date:** 2026-11-30

## 1. Purpose

This document describes the business goals, stakeholders, scope, and business-level requirements for the current project. It reflects the capabilities described in the README and implemented in the primary FastAPI backend and Next.js frontend. It is not a commitment that proposed roadmap features are available.

## 2. Business context

Organizations and individual users need a simple way to automate repeatable text-processing work and inspect its outcomes. The project provides a web dashboard to manage workflows and a webhook interface through which an external system can submit text. Work is queued for asynchronous processing, and the result and execution state are saved for later review.

The current product is an early-stage demonstration and foundation. It is not yet a general-purpose integration marketplace or a production SaaS offering with service-level guarantees.

## 3. Business objectives

- Let users create and manage webhook-triggered workflows.
- Accept text input from external systems without requiring synchronous AI processing in the caller's request.
- Apply ordered AI summarization steps and retain their execution outcome.
- Give users visibility into workflow activity, execution status, and basic usage.
- Keep each tenant's workflows and execution records isolated from other tenants.
- Provide an extensible foundation for additional action types and operational capabilities.

## 4. Stakeholders and user classes

| Stakeholder / user | Interest and responsibility |
|---|---|
| Tenant user | Registers, signs in, manages workflows and API keys, submits or integrates webhook requests, and reviews executions. |
| Tenant administrator | Manages tenant resources and team access where supported by the application. |
| Platform operator | Maintains API, worker, database, queue, configuration, and system health. |
| External calling system | Sends an authorized text payload to a workflow webhook and receives an acknowledgement. |
| Product owner / developer | Defines the product scope, maintains the implementation, and prioritizes future capabilities. |

## 5. Scope

### 5.1 In scope for the current system

- Email/password account authentication and token-based sessions.
- Tenant-scoped workflow management, including workflow definitions and active state.
- Webhook-triggered workflow execution with text input validation.
- Asynchronous dispatch through Celery and Redis.
- Ordered AI summarization steps through an optional server-side OpenAI integration or local fallback.
- Persisted execution status, input, output, attempt count, and error information.
- Dashboard access to workflows, executions, analytics/usage, integrations, team, settings, and administrative pages, subject to actual backend support.
- Basic usage counts and system health endpoints.

### 5.2 Out of scope for the current system

- Execution of HTTP connector actions (the schema accepts an HTTP step, but the worker reports it as unsupported).
- Scheduled or timer-triggered workflows.
- General event triggers, database actions, or arbitrary AI transform/extract operations.
- Production billing, paid plan enforcement, payment processing, or invoicing.
- Email delivery for account verification or password recovery.
- Production deployment, availability guarantees, or a verified operating SLA.
- A marketplace or broad set of third-party integrations.

## 6. Business process overview

1. A user creates an account and obtains access to a tenant workspace.
2. The user creates a workflow with a webhook trigger and one or more supported AI summarization steps.
3. An external caller submits text to the workflow's webhook endpoint.
4. The API validates the request, records a pending execution, and queues the execution identifier.
5. A worker processes the steps in their declared order and records the output or failure.
6. The user reviews execution history and basic usage through the dashboard/API.

## 7. Business requirements

| ID | Requirement | Priority |
|---|---|---|
| BR-01 | The system shall provide authenticated users with a dashboard for managing their automation workspace. | Must |
| BR-02 | The system shall isolate tenant-owned workflows and execution data so users cannot access another tenant's resources. | Must |
| BR-03 | The system shall allow an authorized user to create, view, update, activate/deactivate, and delete workflows, subject to available API operations. | Must |
| BR-04 | The system shall expose a workflow-specific webhook endpoint for receiving text input. | Must |
| BR-05 | The system shall acknowledge accepted webhook requests without waiting for the full workflow to finish. | Must |
| BR-06 | The system shall execute supported workflow steps asynchronously and in their configured order. | Must |
| BR-07 | The system shall retain execution status and result/error information for user review. | Must |
| BR-08 | The system shall provide basic execution and usage visibility through dashboard or API views. | Should |
| BR-09 | The system shall provide operators with health information for the API and its database/queue dependencies. | Should |
| BR-10 | The platform shall be structured so that new workflow step types can be added in future iterations. | Should |

## 8. Business rules and constraints

- A workflow definition has a webhook trigger and between 1 and 20 steps; step identifiers must be unique.
- The webhook accepts a non-empty `text` field with a maximum length of 20,000 characters.
- The currently supported worker step is AI summarization. Unsupported operations and HTTP steps fail execution.
- Workflows and execution records are associated with a tenant.
- Execution processing is asynchronous and depends on a running Redis broker and Celery worker.
- OpenAI is optional; behavior depends on configured backend settings and AI service availability.
- The primary implementation is the FastAPI service in `apps/backend`; `infra/api-legacy` is not the primary API.

## 9. Assumptions and dependencies

- The user or integrating system has network access to the API and possesses the appropriate workflow webhook identifier.
- PostgreSQL is available for durable application data.
- Redis and a Celery worker are available for background processing.
- OpenAI credentials may be configured for externally hosted summarization; otherwise the implemented local fallback may be used.
- The project owner will define operational limits, data retention, privacy requirements, and deployment target before production use.

## 10. Success measures

For the current demonstration, success means a user can authenticate, create a workflow, submit a valid webhook payload, observe a queued execution, and later inspect its success/failure and output. Product-level KPIs, throughput targets, service-level objectives, and commercial targets have not been established in the repository and require owner definition.

## 11. Risks and open business decisions

- Production exposure requires resolving the cross-tenant execution retry/cancel access issue documented in `IMPLEMENTATION_AUDIT.md`.
- The owner must decide whether the target customer is an individual, a small team, or a larger organization; current data model and role capabilities are limited.
- Data retention, privacy, deletion, and AI-provider data-handling expectations are not specified.
- The product's supported workflow actions and failure/retry behavior need to be defined before claiming broad automation support.
- Pricing, plan limits, and billing are not established as functioning product capabilities.

## 12. Approval

| Role | Name | Approval / date |
|---|---|---|
| Business owner | TBD | TBD |
| Technical owner | TBD | TBD |

