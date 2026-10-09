# Local manual model entry — concrete operator decision packet

Status: **BOUNDED INITIALIZATION APPROVED; engineering gates remain**, 2026-10-09.
Branch: `codex/s6-c5-runtime-20261008`; Provider checkpoint: `3cab5ab`.
Authority: [CR-S6-LOCAL-MODEL-001](CR-S6-LOCAL-MODEL-001-web-secret-test.md)
A1+A2+A3 development approval and CR-S5-RMD-001 A3. This packet does not
authorize a real model call.

The Human approved the enumerated environment/accounts/TEST permissions on
2026-10-09 at 01:59 UTC in the coordinating task. The Human subsequently retained
HTTPS certificate verification at 02:04 UTC. Browser CA import, Human passwords
and API Keys remain Human actions. Chrome isolation is being investigated;
Firefox installation/profile creation is paused during that choice. No system or
user Keychain trust change, paid Provider call or later migration is implied.

The requested decision is to establish the following new, isolated local TEST
environment so the Human can log in and enter their own API Key. Engineering,
synthetic tests, ordinary source preparation and local checkpoint commits are
already authorized. Actual new services, certificate/trust operations, initial
identities and grants are separately gated by the approved CR: “Stop before any
secret setup, initial Human binding/grants, trust action ... without its explicit
bounded authorization.” A Docker `up` alone does not produce a usable login.

## Exact proposed resources and effects

| Item | Proposed value and effect |
| --- | --- |
| Web | `https://localhost:19443`, listening only on `127.0.0.1`; existing Web and fixed HTTPS API proxy |
| API | `https://localhost:19444`, loopback, single process, TEST, no reload; memory-only credential store |
| Keycloak | `https://localhost:19445`; realm `local-acceptance-manual`; issuer ends `/realms/local-acceptance-manual` |
| PostgreSQL | `127.0.0.1:55434` / `local_acceptance_platform`; `127.0.0.1:55435` / `local_acceptance_identity` |
| Docker | new project `local_acceptance_manual`, network `local_acceptance_manual_default`; three services `platform-db`, `keycloak-db`, `keycloak` |
| New volumes | `local_acceptance_platform_data`, `local_acceptance_identity_data`; any existing name/project/port collision stops startup |
| Images | only existing `infra/images.arm64-dev.lock.json` ARM digest pins, `--pull never`; no dependency or image promotion |
| Local state | new ignored project directory, directory mode 0700 / generated service credentials 0600; retained on failure; no older volume or secret reuse |
| Provider mode | initially synthetic and real-call admission closed; no model selection, paid request, external notification or supplier credential reading by the agent |

Approval permits creating only these fresh resources and starting their local
processes after implementation checks pass. It would not authorize deleting,
resetting, converting or adopting old resources, automatic rollback/down, or
global Docker-context changes. A failed check retains state and reports the cause.

## Certificate and browser trust decision

Proposed certificate generation: one new local test CA (30-day validity), one
server certificate (7 days, SAN `localhost`, server authentication only), RSA 3072,
new 0600 private files outside the Web tree. The CA private key is never mounted
into a service. Selected server key is read only by explicitly started local TLS
processes; it is not copied into source, browser assets, logs or evidence.

Python trusts an explicit process bundle containing its ordinary public roots plus
the local CA; Node uses `NODE_EXTRA_CA_CERTS` for that process. Neither operation
modifies macOS Keychain, global CA files or disables TLS verification. Local
certificate hostname/expiry/chain checks must pass before service startup.

Read-only inventory found Chrome 154 installed and no Firefox in the standard
system/user application locations. Prefer a dedicated, unsynced Chrome profile
(separate User Data Directory) and the Human personally importing the public CA
through `chrome://certificate-manager`, Local certificates / Installed by you /
Trusted Certificates. Do not use the macOS imported-certificates management link,
which opens platform certificate management, or an incognito window.

