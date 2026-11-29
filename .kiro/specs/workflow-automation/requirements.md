# Requirements: Webhook Workflow Automation

## User needs

1. As an authenticated user, I can create, list, inspect, update, enable, disable, and delete my workflows.
2. As a workflow owner, I can define a webhook trigger and an ordered list of supported steps, with invalid or duplicate step definitions rejected.
3. As an external caller with a workflow webhook key, I can submit bounded text to an enabled workflow and receive an execution identifier and initial status.
4. As an owner, I can inspect execution input, output, status, attempts, and failure information for workflows in my tenant.
5. As an owner, I can retry a failed execution and cancel an execution that has not completed, subject to explicit state-transition rules.
6. As an owner, I can distinguish pending, processing, successful, and failed runs and understand whether optional AI service configuration is needed.

## Acceptance criteria

- Workflow and execution access is scoped to the authenticated user's tenant and ownership rules.
- A webhook for a missing or disabled workflow returns not found without creating an execution.
- Accepted webhook requests persist an execution before asynchronous processing and return its identifier.
- Supported steps execute in declaration order; unsupported operations fail clearly and do not produce a success state.
- Execution state and output are persisted and exposed through authenticated endpoints.
- Retry/cancel operations authorize the execution before revealing or changing its associated workflow or state.
- Payload and workflow definition sizes/counts remain bounded.

## Current baseline and gaps

The current implementation supports webhook triggers and AI summarize steps. The HTTP step type is accepted by schema but explicitly fails at runtime. Scheduling, arbitrary integrations, and real billing are not part of this specification's supported baseline. See `IMPLEMENTATION_AUDIT.md` for repository findings.
