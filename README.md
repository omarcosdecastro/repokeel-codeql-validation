# RepoKeel downstream CodeQL validation

This MIT-licensed test repository exercises the published RepoKeel workflow on a separate GitHub repository. The JavaScript input is a static analysis fixture copied from the public RepoKeel governance test at commit 25c2d07271cfaabfd59a7a7094d178776938cb19. CodeQL reads the source without running it.

The default branch retains the reviewed fixture. A negative-control branch moves the same file to a different repository-relative path. Both scans should produce one finding. Only the reviewed location should pass the identity check. The workflow publishes aggregate counts and a verdict. The raw report stays on its runner.

The copied workflow requires a reviewed baseline. The repository Actions variable holds the digest of the reviewed set. The regression pull request demonstrates a failing first head followed by a passing corrected head. Both scans reported one finding. [Regression pull request](https://github.com/omarcosdecastro/repokeel-codeql-validation/pull/1).

GitHub shows **VERIFICAÇÃO REAL** for the regular check. Investigate any failure there. **TESTE NEGATIVO — bloqueio previsto** identifies the manual substitution experiment on `validation/negative-control`. Its expected outcome is a failed check with one finding and an identity mismatch. A setup error or a successful scan comparison in that experiment needs investigation. Both workflows call the same pinned scanner and enforce the required baseline.
