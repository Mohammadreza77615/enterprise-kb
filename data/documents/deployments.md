---
title: Deployment guide
source: internal://example/deployments
version: 1.0
license: CC0-1.0
---

# Deployment guide

This is fictional sample documentation for the demo organization Atlas.

## Release checklist

Before a production deployment, the release owner checks that tests pass, the change has a reviewer, and a rollback plan is documented. Deployments are allowed Monday through Thursday during the maintenance window.

## Rollback

If the error rate doubles after deployment, the release owner pauses the rollout and restores the previous known-good release. The team then opens an incident if customers are affected.

## Change freeze

During a declared change freeze only emergency fixes approved by the incident commander may be deployed. The release owner records the approval in the change ticket.
