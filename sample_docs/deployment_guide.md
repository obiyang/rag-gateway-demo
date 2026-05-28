# Deployment Guide

## Deployment Flow

Production deployments use a blue-green release process. The new version is
deployed to the inactive environment, health checks are run, and traffic is shifted
only after readiness checks pass.

## Pre-Deploy Checks

Before deploying, verify that database migrations are backward compatible, the
container image has passed vulnerability scanning, and the release notes include
rollback instructions.

## Rollback Procedure

If a deployment fails after traffic shift, rollback by routing traffic back to the
previous healthy environment. Do not run destructive database rollbacks during the
first response window unless the incident commander approves it.

Rollback steps:

1. Freeze additional deployments for the service.
2. Switch the load balancer target back to the previous environment.
3. Confirm health checks and synthetic transactions pass.
4. Notify the incident channel with the restored version.
5. Open a post-deploy follow-up to inspect migration and compatibility risks.

## Failed Deployment Signals

Treat elevated 5xx errors, failed readiness checks, increasing queue depth, or
synthetic transaction failures as rollback triggers. If only non-critical metrics
move, pause the rollout and ask the service owner to evaluate.

