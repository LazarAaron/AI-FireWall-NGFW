# Final verification, GitHub commit and submission checklist

[README](../../README.md) · [Installation](../installation/INSTALLATION.md)

## Evidence reported in Phase 6 (Windows developer machine)

| Check | Reported result | Evidentiary scope |
|---|---|---|
| Backend `unittest discover -s tests -v` | **88/88 passed**, 0 failed/skipped | Windows Python 3.13.17 |
| Frontend unit tests | **26/26 passed** | Windows Node 22.23.5 |
| `npm ci`, `npm run build` | Passed | Windows |
| SHA-256 and dependency verification | Passed | Windows |
| CPU inference fixture | Stage1=allow; Stage2=DoS, p_atk=0.9981 | Windows; smoke test, not benchmark |
| Windows setup / launcher smoke test | Passed | Windows |
| Browser Playwright | Six routes + reset/sync + two CSV files + invalid CSV | Windows; 0 page/console errors reported |
| Linux actual run | **Not verified** | Static code review only |
| macOS actual run (Apple Silicon/Intel) | **Not verified** | Static code review only; Intel untested |
| Remote GitHub Actions CI | **Not confirmed** | Workflow configured; needs push/run |

These are **Antigravity-reported results from the prior conversation**, not new tests performed while authoring this documentation pack. Re-run before declaring the final pushed commit verified.

## Before `git add`

- [ ] Copy all verified project files into the **intended existing Git clone**. Do not overwrite `.git`.
- [ ] Confirm `requirements.txt`, `requirements-dev.txt`, `.python-version`, `.nvmrc`, `frontend/package-lock.json` are included.
- [ ] Confirm all Windows/Linux/macOS setup/run scripts exist and Bash scripts use LF endings.
- [ ] Confirm portable Stage 1 XGBoost JSON + Isolation Forest + metadata and Stage 2 LightGBM model + manifest are present and hashes match.
- [ ] Confirm frozen metrics, relevant tests, research reports and meaningful dataset metadata are preserved.
- [ ] Merge this documentation pack without overwriting newer, independently verified repo documentation unintentionally.
- [ ] Confirm the original historical proposal is under `docs/design/ORIGINAL_PROJECT_SPEC.md`, not presented as current capability.
- [ ] Include sample CSVs, or preserve their existing paths and update docs accordingly; do not commit duplicate unneeded sample copies.
- [ ] Confirm `.env`, secrets, local paths, `.venv`, `node_modules`, build outputs and logs are absent from staging.
- [ ] Check large file size, GitHub limits and LFS if needed. Do not assume raw dataset redistribution is authorized.
- [ ] Run `git status --short`, `git diff --cached --stat`, `git diff --cached --check` and review changes/deletions.

## Suggested Git sequence (inside a real clone)

```bash
git status --short
git add -A
git diff --cached --stat
git diff --cached --check
git commit -m "Finalize Aurora Command documentation and submission"
git push origin HEAD
```

**This documentation pack does not perform any Git operations.** The original development folder was previously reported as lacking `.git`; inspect clone/remote before staging.

## After push

1. Inspect the GitHub file tree for required models, manifests, scripts, sample CSVs and docs.
2. Verify the commit exists on the intended branch and capture the commit SHA.
3. Review actual Windows, Ubuntu and macOS GitHub Actions jobs and fix concrete errors if any.
4. Perform at least one clean ZIP or clone install from the pushed commit.
5. If university submission requires cross-platform claims, test actual Linux and macOS, including Apple Silicon/Intel as available.
6. Submit repository URL, exact commit SHA and relevant final reports. Tag a version only after verification.

## Release verdict

**Ready for local Windows academic demonstration according to supplied Phase 6 results.** Cross-platform release claims remain pending real Linux/macOS and CI evidence. A successful `git push` alone does not prove runtime portability.
