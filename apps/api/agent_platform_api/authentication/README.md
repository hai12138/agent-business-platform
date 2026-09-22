# Authentication boundary

`AuthenticationVerifier.verify(token)` returns only immutable
`AuthenticatedExternalIdentity(issuer, subject, client_id=None)` or a sanitized
`AuthenticationError`. Resolve that external key against the platform's current, separately
typed Human/Service bindings afterward. A client ID, username, JWT role or email never selects
the platform principal type or confers permission.

## Keycloak adapter

`KeycloakIntrospectionVerifier(issuer, audience, client_id, client_secret, timeout=5.0,
allow_loopback_http=False)` uses the supported issuer-relative
`/protocol/openid-connect/token/introspect` endpoint. The confidential client's credentials
must be supplied by deployment configuration, not request fields. The adapter authenticates
using HTTP Basic with OAuth form-encoded credential components and sends the token only in a
POST form body. It does not persist tokens/credentials, obtain passwords/refresh tokens,
decode JWT claims locally, or access any Keycloak database.

HTTPS uses the standard-library default verifying TLS context. Ambient HTTP proxies and all
redirects are disabled, so credentials cannot be forwarded to a redirect target. The explicit
HTTP exception accepts only literal `127.0.0.1` or `::1` for isolated development/testing; it
is off by default. There is no request-supplied issuer, discovery URL or alternate endpoint.

Every verification performs fresh introspection: no successful-result cache or network-error
fallback. All HTTP/network/parser failures become the same safe authentication error. Network
socket timeout is configurable from greater than zero through 30 seconds. Tokens are limited
to 16 KiB of bearer-token characters; JSON responses to 64 KiB. Non-JSON/encoded bodies,
duplicate keys and nonstandard JSON constants are rejected.

The platform's strict Keycloak access-token profile requires `active: true`, an exact trusted
`iss`, a nonempty `sub`, the configured `aud` (string or string list), future integer `exp`,
and `token_type: Bearer`. Present `nbf`/`iat` must be integer times not in the future.
`client_id` is optional metadata only. Missing required facts fail closed. Refresh/ID tokens,
delegation (`act`) and proof-bound (`cnf`) tokens are not silently treated as ordinary bearer
tokens: their additional actor/proof verification is not supported in this boundary.

## Sources and evidence

- [Keycloak supported OIDC endpoints](https://www.keycloak.org/securing-apps/oidc-layers)
  documents introspection and confidential-client use.
- [RFC 7662](https://www.rfc-editor.org/rfc/rfc7662.html), sections 2 and 4, defines the
  request/response, TLS verification and freshness considerations. Its optional response
  fields do not weaken this platform's explicitly stricter fail-closed profile.
- [Pinned Keycloak 26.7.4 provider source](https://github.com/keycloak/keycloak/blob/26.7.4/services/src/main/java/org/keycloak/protocol/oidc/AccessTokenIntrospectionProvider.java)
  confirms the public response's `client_id`, `token_type`, `active` and possible `act` fields.
  This is read-only compatibility evidence, not a private implementation integration.

`tests/test_authentication.py` exercises the public verifier through a synthetic local HTTP
identity-provider boundary. It proves adapter behavior, not a real account/login or real
Keycloak deployment validation. Production realm audience mapping, TLS trust, confidential
client permissions and secret provisioning remain deployment prerequisites. No dependency
was added for this adapter.