[Chromium's official FAQ](https://chromium.googlesource.com/chromium/src/+/main/net/data/ssl/chrome_root_store/faq.md)
documents the Chrome 134+ manager. The
[official factory](https://chromium.googlesource.com/chromium/src/+/main/chrome/browser/net/server_certificate_database_service_factory.cc)
constructs its user certificate database from the profile path and redirects
incognito to the original profile. This isolates the new imported CA to the
dedicated profile; it does not remove existing OS/enterprise trust inheritance.
No browser was opened, no profile created and no trust modified in this check.
Actual menu availability, import and normal TLS validation remain Human checks.
If this profile-local import is unavailable or opens Keychain, stop that route and
use the already approved Firefox dedicated-profile alternative. No TLS warning
bypass, Keychain write or enterprise policy change is authorized.

Keycloak will run as the current non-root host UID with GID 0, using the locked
image's existing group-writable application directories. The launcher computes the
UID, rejects root and refuses an effective Compose mismatch. Selected key stays
owned by that UID at 0600 and is mounted read-only; no private-key copy or broader
permissions. Cached image metadata supports this choice, but Docker Desktop UID
mapping and actual TLS readability still require the first authorized startup check.

## Named accounts, binding and least privilege

Create accounts by these recognizable names; do not ask the Human to invent or
copy an abstract subject UUID in advance. Realm import contains no users/passwords.
After account creation, use the trusted local Keycloak administrative interface to
resolve exactly one enabled user for each approved exact username, then verify
realm/issuer and generated user ID before creating its platform binding. Ambiguity,
disabled accounts or a different issuer stops the operation. Human passwords are
entered by the Human directly in Keycloak; API Keys are entered directly in Web.

| Account | Proposed authority |
| --- | --- |
| `local-bootstrap` | Temporary new Keycloak master bootstrap administrator, needed for realm/client/account creation. This is identity-administration authority; it grants no platform model right by itself. |
| `local-access-admin` | Enabled Human bound to the exact new realm. Existing one-time TEST platform access bootstrap only: identity/user/organization/role/assignment/policy administration as enumerated by `ADMIN_ACTIONS`. This is powerful permission-administration authority and can grant other catalog rights, but has no automatic model, Business or runtime right. |
| `local-model-tester` | Separate enabled Human, exact verified realm subject binding, no access-administrator role. Receives only the explicitly approved TEST rights below. |

Initial setup operator rights are distinct from normal tester rights. All proposed
configuration rights use Platform domain and TEST environment. `model_registry:create`
and `model_policy:create` require `all` because no object ID exists at creation.
After creation, Registry `read/update` and Policy `read/update` use `explicit_resources`
for the one nominated new Registry ID and one new Policy ID respectively.
`data_egress_policy:read/update` uses `explicit_resources` for nominated new policy
IDs (at most one Platform policy and one Business policy), never installation-wide
`all`. Exact generated IDs must be recorded before these policies are written; they
are not yet available and will not be guessed. No model, tariff or outbound content
is approved by these metadata rights. Real-call admission remains separate.
No automatic inherited model role or grant to every logged-in Human is allowed.

Proposed tester grants, resolved to newly created IDs before writing policies:

| Resource/action | Scope and practical effect |
| --- | --- |
| `model_registry:read/update/test_connection` | exact nominated new Registry ID, TEST; read metadata, bind/revoke a credential reference and request a bounded test; no Registry creation/disable or arbitrary model change approval |
| `model_credential:read/provision/use/revoke` | exact nominated Registry ID using `explicit_resources`, TEST; inspect status, enter/replace volatile material, use an admitted test and revoke it; service separately enforces credential ownership; no key readback |
| `model_policy:read` | exact nominated policy ID, TEST; observe effective policy; no policy widening |
| `business_definition:create` | TEST creation entry point, no existing resource ID; permits creation of a draft owned by this Human |
| `business_definition:read/propose` | only this Human's own TEST drafts; ask Analyst and inspect question/proposal evidence |

Registry has no owner fact: SELF must not be used to manufacture parent authority.
Credential authorization uses the Registry ID as its resource ID; first provisioning
has no existing credential owner, so `self_owned` is insufficient. The verified
minimum uses `explicit_resources` for Registry and credential, `all` for Business
creation, and `self_owned` for Business read/propose, all in Platform/TEST. No confirm, freeze, bind, publish, Action,
Business runtime, notification-send or production permission is included. Existing
Registry update is a broad metadata action rather than a credential-only action;
its exact-ID boundary and independent Provider admission prevent it from silently
authorizing a new model/destination. This effect requires explicit approval.

## Prepared execution order after approval

1. Record the Human's selected trust approach and bounded approval reference;
   preflight fresh resource names, loopback ports, locked images and TLS file access.
2. Generate new approved local certificates/service credentials without outputting
   private material; Human performs the chosen browser trust step.
3. Start only the three new Compose services. Apply an explicit reviewed migration
   list to the fresh platform DB (no glob, old DB, or unqualified 0060 Runtime).
   Record exact migration names/hashes and verify the resulting schema.
4. Import the reviewed `infra/local-acceptance/realm.example.json`: public Web
   Code+PKCE S256 client, exact redirect `/login`, exact Web origin, API audience;
   no password grant, wildcard redirect or service-account permission. Configure
   the new API introspection client secret locally without printing it.
5. Create the named accounts, Human sets passwords, resolve and verify the actual
   subjects, bind each Human, perform the existing one-time access bootstrap and
   apply only the approved policies with their exact generated resource IDs.
6. Start the API/Web through the dedicated closed launchers; verify local TLS,
   OIDC login, denied/allowed rights, migrations and synthetic same-process work.
   Human completes browser/visual checks; no browser/CUA automation is authorized.
7. Keep actual Provider admission closed until a **separate** exact provider/model,
   current published price/currency, total money/attempt ceilings, expiry, permitted
   destination/egress and approved synthetic context record is approved. Human then
   enters their key. No such paid-call approval is contained in this packet.

Current limitations: preparation has offline and synthetic PostgreSQL validation;
actual Keycloak key access/TLS/login and Analyst real-provider receipt/same-process
worker are not yet qualified. No new
service, certificate, trust, account, binding or grant has been executed. The
approval is recorded above; execution still requires passing technical gates.

## Exact bootstrap catalog and migration snapshot — 2026-10-09

Read-only recheck found no Firefox, Firefox Developer Edition or Nightly in the
standard system/user Applications directories, and no matching Spotlight bundle
record. No browser was opened or installed. This is the observed local inventory,
not an assertion that every unindexed external disk was searched.

The existing bootstrap grants exactly **46** actions, each Platform/TEST,
scope `all`, only to `local-access-admin` through its bootstrap role:

| Resource | Exact actions |
| --- | --- |
| `platform_user` | `read`, `create`, `update` |
| `identity_provider` | `read`, `create`, `update` |
| `identity_binding` | `read`, `create`, `delete` |
| `service_identity` | `read`, `create`, `update` |
| `service_identity_binding` | `read`, `create`, `delete` |
| `organization` | `read`, `create`, `update` |
| `organization_unit` | `read`, `create`, `update`, `delete` |
| `organization_membership` | `read`, `create`, `update` |
| `external_organization_binding` | `read`, `create` |
| `platform_role` | `read`, `create`, `update`, `delete` |
| `business_role` | `read`, `create`, `update`, `delete` |
| `platform_role_assignment` | `read`, `assign`, `revoke` |
| `business_role_assignment` | `read`, `assign`, `revoke` |
| `service_role_assignment` | `read`, `assign`, `revoke` |
| `permission_policy` | `read`, `update` |

The following **61** existing migration texts are fixed to source commit
`3cab5ab3f45c45c1e695d889e9d98473eb6f6089`. SHA-256 is over UTF-8 with normalized
LF, exactly the text the preparation runner verifies and executes. Existing files
were not normalized or rewritten. The canonical sorted manifest SHA-256 is
`d7492ee33bf37f53d9abc847135a112850a81b29b2b6ef12a269d0c215164d0e`. The runner does not glob or apply 0060.

This snapshot passed a complete atomic installation and rollback fault check on
a newly named synthetic ARM database; it has not run on the manual database.
Future Analyst 0063 is not in this snapshot;
its name/hash and validated compatibility must be supplied as a precise addition
before the actual manual database can include it.

| Migration | SHA-256 |
| --- | --- |
| `0001_identity.up.sql` | `e5e6a26dbf50faff16cea881b939e3e0b184eb4c610c5306a8a235d25765b915` |
| `0002_organization.up.sql` | `fdb085f9d9b3d980b0393cfd1e3842e4b4ceab9a4439a14b3f52b14da46fb7c1` |
| `0003_role_catalog.up.sql` | `af307fdb88cbd3b2034b1689703c8c0a32f12168e458d606dc2846bd186a5009` |
| `0004_access_control.up.sql` | `942ce7d5c9e338efa8c5133a1f08e452c33d86b0865eaf2f5b11d7b81d6f51ae` |
| `0005_business_modeling.up.sql` | `09764e674cfa19394d0c4f25b964ae27f11f65f920c8edd7909686462b20925f` |
| `0006_business_proposal_rejection.up.sql` | `79c19989b6955e86e414adf3060dbc0584b19e54e357d5648a2fb6373fa6b5a9` |
| `0007_business_dependency_guard.up.sql` | `f8de04f85dd2aabf64bab47a69a6dfbc8d0c2ea95b23438191c0d89c9068f592` |
| `0008_workflow_runtime.up.sql` | `d190110d369ebfb28573ab9308f6b42d0ba2ca2e2e94f835d8e2c3977257df12` |
| `0009_runtime_fact_guards.up.sql` | `178c9fb593318042e9d0d48d10a774a0bde75ec6c7e645a027b1bc86c5221fed` |
| `0010_human_task_facts.up.sql` | `2210777d92e64575583b1303fb3c397f9d67869ebdff244b4c81ed36e0fffcdb` |
| `0011_task_commands.up.sql` | `e4e4a82c94b4460b186578ade53b18253a2f07b9d156fdfa89493cd18f21a3c7` |
| `0012_runtime_event_context.up.sql` | `2c25f262e8e982f2cd12ab6dce37f9c6f8184ce9ed7b8f64fc6b1813650e500d` |
| `0013_runtime_diagnostics.up.sql` | `786f20712c8ce0166e06ff21fbc68a478e2808bf4dea15c15bb6abf0fd0cb748` |
| `0014_capability_registry.up.sql` | `3a1d92c0fcb70491d971690ad893fd100f47160525b939c4338ee5f4918cc3f1` |
| `0015_integration_sources.up.sql` | `00f8285b36cde566c60285c82d98d8792f3577a4fcb0e8c77716939ca2cde75c` |
| `0016_capability_invocations.up.sql` | `5d8fc7239d46089200cd095b420eee108b7076644b78ee3c3206c14fdbdac4e2` |
| `0017_egress_policies.up.sql` | `fbe9b42917c1e857268b059ddff525229087a7f6c7c4561f439ecee606d89801` |
| `0018_capability_discovery.up.sql` | `5b7b7f35db6efe25311f1523653044a881fd141271cb20ab50923dfc24fc3738` |
| `0019_identity_organization_outbox.up.sql` | `5ea1101948062c0ecc70999358b88c1370519cfa487157e96dea40df842c138b` |
| `0020_event_delivery.up.sql` | `86800c49ff55a52f0a22725052568f0d99be8bf062914d992b3c0a147cf5bf6f` |
| `0021_event_journal.up.sql` | `0552b363739aa4b101d8c7bc4b861059c94c06ffaf66a441833b3d1c2622727d` |
| `0022_capability_contract_tests.up.sql` | `9a542123818436816a178dff99cf9b036d815952108b240328f53e90fa18bd0c` |
| `0023_capability_callbacks.up.sql` | `750e28a8e02f2e5fcf87b77d98b953425df64d2dd841e3657dcfe57827d073a9` |
| `0024_capability_workflow.up.sql` | `661475bebf061c7f85d15da5824a6a95fec0e795f0291b4003cd93b84a52c5fb` |
| `0025_capability_operations.up.sql` | `00f7709e69951b713df872552f64b9bfdf2bf3374096c4f6f408d91a79d25f45` |
| `0026_discovery_jobs.up.sql` | `96b442479bdc3ae59ff2b7b96878ac1ad119fc5093016da81b9d230ed2ed1b24` |
| `0027_business_publication.up.sql` | `9a7e28b4b5f7a4f99e9162a4e04de73398fdc75b1dce3aaf681d336a8ad54baf` |
| `0028_dispatch_admission.up.sql` | `f79f36269ee5cbb3e4dc361e235b417ce7a0cf1641b2b3ab04fe839d4ea606f8` |
| `0029_capability_action_intents.up.sql` | `f6081df7a83e35eeccb7a0b91e6f6351cfa9a40b4baa23abc626a216b2aba591` |
| `0030_capability_action_evidence.up.sql` | `c3a852d411c6900345b9a45eb7151708e188088b20225d1c174182659e68a4bc` |
| `0031_agent_assembly.up.sql` | `e5d413324344be4908526f33e1ce2e6b39f40d44fa9274f8d4554a00c579fc30` |
| `0032_agent_entry_configuration.up.sql` | `d49ce0d3fcb4ffa36ca196ff1d4d4f096ad7fcc41c775037cf5c33b594d3b25a` |
| `0033_conversation.up.sql` | `2ffefc18498111491204bd1f82d092fee35f152890ea2de319c0562b3948f418` |
| `0034_conversation_turn.up.sql` | `1911a74cb9a2c891eb4c6e06e851b58f306e0b6d9c1df6542c2d20e63f751e11` |
| `0035_analyst_conversation.up.sql` | `1daac3a2ee39bb867af4fa6694dee6956296ab63c7759ffedb987e8dc5fd75b0` |
| `0036_conversation_routing.up.sql` | `ac9f6d91f6c88612526c19f8c581ce14145cea7d428f84ed391a6d32c2ce351c` |
| `0037_agent_invocation.up.sql` | `4bcf007fddba9de03d43ec250cc195fc68ec0d0bc8c23098e793615b276a95ec` |
| `0038_conversation_action_confirmation.up.sql` | `b4170e2710a5d4fcba2f5844936ed13fd4b24c038ba17504fe5f084e61fede61` |
| `0039_conversation_action_execution.up.sql` | `9c161d514283f0e6099ecad2f4404e8d3d1cf04a3d16d08a5a798995abef9d3c` |
| `0040_agent_runtime_evidence.up.sql` | `e1d9172025e02f26b3eaa1378ce48f4edebd860bcae5312b23f8979285b2e44d` |
| `0041_analyst_lifecycle.up.sql` | `2873a7ee6901846394649374a1989581a7a6c9e01be9f3726f4bef025ea2bf87` |
| `0042_conversation_task_action.up.sql` | `38e684dcd47cd6f90c682b08cbef60be0a54e6d4250d49071c354ed7f36d8d89` |
| `0043_targeted_query_invocation.up.sql` | `e120b9ad52e4280fd418d1ad77a95e51a1d78aba3b1f5633b4b5ec665a760492` |
| `0044_agent_runtime_availability.up.sql` | `b4c1d87119bfd3033b1677418e651deb71108ac40d022c2b47bf99cfdfc521cf` |
| `0045_agent_runtime_action_test.up.sql` | `aa6970ce442d71b40d897311986d848ea1a4a641a453333c2648da967ee20ab5` |
| `0046_runtime_evidence_linux_target.up.sql` | `6b7a2876dfc72be8c76003837576e73a75ebe2e800391581b814f627022e6551` |
| `0047_action_test_linux_target.up.sql` | `0ff0a13e892a4bb4de401f3937cd67c236cdf1e10369439204530e29381b2486` |
| `0048_model_registry.up.sql` | `2d3cd69e4b4131fe2f2042cc24e671a5075b52427fb376a18646e86b29758fb2` |
| `0049_model_policy.up.sql` | `067c7dc804a0dda018a9836f180af8719640209bf1306f23f6aaac1a273ff001` |
| `0050_content_files.up.sql` | `389a3c2e839325a2dadc15b6ddf8adb65abcbb0f8e02bf9b245e50cd05eea892` |
| `0051_knowledge_drafts.up.sql` | `a6a306d9d2206e45afb46bb5c57e2939c6e38defeeb841751c6a91b696b93281` |
| `0052_knowledge_processing.up.sql` | `c016a75a1a40631978ab5a3248340fb5662e9b31471f7b5e97f481d9f02f3579` |
| `0053_content_processing_journal.up.sql` | `39e892f3abe6874cf68ebe0c1662df83a3fd1e2c98b71e40fa20d8063d9fcf09` |
| `0054_content_configured_generation.up.sql` | `515ab0e3528ed3997508d20018831d9672cded3a99976ab1c2c06d9b16e74405` |
| `0055_content_processing_targets.up.sql` | `0264da795c83aee74814b2396d42f17f699bcc37ede6194d0da9a27f23d5b7e5` |
| `0056_conversation_attachments.up.sql` | `69a5c27b08595a560201156a54eb6fd2612411d1e37e2e1d9d9812d8e66f7c18` |
| `0057_instance_attachments.up.sql` | `f92f8038c7a81133f8d8548844fbd8a4e3292c1d7a62f67742e77c285a08de79` |
| `0058_plugin_manifest_journal.up.sql` | `5f5c52b70c23bbc03f8b0392d22ffaea9316edb47402f5cd839807383e3b1ff5` |
| `0059_notification_channel.up.sql` | `a59d152b483346a5718d33485dd6c8f9e9f7db85b7d1b3b085a25a2dd422de9f` |
| `0061_model_credentials.up.sql` | `75bd37fe942f7fea24669dd7677a88256cccfa0327f7c99cee140c7043599874` |
| `0062_provider_execution.up.sql` | `4962a8c94bee94a5e83e3cb8590484fc0dc262351b47b866052239fd61c3df97` |

## Startup preparation continuation

The approved 0063/0064 snapshot refresh, private introspection configuration entry,
exact startup commands and remaining Human/real-transport gates are now recorded in
[S6 local startup readiness](S6-local-startup-readiness-20261009.md). The 61-file
statements above describe the earlier checkpoint; current preparation pins 63 files.
No actual manual-environment migration, secret transfer or startup follows from it.
