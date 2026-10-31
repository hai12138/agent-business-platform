# RAGFlow rc2 dependency security triage — 2026-10-31

STATUS: OPEN QUALIFICATION EVIDENCE. No admission, risk acceptance, severity reduction or
change to a frozen pin. This is the reviewable security annex to the
[proposed rc2 CR](CR-RAGFLOW-RC2-ADMISSION-20261031.md), not its approval.

## Scope and reproducibility

The six existing official linux/arm64 image identities, SPDX hashes and public OSV query
coverage are recorded in that CR. This annex prioritizes all six matched Go modules in
RAGFlow and the CRITICAL matches in Elasticsearch and Silo. A package/version match is
not proof of a reachable exploit. Source presence is not proof that the measured image
was built from that source, or that a feature is enabled in the current deployment.

Evidence observed on 2026-10-31 uses the existing Docker Scout 1.25.0 SPDX output, OSV
package/version queries, the Go vulnerability database, upstream advisories and fixed
public source. No exploit, live request, container change, secret/configuration read,
installation, image pull or pin change was performed. Public source downloads and JSON
responses are retained as ignored local evidence (`ragflow-qualification-20261031`), not
committed source. The index files record URL, SHA-256, size and failed retrievals.

Source commits reviewed:

- RAGFlow `ac29b4b29928ca65d3efca19b6cfae3f86069b81`.
- Elasticsearch `64cf052f3b56b1fd4449f5454cb88aca7e739d9a` (8.11.3).
- Silo `3be10fcc1a44f6620ded0bd303461f9d688cca23` (RELEASE.2026-08-06T00-00-00Z).

OSV screening produced 22 advisory IDs for the RAGFlow six modules. IDs with aliases are
not independent vulnerability counts. The three ES and three Silo CRITICAL IDs below
remain open. Go records without a severity stay **UNSPECIFIED**, never assumed low.
Netty's recorded OSV severity is CRITICAL while its upstream advisory currently says
HIGH: both are retained, with CRITICAL used for this qualification queue.

## RAGFlow module findings

