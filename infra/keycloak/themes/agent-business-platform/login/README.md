# Product login theme

This presentation-only theme inherits the installed, locked Keycloak **26.7.4**
`keycloak.v2` login templates, fields, buttons, errors, password visibility,
authentication-session checks and keyboard behavior. It does not override
`login.ftl`, `template.ftl`, forms, authenticators or JavaScript. The only FreeMarker
override is a static localized help footer. Brand HTML uses the existing sanitized
`loginTitleHtml` message hook. CSS preserves the product login's two-column desktop
composition and provides the existing single-column mobile adaptation.

The local `logo.jpg` is byte-for-byte the existing `apps/web/public/assets/logo.png`
asset; its extension reflects the original JPEG content. No image is fetched from
another origin. Native inherited assets are supplied by the locked image.

English and `zh-CN` bundles provide equivalent help and failure states. Keycloak
chooses the locale through its existing locale policy; this theme does not alter
realm locale settings. Chinese presentation requires the effective locale to be
`zh-CN`. Wrong-account, wrong-password and temporarily/permanently locked account
messages remain indistinguishable. Authentication success does not imply platform
business/model authorization.

## Integration boundary

Mount the enclosing `agent-business-platform` directory read-only at
`/opt/keycloak/themes/agent-business-platform` through the approved deployment entry.
For the product web client only, select Login theme `agent-business-platform`
(`attributes.login_theme`). No realm-wide/admin theme, issuer, redirect URI,
web origin, authentication flow, password policy, identity binding or grant change
is required. Product-brand acceptance requires both theme availability and client selection.
Automatic PKCE still authenticates safely with the configured provider theme while
selection is pending; that is not product-brand acceptance. This directory does not
deploy itself or change existing state.

The product must start each login with fresh state and PKCE, then process the existing
callback before entering the workspace. Never link directly to a static authorization
URL. Keep failed callbacks retryable and prevent platform logout from immediately
re-entering through a still-active identity-provider SSO session. The technical realm
path remains in the issuer URL; presentation does not rename or hide that URL.

Run `python -m pytest tools/local_acceptance/test_login_theme.py` from the repository
root with the existing development environment. These are static safety checks, not
Keycloak rendering, browser, accessibility or real authentication acceptance. After
deployment, verify the native editable fields, safe form target, keyboard operation,
brand/error rendering, responsive layouts, callback and logout using the real pinned
service. The Human enters their credentials without sharing them with automation.

## Pinned public sources

- [Native login form](https://github.com/keycloak/keycloak/blob/26.7.4/themes/src/main/resources/theme/keycloak.v2/login/login.ftl)
- [Native page template](https://github.com/keycloak/keycloak/blob/26.7.4/themes/src/main/resources/theme/keycloak.v2/login/template.ftl)
- [Native theme properties](https://github.com/keycloak/keycloak/blob/26.7.4/themes/src/main/resources/theme/keycloak.v2/login/theme.properties)
- [Sanitized brand HTML](https://github.com/keycloak/keycloak/blob/26.7.4/services/src/main/java/org/keycloak/theme/KeycloakSanitizerPolicy.java)
- [Client theme selector](https://github.com/keycloak/keycloak/blob/26.7.4/services/src/main/java/org/keycloak/theme/DefaultThemeSelectorProvider.java)
- [Client Login theme UI](https://github.com/keycloak/keycloak/blob/26.7.4/js/apps/admin-ui/src/clients/add/LoginSettingsPanel.tsx)


## Existing dedicated environment

Use the bounded `tools.local_acceptance.refresh_login_theme` entry with the explicit
`refresh_local_login_theme` operator record. Its default action is plan-only. The
refresh validates the three existing dedicated services, locked images, loopback
ports and original database volumes; only Keycloak is recreated, without pulling an
image or starting dependencies. Public database metadata, including start times,
must remain identical. It never initializes a realm, grants access or changes a
client. Existing login attempts may need to restart at the product login entry.

A Human using their existing Keycloak management session selects this theme under
`local-acceptance-manual` → Clients → `local-acceptance-web` → Login theme. Set the
realm's Internationalization default locale to `zh-CN` with `zh-CN` and `en` supported.
The agent does not extract or reuse that Human's credential/session. The realm example
includes these presentation defaults for a future explicitly initialized environment;
never import that example over the existing realm.
