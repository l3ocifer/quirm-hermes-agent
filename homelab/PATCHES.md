# Homelab runtime patches

The image builds [Hermes Agent v1.0.2](https://github.com/NousResearch/hermes-agent/releases/tag/v1.0.2)
from the commit archive pinned in [the Dockerfile](Dockerfile). Its SHA-256 must match before extraction.
The editable install contains the release source and the local patch, without importing the release’s
test fixtures into this repository. The root fork checkout remains useful for history.

[The adapter patch](image/bluebubbles-proxy.patch) follows BlueBubbles into its bundled plugin.

- The cluster proxy, per-agent bearer and authenticated agent-bus webhook remain the configured
  integration. Native text sends use the proxy and report deferred, filtered, held or unconfirmed
  outcomes as such. The adapter does not label ordinary outbound text as an ask or a finished job.
  It never falls back to a direct text send, registers no additional webhook in proxy mode, and
  refuses native media sends that would bypass the proxy.
- First contact resolves to the existing `any;-;<handle>` form. A symbolic target resolves to the
  configured home address. Direct compatibility outside proxy mode still matches chat identifiers
  strictly and does not infer recipients from group participants.
- The build keeps the existing Matrix, graph and agent-specific tooling. The deployment and
  reconciliation switches stay suspended. The gateway will not dispatch Kanban workers.

For another stable release, verify its tag and commit archive, rebase the BlueBubbles patch, and
run the image’s local [smoke tests](image/smoke_release.py). The PR build does not publish an image.
Before activating a workload, check persisted Hermes schedules as well as the rendered CronJobs.
Verify tools, route attribution and authenticated reception on an isolated canary. Do not send to Leo's chat as a test. A rollback repins the previous
known-good image digest while keeping the Deployment scaled to zero.