| Measured package | Advisory / severity | Exact affected and fixed evidence | Reviewed source / exposure / required resolution |
| --- | --- | --- | --- |
| `go-jose/v4 v4.1.4` | [GHSA-4w3g-jfj2-cw2q](https://github.com/go-jose/go-jose/security/advisories/GHSA-4w3g-jfj2-cw2q), CVE-2026-116585; MODERATE (upstream medium) | v4 `<4.1.5`; fixed `4.1.5`. Requires CBC-HMAC decryption of untrusted ciphertext. | Module is indirect in go.mod:155. Reviewed OAuth service functions return not-implemented; that does not establish all transitive callers. CBC-HMAC use and compiled reachability remain unknown. Upstream workaround is excluding the affected algorithms; no such runtime restriction was verified. Require an upstream corrected artifact or exact linked-call/configuration evidence and reviewed mitigation. |
| Same | [GHSA-mgcc-cww5-fp2q](https://github.com/go-jose/go-jose/security/advisories/GHSA-mgcc-cww5-fp2q), CVE-2026-116587; HIGH | v4 `<=4.1.5`; fixed `4.1.6`. Crafted RSA JWK validation can exhaust CPU. | Exact JWK entry paths and input bounds are unverified. A JWT package elsewhere is not evidence for or against this separate JOSE path. To close all three JOSE matches, the minimum upstream corrected v4 dependency is `4.1.6`; it must occur in a separately approved artifact, not an in-place module edit. |
| Same | [GHSA-vvm8-gf78-28g4](https://github.com/go-jose/go-jose/security/advisories/GHSA-vvm8-gf78-28g4), CVE-2026-116586; MODERATE (upstream medium) | v4 `<4.1.5`; fixed `4.1.5`. Deeply nested untrusted JSON can exhaust the stack. | Upstream recommends rejecting large input, but no complete size/depth bound on every linked caller was established. Gin recovery is not proof of protection against stack exhaustion. Remains open with the preceding JOSE rows. |
| `gomarkdown/markdown v0.0.0-20260614204949-e08cff860f76` | [GHSA-cv23-7vc5-jfh7](https://github.com/gomarkdown/markdown/security/advisories/GHSA-cv23-7vc5-jfh7), CVE-2026-102941; HIGH / 7.5 | OSV gives fixed `0.0.0-20260724235538-61af6e1e6971`; upstream advisory's package field still gives no patched version. The [actual upstream fix](https://github.com/gomarkdown/markdown/commit/61af6e1e69710c5ca13cfbaaaa1bc11bc763a8a9) checks short-URL bounds. Preserve the metadata discrepancy. | RAGFlow `markdown_parser.go:200` calls ToHTML for tables with a nil renderer. The exact old library selects CommonFlags, which excludes Safelink; IsSafeURL is guarded by Safelink in renderer.go:331. This reviewed call does not satisfy the reported trigger. Other callers/custom renderers and image build correspondence remain unverified, so no module-wide exemption. Require bounded call-graph/build proof or an approved upstream artifact containing the fix. |
| `yuin/goldmark v1.7.1` | [GO-2026-5320](https://vuln.go.dev/ID/GO-2026-5320.json), CVE-2026-5160 / GHSA-c97m-vxhj-p7j6; UNSPECIFIED | `<1.7.17`; fixed `1.7.17`; affected package `renderer/html` link/image/autolink rendering. | `utility/markdown_to_json.go:134` uses DefaultParser to construct an AST, not the affected HTML renderer. Other renderers and compiled symbol reachability are not closed. The upstream GHSA URL returned 404; the official Go record was retrieved after a transient failure. Do not infer safety from this one parser call. |
| `golang.org/x/crypto v0.58.0` | [GO-2026-5932](https://vuln.go.dev/ID/GO-2026-5932.json); UNSPECIFIED | All versions of the listed `openpgp` package family; no fixed version in the official record. | Reviewed SSH source imports another package; that is not an OpenPGP caller. No whole-build import/symbol closure was performed. Keep package-family reachability unknown. If linked, remove/replace the unsafe OpenPGP feature through upstream qualification; upgrading x/crypto alone is not a demonstrated fix. |
| `golang.org/x/net v0.61.0` | [GO-2026-6860](https://vuln.go.dev/ID/GO-2026-6860.json), CVE-2026-78661; UNSPECIFIED | `<0.62.0`; fixed `0.62.0`; quadratic HTML parsing. | Exact source calls html.Parse in `parser/html_parser.go:77`, `html_postprocess.go:14` and the crawler. Source call path exists; enabled formats, accepted byte limits and deployed symbol reachability are unverified. Timeouts do not establish CPU/memory containment. |
| Same | [GO-2026-6866](https://vuln.go.dev/ID/GO-2026-6866.json), CVE-2026-97045; UNSPECIFIED | `<0.62.0`; fixed `0.62.0`; namespace handling when rendering raw text. | Exact source calls html.Render in `html_parser.go:181` and `html_postprocess.go:20`. Platform TXT/MD intent is not proof that every internal HTML transformation or upstream API is excluded. Require corrected upstream artifact plus parser/fidelity and rendering regression. |
| `stdlib v1.27.1` | Fourteen Go records below; UNSPECIFIED | Thirteen fixes on the 1.27 branch are in `1.27.2`; the certificate distrust defense is in `1.27.3`. | Source go.mod specifies Go 1.27, while the image SPDX records 1.27.1. The Dockerfile uses mutable runner tags; no reproducible build provenance closes their correspondence. A new supported upstream artifact built with at least the relevant fixed toolchain must be selected/requalified; do not rebuild or repin implicitly. |

RAGFlow source links: [Markdown parser](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/parser/parser/markdown_parser.go#L200),
[HTML parser](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/parser/parser/html_parser.go#L77),
[AST conversion](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/utility/markdown_to_json.go#L134),
[API server](https://github.com/infiniflow/ragflow/blob/ac29b4b29928ca65d3efca19b6cfae3f86069b81/internal/server/api/server.go#L374).

## Go standard library, individual dispositions

Every row below matches the measured 1.27.1 version. Unless stated otherwise, the exact
1.27 affected interval is `[1.27.0-0,1.27.2)` and fix is **1.27.2**. Older Go branches
have their own fixes; they are not proposed downgrade targets. Official records below
contain the full intervals and symbol lists.

| Official advisory | Affected subsystem / condition | Current evidence and unresolved check |
| --- | --- | --- |
| [GO-2026-6599](https://vuln.go.dev/ID/GO-2026-6599.json), CVE-2026-94448 | html/template context tracking across expressions | Exact linked template rendering and attacker-controlled data/template combinations unknown. |
| [GO-2026-6600](https://vuln.go.dev/ID/GO-2026-6600.json), CVE-2026-97030 | html/template regexp context after yield | Same template call-path gap; no template-specific mitigation verified. |
| [GO-2026-6603](https://vuln.go.dev/ID/GO-2026-6603.json), CVE-2026-78659 | HTTP/2 server trailer memory exhaustion | Reviewed API source uses ordinary Serve on a TCP listener, not ServeTLS. All listeners, h2 configuration and actual image build remain unknown; no blanket HTTP/2 exemption. |
| [GO-2026-6604](https://vuln.go.dev/ID/GO-2026-6604.json), CVE-2026-56857 | Windows-only Root.Mkdir/MkdirAll junction escape | Official affected imports explicitly require GOOS=windows; measured image is linux/arm64. This **specific platform condition is excluded for that image only**, not for other artifacts or the module's other findings. |
| [GO-2026-6605](https://vuln.go.dev/ID/GO-2026-6605.json), CVE-2026-56866 | HTTP/1 client desynchronization after rejected CONNECT | Source includes outbound HTTP; exact proxy use/CONNECT path and runtime restrictions unknown. |
| [GO-2026-6607](https://vuln.go.dev/ID/GO-2026-6607.json), CVE-2026-97031 | TLS malformed ECH outer references | ECH support/configuration and reachable roles unknown. No ECH restriction was verified. |
| [GO-2026-6608](https://vuln.go.dev/ID/GO-2026-6608.json), CVE-2026-94440 | MIME/multipart header memory-limit bypass | Upload/API source exists; no complete multipart header bound or deployed body-cap test was performed. |
| [GO-2026-6609](https://vuln.go.dev/ID/GO-2026-6609.json), CVE-2026-78667 | HTTP Range header resource consumption | Exact ServeContent/ServeFile call chain and request bounds unknown. |
| [GO-2026-6610](https://vuln.go.dev/ID/GO-2026-6610.json), CVE-2026-78660 | HTTP/2 client malformed framing-related headers | Outbound clients exist; negotiated protocol and response validation paths unknown. |
| [GO-2026-6611](https://vuln.go.dev/ID/GO-2026-6611.json), CVE-2026-78669 | HTTP/2 repeated window updates consume CPU | Exact reachable client/server symbols and protocol configuration unknown. |
| [GO-2026-6612](https://vuln.go.dev/ID/GO-2026-6612.json), CVE-2026-78663 | HTTP/2 server double flow-control refund | Same inbound HTTP/2 uncertainty; source timeouts are not a protocol fix. |
| [GO-2026-6613](https://vuln.go.dev/ID/GO-2026-6613.json), CVE-2026-94439 | HTTP/1 server desynchronization after successful CONNECT | API HTTP server exists; exact CONNECT routing/response behavior and deployment exposure unknown. |
| [GO-2026-6617](https://vuln.go.dev/ID/GO-2026-6617.json), CVE-2026-97032 | HTTP/2 server HPACK race/crash | Same inbound HTTP/2 uncertainty; no concurrency fault test was performed. |
| [GO-2026-6809](https://vuln.go.dev/ID/GO-2026-6809.json), CVE-2026-111943 | crypto/x509 compromised-intermediate distrust defense; affected `[1.27.0-0,1.27.3)`, fixed **1.27.3** | Official record notes system roots usually apply, with narrower stale-store cases. Current trust-store state, explicit roots and Certificate.Verify call paths unverified. Do not assume OS roots close it. |

The reviewed API source has 10-second header, 60-second read, 180-second write and
120-second idle timeouts and Gin recovery. These are real source containment mechanisms,
not proof that the listed parser/protocol/resource vulnerabilities are fixed or that
all upstream services share these settings.

## Elasticsearch CRITICAL findings

| Measured package / advisory | Affected / fixed | Reachability, existing containment and disposition |
| --- | --- | --- |
| `io.netty:netty-handler 4.1.94.Final`; [GHSA-c4c3-7fpv-j4q5](https://github.com/netty/netty/security/advisories/GHSA-c4c3-7fpv-j4q5), CVE-2026-75595; **CRITICAL OSV / HIGH upstream** | 4.1 `<=4.1.136.Final`, fixed `4.1.137.Final`; separate 4.2 branch fixed `4.2.17.Final`. Trigger depends on fragmented ClientHello, SNI-specific mTLS and a permissive default context. | Exact ES transport server source constructs SslHandler with a fixed SSLEngine (`SecurityNetty4Transport.java:239–244`); HTTP transport also installs SslHandler (`Netty4HttpServerTransport.java:371`), rather than showing SniHandler selection. This narrows these reviewed paths only. No whole-jar call graph, custom plugin, listener/proxy configuration or actual image provenance was verified. Keep open; require exact proof of excluded trigger or an approved ES artifact containing the patched Netty branch. Do not replace jars in the frozen image. |
| `org.apache.tika:tika-core 2.7.0` and `tika-parser-pdf-module 2.7.0`; [GHSA-f58c-gq56-vjjf](https://osv.dev/vulnerability/GHSA-f58c-gq56-vjjf), CVE-2025-66516; **CRITICAL** | OSV: core `[1.13,3.2.2)`, PDF module `[2.0.0,3.2.2)`; fixed `3.2.2`. This expands the component scope of the earlier XFA issue. | `AttachmentProcessor.java:121` calls TikaImpl.parse; TikaImpl includes PDFParser at line72. `doPrivileged` uses a restricted context; source permissions include temp-directory read/write and resource loading. This is containment, not removal of XXE. Actual ingest pipelines, roles, filesystem permissions and security-manager behavior were not inspected. Remains open pending official corrected ES bundle or validated feature exclusion/containment and security-owner review. |
| `tika-parser-pdf-module 2.7.0`; [GHSA-p72g-pv48-7w9x](https://osv.dev/vulnerability/GHSA-p72g-pv48-7w9x), CVE-2025-54988; **CRITICAL** | Apache [security record](https://tika.apache.org/security.html) lists PDF XFA parsing affected `1.13–3.2.1`; OSV module fix `3.2.2`. | Same reachable source parser and containment as above. The two IDs must be correlated, not blindly counted as two unrelated exploit paths. Platform TXT/MD usage does not prove every ES ingest endpoint or upstream format is blocked. |

Apache mailing-list URLs were reachable but returned no readable body through the browser
retriever; the public security page and OSV details supply the stated evidence. The exact
3.2.2 CHANGES file does not independently describe this CVE, so it is not used as proof
of the fix. [ES Tika containment source](https://github.com/elastic/elasticsearch/blob/64cf052f3b56b1fd4449f5454cb88aca7e739d9a/modules/ingest-attachment/src/main/java/org/elasticsearch/ingest/attachment/TikaImpl.java#L89)
and [ES TLS transport source](https://github.com/elastic/elasticsearch/blob/64cf052f3b56b1fd4449f5454cb88aca7e739d9a/x-pack/plugin/security/src/main/java/org/elasticsearch/xpack/core/security/transport/netty4/SecurityNetty4Transport.java#L229)
are fixed-source evidence, not a running-configuration attestation.

## Silo CRITICAL findings

All three match `github.com/rabbitmq/amqp091-go v1.10.0`; upstream affected `<1.13.0`,
fixed **1.13.0**. Silo's exact [AMQP event target source](https://github.com/pgsty/silo/blob/3be10fcc1a44f6620ded0bd303461f9d688cca23/internal/event/target/amqp.go)
imports this module at line36, validates an Enable field at line101, calls Dial at lines207
and340 and Publish at line257. Configuration validation shown there does not enforce
an explicit TLS minimum or a 255-byte bound on every outgoing short-string field.

| Advisory / severity | Condition and current evidence | Required closure |
| --- | --- | --- |
| [GHSA-33mj-cw25-m34h](https://github.com/rabbitmq/amqp091-go/security/advisories/GHSA-33mj-cw25-m34h), CVE-2026-77405 / GO-2026-6492; **CRITICAL** | AMQPS URI builds TLS configuration without explicit MinVersion. Upstream notes modern Go defaults to TLS1.2; measured Silo SPDX has Go1.26.5, which narrows the legacy-toolchain downgrade scenario. It does not patch the missing explicit floor or prove actual target configuration. | Establish whether any AMQP target is enabled without disclosing its URL/credentials; verify the effective TLS floor with a disposable peer or select a corrected official Silo artifact. No severity reduction or risk acceptance inferred. |
| [GHSA-c5pq-fr2g-9jpf](https://github.com/rabbitmq/amqp091-go/security/advisories/GHSA-c5pq-fr2g-9jpf), CVE-2026-77411 / GO-2026-6496; **CRITICAL** | Malformed oversized incoming long-string lengths can desynchronize the client stream. Exact source Dial establishes a possible path; remote broker trust and feature enablement unknown. | Corrected upstream dependency or exact feature exclusion plus validated configuration/control evidence. Network isolation alone is not parser correction. |
| [GHSA-j497-x9hr-x34x](https://github.com/rabbitmq/amqp091-go/security/advisories/GHSA-j497-x9hr-x34x), CVE-2026-77408 / GO-2026-6498; **CRITICAL** | Outgoing short-string values over255 bytes can truncate/wrap and corrupt protocol state. Actual target names, routing keys and all generated fields were not examined. | Corrected upstream dependency or exhaustive outgoing-field bounds and disabled-feature evidence, followed by isolated negative tests. |

No local RabbitMQ container was observed in the earlier inventory, but an AMQP target can
be remote. That fact therefore supplies **no** disabled-feature proof. No Silo configuration,
URL, secret, bucket event rule or live broker was read or changed.

## Release decision and remaining security closure

These findings do not permit admission of the current rc2 stack. The immediate review
choice is to obtain supported upstream corrected artifacts and requalify them, or to
present exact immutable-build and configuration evidence for specific unreachable
conditions plus effective containment to the responsible security reviewer. Neither
choice has been approved here. No ad hoc dependency replacement, fork or risk waiver is
implemented. An upstream upgrade is a separate pin-selection decision with compatibility,
data upgrade/restore and rollback consequences.

The platform candidate fixes (strict response identity, finite filters, disabled knowledge
compilation, no truncation) protect the platform seam; they do not patch these third-party
vulnerabilities. Formal composition remains unavailable. Existing local TEST activity is
historical evidence, not an accepted mitigation for upstream components.

Unclosed beyond this prioritized matrix:

- MySQL/NATS/Kvrocks and all other HIGH/MODERATE/language matches; native/OS/RPM package
  coverage; unresolved OSV detail fetches and source-to-binary provenance.
- Ubuntu screening is partial (source/version pairs corroborated by the same SBOM only).
  Unqueried packages and unavailable tools are unknown, never clean results.
- Full transitive license/NOTICE obligations, including ES ELv2, MySQL GPL terms/exceptions
  and Silo AGPL obligations. All SPDX licenseConcluded values remain NOASSERTION.
- Whole-build symbol/call-graph proof, actual nonsecret feature/configuration attestations,
  authenticated network/exposure controls and disposable negative/fault validation.
- Security-owner disposition, immutable artifact retention/signature verification, complete
  operations/capacity/backup/restore/upgrade/rollback and real governed integration.

The independent API/PG coordinator already covers content processing/admission/configuration
and published knowledge suites. Those test groups are not repeated here; their exact final
counts remain owned by the extended qualification record. The already completed 156
candidate/knowledge-engine/status tests are offline qualification only.
