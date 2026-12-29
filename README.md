# RepoKeel downstream CodeQL validation

This MIT-licensed test repository exercises the published RepoKeel workflow on a separate GitHub repository. The JavaScript input is a static analysis fixture copied from the public RepoKeel governance test at commit 25c2d07271cfaabfd59a7a7094d178776938cb19. CodeQL reads the source without running it.

The default branch retains the reviewed fixture. A negative-control branch moves the same file to a different repository-relative path. Both scans should produce one finding. Only the reviewed location should pass the identity check. The workflow publishes aggregate counts and a verdict. The raw report stays on its runner.

The copied workflow requires a reviewed baseline. The repository Actions variable holds the digest of the reviewed set. The regression pull request demonstrates a failing first head followed by a passing corrected head. Both scans reported one finding. [Regression pull request](https://github.com/omarcosdecastro/repokeel-codeql-validation/pull/1).

GitHub shows **VERIFICAÇÃO REAL** for the regular check. Investigate any failure there. **TESTE NEGATIVO** identifies the manual substitution experiment on `validation/negative-control`. The test succeeds only when RepoKeel rejects the substituted identity and reports one finding. A scan that accepts the identity or fails before reporting that mismatch makes the test fail. Both workflows use the same pinned scanner and RepoKeel reader. The manual options `approved-source` and `missing-baseline` start their run titles with **VERMELHO ESPERADO**. They test rejection of the wrong outcome and a missing baseline, respectively. Neither option changes the repository baseline.

## Release coverage

[RepoKeel release coverage](https://github.com/omarcosdecastro/repokeel-codeql-validation/actions/workflows/release-coverage.yml) checks for stable releases every three hours at minute 23 UTC. Use **Run workflow** on main to check immediately. The first eligible release is v0.14.0. Drafts and prereleases are excluded.

The workflow checks up to 16 pending releases per run. It requires a tag that points directly to the published commit on RepoKeel's main history. The read-only job exercises report and enforce modes with synthetic inputs. Byte-identical reports must raise a notice. Distinct reports must not. Only incomplete coverage should block the clean example.

Starting with v0.16.0, the probe also runs `codemap status --json` on temporary projects. It checks exit codes, JSON fields, map freshness and lock privacy. Empty, malformed, oversized or linked maps must fail without printing diagnostics. A missing map must report its absence. The runner discards the CLI output and removes the fixtures.

Starting with v0.18.0, the same read-only job also checks three release behaviors.

| Surface | Expected behavior |
| --- | --- |
| [PowerShell sharing](https://github.com/omarcosdecastro/repokeel/pull/71) | Strict sharing checks flag downloads piped to expression evaluation and movable references in scripts and modules. Saving a pinned file passes. The test never runs PowerShell or downloads a script. |
| [Scanner guidance](https://github.com/omarcosdecastro/repokeel/pull/72) | The CLI and Action explain incomplete evidence. Adding a finding leaves public output unchanged. Missing invocations block enforcement. |
| [Native build maps](https://github.com/omarcosdecastro/repokeel/pull/73) | Root CMake and Bazel files rank above nested packages. The tests check Markdown roles, JSON scores, scope and exclusions in a disposable Git repository. |

Starting with v0.20.0, the probe also exercises two sharing safeguards in temporary Git repositories.

| Surface | Expected behavior |
| --- | --- |
| [Git LFS](https://github.com/omarcosdecastro/repokeel/pull/80) | Matching bytes at the right path pass. Missing, malformed or mismatched content triggers a warning and blocks strict checks. The probe checks the working tree, index and HEAD without fetching LFS objects. |
| [Telemetry credentials](https://github.com/omarcosdecastro/repokeel/pull/81) | Synthetic Grafana, SigNoz and OpenTelemetry Basic and Bearer credentials block sharing. Preflight checks working files. Sharing also checks staged content. Both text and JSON must hide values and credential-shaped filenames. References to environment variables pass. |

From v0.21.0, [pipeline privacy](https://github.com/omarcosdecastro/repokeel/pull/83) checks the default dlt and Streamlit secrets files and the Meltano database, including SQLite journal, WAL and shared memory files. The CLI must block private paths in Git snapshots while allowing public templates and unrelated files. The probe uses disposable files and never connects to a data service.

From v0.22.0, the [map snapshot check](https://github.com/omarcosdecastro/repokeel/pull/87) repeats a query after HEAD moves. The pinned query must return the original paths. The default query must follow HEAD. The probe checks SHA-1 and SHA-256 repositories, rejected IDs, path exclusions and read-only behavior. It also checks Windmill and Trigger.dev rankings and GitHub Actions precedence.

The read-only job captures CLI output privately. Each contract emits proof bound to the tag and commit only after its checks pass. The recording job requires each applicable proof before writing statuses.

Discovery adds one required status at each version below. Replace `<tag>` with the full release tag, including the leading `v`.

| From | Additional status |
| --- | --- |
| v0.16.0 | `repokeel/coverage-codemap/<tag>` |
| v0.18.0 | `repokeel/release-contract-v18/<tag>` |
| v0.20.0 | `repokeel/sharing-v20/<tag>` |
| v0.21.0 | `repokeel/pipeline-v21/<tag>` |
| v0.22.0 | `repokeel/map-snapshot-v22/<tag>` |

From v0.18.0, all required statuses must come from one Actions run. From v0.22.0, the five statuses also need distinct IDs. A release with only the four earlier receipts runs through the complete set again. A conflicting release identity stops discovery.

A separate job rechecks the release and records a successful commit status on the fixed validation baseline. Its context names the version and its description binds the release ID to the commit. Failed probes stay pending. A changed identity stops validation. No report is uploaded. Disable the scheduled workflow in Actions to pause checks.
