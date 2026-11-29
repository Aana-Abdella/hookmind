# Tasks: Workflow Automation

- [x] Persist workflow definitions with a webhook trigger and bounded, uniquely identified steps.
- [x] Validate webhook payloads and create pending execution records.
- [x] Dispatch executions to a Celery worker and persist ordered AI summarize results.
- [x] Expose workflow and execution API operations and dashboard pages.
- [ ] Fix tenant authorization ordering in retry and cancellation endpoints; add cross-tenant regression tests.
- [ ] Define legal execution state transitions and make retry/cancel idempotent under worker races.
- [ ] Make queue dispatch failure recoverable without leaving permanently pending records.
- [ ] Align Docker Compose build contexts and environment configuration with `apps/` and `infra/`.
- [ ] Implement outbound HTTP steps only after SSRF, redirect, timeout, and response-size protections are specified and tested.
- [ ] Add an end-to-end demonstration guide based on the verified local stack.
