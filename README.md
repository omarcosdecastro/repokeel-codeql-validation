# RepoKeel downstream CodeQL validation

This MIT-licensed test repository exercises the published RepoKeel workflow on a separate GitHub repository. The JavaScript input is a static analysis fixture copied from the public RepoKeel governance test at commit 25c2d07271cfaabfd59a7a7094d178776938cb19. CodeQL reads the source without running it.

The default branch retains the reviewed fixture. A negative-control branch moves the same file to a different repository-relative path. Both scans should produce one finding. Only the reviewed location should pass the identity check. The workflow publishes aggregate counts and a verdict. The raw report stays on its runner.

The copied workflow requires a reviewed baseline. The repository Actions variable holds the digest of the reviewed set. The regression pull request demonstrates a failing first head followed by a passing corrected head. Both scans reported one finding. [Regression pull request](https://github.com/omarcosdecastro/repokeel-codeql-validation/pull/1).

GitHub shows **VERIFICAÇÃO REAL** for the regular check. Investigate any failure there. **TESTE NEGATIVO** identifies the manual substitution experiment on `validation/negative-control`. The test succeeds only when RepoKeel rejects the substituted identity and reports one finding. A scan that accepts the identity or fails before reporting that mismatch makes the test fail. Both workflows use the same pinned scanner and RepoKeel reader. The manual options `approved-source` and `missing-baseline` start their run titles with **VERMELHO ESPERADO**. They test rejection of the wrong outcome and a missing baseline, respectively. Neither option changes the repository baseline.

## Release coverage

[RepoKeel release coverage](https://github.com/omarcosdecastro/repokeel-codeql-validation/actions/workflows/release-coverage.yml) checks for stable releases every three hours at minute 23 UTC. Use **Run workflow** on main to check immediately. The first eligible release is v0.14.0. Drafts and prereleases are excluded.

The workflow checks up to 16 pending releases per run. It requires a tag that points directly to the published commit on RepoKeel's main history. The read-only job exercises report and enforce modes with synthetic inputs. Byte-identical reports must raise a notice. Distinct reports must not. Only incomplete coverage should block the clean example.

Starting with v0.16.0, the probe also runs `codemap status --json` on temporary projects. It checks exit codes, JSON fields, map freshness and lock privacy. Empty, malformed, oversized or linked maps must fail without printing diagnostics. A missing map must report its absence. The runner discards the CLI output and removes the fixtures.

The combined check uses `repokeel/coverage-codemap/<tag>`. A scanner-only receipt cannot skip this check. Older versions keep their original receipts.

A separate job rechecks the release and records a successful commit status on the fixed validation baseline. Its context names the version and its description binds the release ID to the commit. Failed probes stay pending. A changed identity stops validation. No report is uploaded. Disable the scheduled workflow in Actions to pause checks.
