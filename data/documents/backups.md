---
title: Backup and recovery
source: internal://example/backups
version: 1.0
license: CC0-1.0
---

# Backup and recovery

This is fictional sample documentation for the demo organization Atlas.

## Schedule and retention

The Atlas database is backed up every night. Daily backups are retained for 30 days, and monthly backups are retained for one year.

## Restore process

Only the operations team may restore a production backup. Before restoring, they record the requested recovery point and notify the service owner. The team validates the restored data before returning the service to users.

## Recovery exercises

The operations team tests a restore in an isolated environment every quarter. The exercise records the actual restore duration and any missing steps in the recovery runbook.
