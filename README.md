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

The probe captures output privately and emits a tag and SHA only after the new checks pass. The recording job checks that proof before writing statuses. From v0.18.0, discovery requires both `repokeel/release-contract-v18/<tag>` and `repokeel/coverage-codemap/<tag>` from the same Actions run. The latter keeps the published release verifier compatible. Missing or mismatched run links cause a retry. A conflicting release identity stops discovery. Versions before v0.18.0 keep their previous checks.

A separate job rechecks the release and records a successful commit status on the fixed validation baseline. Its context names the version and its description binds the release ID to the commit. Failed probes stay pending. A changed identity stops validation. No report is uploaded. Disable the scheduled workflow in Actions to pause checks.
