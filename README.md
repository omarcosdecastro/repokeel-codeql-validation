# RepoKeel downstream CodeQL validation

This MIT-licensed test repository exercises the published RepoKeel workflow on a separate GitHub repository. The JavaScript input is a static analysis fixture copied from the public RepoKeel governance test at commit 25c2d07271cfaabfd59a7a7094d178776938cb19. CodeQL reads the source without running it.

The default branch retains the reviewed fixture. A negative-control branch moves the same file to a different repository-relative path. Both scans should produce one finding. Only the reviewed location should pass the identity check. The workflow publishes aggregate counts and a verdict. The raw report stays on its runner.

The copied workflow requires a reviewed baseline. The repository Actions variable holds the digest of the reviewed set. The regression pull request demonstrates a failing first head followed by a passing corrected head. Both scans reported one finding. [Regression pull request](https://github.com/omarcosdecastro/repokeel-codeql-validation/pull/1).

GitHub shows **VERIFICAÇÃO REAL** for the regular check. Investigate any failure there. **TESTE NEGATIVO** identifies the manual substitution experiment on `validation/negative-control`. The test succeeds only when RepoKeel rejects the substituted identity and reports one finding. A scan that accepts the identity or fails before reporting that mismatch makes the test fail. Both workflows use the same pinned scanner and RepoKeel reader. The manual options `approved-source` and `missing-baseline` start their run titles with **VERMELHO ESPERADO**. They test rejection of the wrong outcome and a missing baseline, respectively. Neither option changes the repository baseline.
