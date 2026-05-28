# Incident Response Handbook

## Severity Levels

Severity 1 incidents affect production availability, data integrity, or security.
Severity 2 incidents affect a major workflow but have a workaround. Severity 3
incidents are localized or low-risk.

## Incident Commander

The incident commander coordinates response, assigns roles, maintains the timeline,
and decides when to escalate. The commander should avoid deep debugging unless the
team lacks an available subject-matter expert.

## First Fifteen Minutes

During the first fifteen minutes, create an incident channel, assign commander and
scribe roles, identify customer impact, and stabilize the system. Prefer reversible
mitigations over risky fixes.

## Communication

Post updates every fifteen minutes for Severity 1 incidents and every thirty minutes
for Severity 2 incidents. Each update should include current impact, mitigation
status, next action, and the expected time of the next update.

## Post-Incident Review

A post-incident review should document the timeline, contributing factors, detection
gaps, and follow-up actions. Follow-ups must have owners and due dates.

