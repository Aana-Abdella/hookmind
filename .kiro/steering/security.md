---
inclusion: always
---

# Security and Reliability

- Treat webhook keys as bearer credentials; do not show full keys where a masked value suffices.
- Derive tenant identity from the authenticated principal, not caller-supplied organization IDs.
- Check ownership before returning, retrying, cancelling, or mutating an execution. Prefer indistinguishable not-found responses across tenants.
- Validate URLs and constrain outbound HTTP actions against SSRF, private network, redirect, and credential-forwarding risks before implementing HTTP execution.
- Bound payload sizes, workflow step counts, retries, timeouts, and external API calls.
- Do not put secrets in frontend bundles, fixtures, logs, examples, or Kiro configuration.
- Preserve transaction integrity when queue dispatch fails; document and test any state transitions.
