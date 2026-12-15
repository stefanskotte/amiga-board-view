# Milestone 1: Foundation, Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publish today's viewer, renamed "Amiga Board View", as a public GitHub repo with per-board manifests, CI checks, and an automatic Vercel deployment.

**Architecture:** Each board gets a `boards/<id>/board.yaml`. The fetch script, converter and build script read these manifests instead of their hard-coded lists, and the output must stay byte-identical to today's apart from the rename. GitHub Actions fetches the pinned sources, converts, builds, runs every check, and deploys the static `dist/` folder to Vercel: a preview for each pull request, production on `main`.

**Tech Stack:** Python 3.12+ (PyYAML, xlrd, pytest, Playwright with Chrome), GitHub Actions, Vercel CLI (static deploy, no build on Vercel).

**Spec:** `docs/superpowers/specs/2026-12-15-amiga-board-explorer-design.md` (sections 8.1, 8.2, 8.9, 9, 10 item 1, 11)

## Global Constraints

- Site name: "Amiga Board View". Repo: `github.com/stefanskotte/amiga-board-view`, public. Vercel team "Stefan Skotte's projects" (`team_PWtpTna3LEhn43XuVq8TeXLs`), project `amiga-board-view`, region `fra1`.
- Code licence: GPL-3.0-or-later. Board data keeps each source's licence. The site never claims one licence for all data.
- Every board shows its source, licence and how it differs from the original.
- Board data comes only from openly licensed projects, schematics, scans or measurements. Nothing from amigapcb.org, beavertail.co.uk or other PCB Explorer clones. The scratje/a4000 pad fix is allowed (GPL, Stefan's decision), credited by name.
- Never guess a connection. Existing check limits are unchanged: track-end mismatches a4000 ≤ 2, a500p ≤ 4, a2000 ≤ 0. Every pad click must resolve to its own signal.
- The output stays one HTML file that works from `file://` with no network.
- Never committed: `schematics/`, `private/`, `sources/`, `*.exe`, `*.rar`, the browser-cache files, local paths, email addresses.
- Edit `viewer/shell.html`, never `dist/`.

## Review Focus

1. **Private details in the public repo.** The current `HANDOFF.md` and `CLAUDE.md` mention a local cache folder and "Stefan's own repairs", and the git history contains them. Expect nothing personal to be visible after the push, including in history. Pinned by `tools/check_public.py` (Task 3) and the history check in Task 5.
2. **A manifest with a missing or wrong field.** A contributor's typo should stop the build with a message naming the file and the field, not a Python traceback. Pinned by `test_missing_field_names_file_and_field` (Task 1).
3. **Board order.** `build.py` used to attach schematic links by array position, so a new manifest could shift links onto the wrong board. Expect order to come from the manifest's `order` field, and every link to stay with its own board. Pinned by the golden test (Task 2) and `test_boards_sorted_by_order` (Task 1).
4. **Pull requests from forks.** They have no Vercel secrets. Expect the checks to run and the deploy to be skipped, not a red failure. Pinned by the deploy job's `if:` condition (Task 4), and checked with a test pull request in Task 5.
5. **Served over HTTPS, not just from `file://`.** The live site serves `index.html` from a server, while the test only opens the file. Expect identical behaviour either way. Pinned by running `test_viewer.py` against both (Task 3).

---

### Task 1: Board manifests and loader

**Files:**
- Create: `tools/manifest.py`, `boards/a4000/board.yaml`, `boards/a500p/board.yaml`, `boards/a2000/board.yaml`, `tests/test_manifest.py`, `tests/fixtures/` (fixture manifests)
- Modify: `requirements.txt` (add `pyyaml`, `pytest`)

**Interfaces:**
- Produces: `load_boards(root: str, include_private: bool = False) -> list[dict]`, where each dict is one manifest, sorted by `order`. `class ManifestError(Exception)`, whose message starts with the manifest's path relative to `root`.

Manifest fields (YAML). Copy the values for each board exactly from `tools/convert.py:153-156`, `tools/build.py:4-5` and `tools/fetch_sources.sh`:

```yaml
id: a4000                      # required, must equal the folder name
order: 1                       # required int; a4000=1, a500p=2, a2000=3
name: A4000 Rev B              # required
kind: Replica of the original board          # required
credit: github.com/Acill/A4000RevB, pad sizes from github.com/scratje/a4000, part values from its parts list   # required, today's `src` string
licence: GPL-3.0               # required, today's `lic` string
visibility: public             # required: public | private
layout: {source: Acill_A4000RevB, path: Kicad/A4k-Replica-Acill.kicad_pcb, reader: kicad}   # required
sources:                       # required, at least one; `source` names above refer to these
  - {name: Acill_A4000RevB, url: https://github.com/Acill/A4000RevB, commit: 29e62e22161f21df3298584f144a6b01f467d6ce, licence: GPL-3.0}
  - {name: scratje_a4000, url: https://github.com/scratje/a4000, commit: c3b403924b4e22867be46733fcbd7b0f1a194368, licence: GPL-3.0-or-later, used_for: pad sizes and sides, net cross-check}
fixes: {pads: scratje_a4000_pads, values: acill_bom_values, crosscheck: scratje_net_crosscheck}   # optional
schematic_url: https://www.amigawiki.org/doku.php?id=en:service:schematics   # optional; a500p has none
note: Ground and +5V run in inner planes, which are not drawn. Both are still in the pin lists.  # optional
known_track_mismatches: 2      # required int (a500p 4, a2000 0)
```

- [ ] **Step 1: Write the failing tests** in `tests/test_manifest.py`:
  - `test_loads_three_boards_in_order`: `[b['id'] for b in load_boards(ROOT)] == ['a4000','a500p','a2000']`.
  - `test_boards_sorted_by_order`: a fixture root with `order` 2 and 1 in reverse folder-name order loads as order 1 first.
  - `test_private_excluded_by_default`: a fixture with `visibility: private` is absent from `load_boards(fx)` and present with `include_private=True`.
  - `test_missing_field_names_file_and_field`: a fixture without `licence` raises `ManifestError` whose message contains `boards/bad/board.yaml` and `licence`.
  - `test_id_must_match_folder`: `id: other` in folder `x` raises `ManifestError` mentioning `id`.
  - `test_layout_source_must_exist`: `layout.source` not in `sources[].name` raises `ManifestError`.
  - `test_visibility_values`: `visibility: secret` raises `ManifestError`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_manifest.py -v`. Expected: FAIL, `tools.manifest` not found.
- [ ] **Step 3: Implement `load_boards` and `ManifestError` in `tools/manifest.py`**, using `yaml.safe_load`. Read `boards/*/board.yaml` under `root`. Check the required fields and types listed above, raising on the first error. Then filter by visibility and sort by `order`. Write the three real manifests.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/test_manifest.py -v`. Expected: 7 passed.
- [ ] **Step 5: Commit** with message `Add board manifests and loader`.

### Task 2: Converter, fetch and build driven by manifests

**Files:**
- Create: `tools/fixes.py`, `tools/fetch_sources.py`, `tests/test_golden.py`, `tests/golden.json`
- Modify: `tools/convert.py` (main block and the module-level A4000 helpers at lines 126-150), `tools/build.py`
- Delete: `tools/fetch_sources.sh`

**Interfaces:**
- Consumes: `load_boards` (Task 1).
- Produces:
  - `tools/fixes.py`: `scratje_a4000_pads(src: str) -> dict`, `acill_bom_values(src: str) -> dict`, `scratje_net_crosscheck(board: dict, src: str) -> None` (prints today's "A4000 vs scratje nets" line), and `FIXES: dict[str, Callable]` mapping manifest names to these.
  - `tools/fetch_sources.py`: run as a script, it fetches every source of every board (private too, when the `--private` flag is given) into `sources/<name>` at its pinned commit. It skips sources that are already present, and exits non-zero naming the source if a fetch fails.
  - `convert.py` main block: writes `build/boards.json` from `load_boards(ROOT)`, with the same fields and key order as today: `id, name, kind, src, lic`, then the geometry. It fails if any board's mismatches exceed its `known_track_mismatches`.
  - `build.py`: for each board, in the same order, adds `sch` (`schematic_url` or `None`), then `note` only if present. Writes `dist/Amiga-Board-Tracer.html`. The name stays until Task 3, so the golden comparison holds.

- [ ] **Step 1: Record the baseline before changing code.** Run `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python tools/convert.py && .venv/bin/python tools/build.py`. Write `tests/golden.json` as `{"boards_json_sha256": "...", "dist_html_sha256": "..."}`, using `shasum -a 256 build/boards.json dist/Amiga-Board-Tracer.html`.
- [ ] **Step 2: Write `tests/test_golden.py`.** `test_outputs_unchanged` runs `tools/convert.py` then `tools/build.py` in a subprocess and asserts both sha256 values equal `tests/golden.json`. Skip it with a clear reason if `sources/` is missing.
- [ ] **Step 3: Run** `.venv/bin/pytest tests/test_golden.py -v`. Expected: PASS against the untouched code, which proves the baseline is right.
- [ ] **Step 4: Refactor** as described under Interfaces. Move the module-level scratje/BOM parsing into `fixes.py` functions, so importing `convert` has no side effects. Replace `fetch_sources.sh` with `fetch_sources.py`, which reads the manifests.
- [ ] **Step 5: Run** `rm -rf sources && .venv/bin/python tools/fetch_sources.py && .venv/bin/pytest tests -v`. Expected: all pass, the golden hashes unchanged, and the converter output still shows mismatches 2/4/0.
- [ ] **Step 6: Commit** with message `Drive fetch, convert and build from board manifests`.

### Task 3: Rename, licences and a public-safe repo

**Files:**
- Create: `LICENSE` (GPL-3.0 text from https://www.gnu.org/licenses/gpl-3.0.txt), `README.md`, `tools/check_public.py`, `tests/test_check_public.py`
- Modify: `viewer/shell.html` (title and `<h1>`), `tools/build.py` (outputs), `tools/test_viewer.py`, `tests/golden.json` (new hashes), `CLAUDE.md`, `HANDOFF.md`

**Interfaces:**
- Produces: `dist/index.html` and `dist/Amiga-Board-View.html`, byte-identical; `dist/vercel.json` = `{"regions":["fra1"]}`. `check_public(paths: list[str]) -> list[str]`, returning `"<file>:<line>: <reason>"` for each hit.

- [ ] **Step 1: Write the failing tests** in `tests/test_check_public.py`. `check_public` flags a line containing a macOS home-folder path, a line containing the browser-cache folder name that `HANDOFF.md` mentions today, and an email address (`\b[\w.+-]+@[\w-]+\.[\w.]+\b`). It returns nothing for `README.md` text that names amigapcb.org as the retired site. It ignores files under `sources/`, `schematics/`, `private/`, `.venv/` and `dist/`. It checks the design documents too, and allows GitHub no-reply addresses.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/test_check_public.py -v`. Expected: FAIL, the module doesn't exist.
- [ ] **Step 3: Implement `check_public`.** Its `__main__` runs over `git ls-files` and exits 1 if there are any hits.
- [ ] **Step 4: Update the copy.**
  - Title and `<h1>` become "Amiga Board View".
  - `build.py` writes the two HTML outputs and `vercel.json`.
  - `test_viewer.py` takes a URL argument (default `file://…/dist/index.html`). Run it once against that file and once against `python3 -m http.server --directory dist` on a free port, then stop the server.
  - `README.md` covers: what the site is (spec section 1, in short), the boards table (name, source, licence, generated by hand from the manifests), "code under GPL-3.0-or-later; board data under each source's own licence, listed per board", credits (Acill, scratje, SukkoPera, rhaamo, amigawiki.org), the commands from `CLAUDE.md`, and a note that contributions come through pull requests (the full guide arrives in milestone 7).
  - `CLAUDE.md` and `HANDOFF.md`: replace "for Stefan's own repairs" with the public purpose. Remove the browser-cache paragraph and local paths, keeping the rule "no data from amigapcb.org or its clones". Update the commands to `fetch_sources.py` and the new file names.
- [ ] **Step 5: Run** `.venv/bin/python tools/build.py && .venv/bin/python tools/check_public.py && .venv/bin/python tools/test_viewer.py && .venv/bin/python tools/test_viewer.py http://localhost:<port>/`. Expected: check_public prints no hits, and both viewer runs end with `all passed`.
- [ ] **Step 6: Update `tests/golden.json`** with the new hashes of `build/boards.json` (it must be unchanged) and `dist/index.html`. Run `.venv/bin/pytest tests -v`: all pass.
- [ ] **Step 7: Commit** with message `Rename to Amiga Board View, add GPL licence and README, public-safety check`.

### Task 4: CI and deploy workflow

**Files:**
- Create: `.github/workflows/ci.yml`

**Interfaces:**
- Consumes: every script above. Secrets: `VERCEL_TOKEN`, `VERCEL_ORG_ID` (`team_PWtpTna3LEhn43XuVq8TeXLs`), `VERCEL_PROJECT_ID` (from Task 5).

Two jobs:
- **`check`**, on `pull_request` and on `push` to `main`. Runs on `ubuntu-latest` with Python 3.12, caching `sources/` keyed on the hash of `boards/*/board.yaml`. Steps: `pip install -r requirements.txt`, `playwright install chrome`, `python tools/fetch_sources.py`, `python tools/check_public.py`, `python tools/convert.py`, `python tools/build.py`, `pytest tests -v`, `python tools/test_viewer.py`. Finally it uploads `dist/` as an artifact named `site`.
- **`deploy`**: needs `check`. Its condition is `if: github.event_name == 'push' || github.event.pull_request.head.repo.full_name == github.repository`. It downloads `site`, runs `npm i -g vercel@latest`, then runs `vercel deploy site --yes --token "$VERCEL_TOKEN"` with `--prod` when on `main`. For pull requests, it posts the preview URL as a PR comment using `gh pr comment`.

- [ ] **Step 1: Write the workflow.**
- [ ] **Step 2: Lint it** with `npx --yes action-validator .github/workflows/ci.yml` (or `actionlint` if installed). Expected: no errors.
- [ ] **Step 3: Commit** with message `Add CI checks and Vercel deploy`. It is verified live in Task 5.

### Task 5: Go live

Outward-facing: this creates the public repo and the site. Stefan approved the account, team and names on 2026-12-15.

- [ ] **Step 1: Clean history.** Set the repo's commit email to the GitHub no-reply address (`git config user.email <id>+stefanskotte@users.noreply.github.com`, id from `gh api user --jq .id`). Keep the old history under a local tag `pre-public` that is never pushed. Collapse the history into one commit: `git checkout --orphan public && git commit -m "Amiga Board View: foundation" && git branch -M public main`. Check: `python3 tools/check_public.py` prints no hits, and `git log --format='%ae %ce' main | sort -u` shows only the no-reply address.
- [ ] **Step 2: Create the Vercel project** `amiga-board-view` in the team (`vercel project add amiga-board-view --scope stefan-skottes-projects`). Record its project ID.
- [ ] **Step 3: Stefan creates a Vercel token** (Vercel dashboard → Account Settings → Tokens, scoped to the team). He sets it with `! gh secret set VERCEL_TOKEN -R stefanskotte/amiga-board-view` after the repo exists. This step needs Stefan. Ask, then wait.
- [ ] **Step 4: Create and push the repo:** `gh repo create stefanskotte/amiga-board-view --public --source . --push --description "Open Amiga motherboard explorer: boards, signals, schematics"`. Then set `VERCEL_ORG_ID` and `VERCEL_PROJECT_ID` with `gh secret set`. Then run Step 3.
- [ ] **Step 5: Rerun the `main` workflow** (`gh workflow run ci.yml --ref main`, or push an empty commit). Expected: `check` and `deploy` both green, and the production URL serves Amiga Board View with three boards. Open it and click a pad on each board to confirm.
- [ ] **Step 6: Open a test pull request** (for example a README typo fix). Expected: `check` green, a preview URL comment, and the PR closed without merging. This confirms the PR path. A fork PR can't be tested here, so confirm in the workflow that the `if:` condition is present.
- [ ] **Step 7: Update `HANDOFF.md`** with the live URL, the repo, the deploy flow, and "Milestone 1 done; next: milestone 2 (new viewer at parity)". Commit and push.
