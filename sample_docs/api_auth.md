# API Authentication Guide

## Overview

The internal API uses bearer-token authentication for every production request.
Clients must send the token in the `Authorization` header using the format
`Authorization: Bearer <token>`.

## Authentication

API tokens are issued by the identity service after a successful user or service
account login. Tokens expire after 60 minutes. Clients should refresh tokens before
expiration instead of waiting for the first failed request.

The gateway validates the token signature, issuer, audience, and expiration time.
If any validation step fails, the gateway rejects the request before it reaches the
application service.

## Why the API Returns 403

A `403 Forbidden` response means the token was accepted but the caller is not
authorized for the requested resource or action. Common causes include missing
role bindings, using a staging token against production, or calling an endpoint
outside the service account's allowlist.

To resolve a 403, confirm the caller identity, inspect the role binding in the
access-control service, and check that the requested endpoint is listed in the
service account policy. If the policy was recently changed, wait up to two minutes
for the permission cache to refresh.

## Troubleshooting Checklist

1. Confirm the request includes `Authorization: Bearer <token>`.
2. Decode the token and verify the `aud`, `iss`, `exp`, and `sub` claims.
3. Check whether the caller has the required role for the resource.
4. Retry after the permission cache refresh window.
5. Escalate to the identity on-call if the token is valid and the role binding is correct.

