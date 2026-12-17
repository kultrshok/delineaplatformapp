# Delinea Platform Secret Server: ai-readme

The handbook for an AI session changing this project without the conversation it was built in. Read it in full, then README.md. Update this file, README.md and VERSION in the same pass as any change. The shared work rules (`WorkCode\ai-readme.md` and `WORK-PROFILE.md`) apply; the important ones are repeated here.

## 1. Rules that apply here

- **Simulated development only.** The AI session never reaches real tenants. Everything is built and tested against the simulators in `mock/`. The owner tests on real systems at work, after the security gates, using REAL-TEST.md. Every change keeps the tests offline and adds or updates REAL-TEST.md steps when it changes what must be checked for real.
- **Anonymous.** No employer, tenant, CID, customer or person names, no real host names, anywhere in the repo. Sample data uses `example.com` / `example.org` and generic hosts (web01, db02). The exceptions are the vendor license file and `THIRD-PARTY-NOTICES.md`, kept because MIT requires the notices.
- **No secrets in the repo.** Credentials live only in the Falcon install form. `phase0_check.py` reads `.env` (git-ignored) and never writes a secret, token or host name to its report.
- **Offline at runtime.** The UI page loads nothing from other servers (foundry-js is bundled locally). Only `phase0_check.py` uses the network, only when the owner runs it, and only to the hosts in `.env`.
- **Every error is trapped and logged** with `tools/crash_log.py` (`crash_log.install`, `record`, `run`). The UI page catches every failure, shows plain words and logs to the console. Never `except: pass` on a real failure.
- **Standard library only** for Python. `requirements.txt` stays empty unless a package does a real job; then pin with hashes.
- Comments on their own line. Tabs. camelCase. `.cmd` files CRLF. Versions x.y.z from 0.1.0.
- **Don't deploy.** Give the owner the commands.

## 2. Design intent (owner decisions)

- Rebuild of the older Secret Server Foundry app, but signed in through the Delinea Platform: OAuth2 client credentials, token from `https://<platform>/identity/api/oauth2/token/xpmplatform` with `scope=xpmheadless`, Bearer token sent to the vault host.
- Declarative first: one API integration with the vendor's full spec, operations exposed as Fusion SOAR actions. No functions and no collections (nothing needs them). A function is the fallback only if Foundry can't do the two-host token flow.
- Use the vendor's spec, untrimmed. Our changes live in `tools/build_spec.py`, never hand edits to the generated JSON.
- The UI never asks for or shows secret values.
- Action names start with "Delinea" and use only letters, digits and spaces (they become workflow data paths).

## 3. File map

| File | What it does |
|---|---|
| `app/manifest.yml` | Foundry app definition. **Written by hand offline** (the Foundry CLI couldn't be downloaded in the build environment), modeled on the vendor samples. IDs are blank until the first deploy writes them; commit them then. |
| `app/api-integrations/Delinea_Secret_Server.json` | Generated. Do not edit. |
| `app/workflows/*.yml` | Three on-demand sample workflows. |
| `app/ui/pages/delinea-console/src/` | `index.html`, `styles.css`, `app.js` (DOM glue, foundry-js), `view.js` (pure logic: `buildRequest`, `readResponse`, `describeStatus`), `vendor/foundry-js.js` (bundled). |
| `app/app_docs/README.md` | Shown in the Falcon App catalog. |
| `spec/vendor/` | Vendor spec, its license and `SOURCE.md` (URL, commit, SHA-256). |
| `spec/actions.json` | The 25 exposed operations: operationId, action name, description, group. |
| `spec/variants/spike-*.json` | Small Phase 0 specs (3 read-only operations): `main`, `https-token`, `query-scope`. `local/` is git-ignored. |
| `tools/build_spec.py` | `build(variant)`, `check(spec, actions)`, `trimForSpike(spec)`, `tokenUrl(variant)`. CLI: default, `--variants`, `--check`, `--variant fixed-platform --platform-host`. |
| `tools/phase0_check.py` | Real-tenant check: `readEnv`, `run(env, client)`, `report(rows, vaultHost, outDir)`. |
| `tools/crash_log.py`, `tools/Setup-Python.ps1` | Copies of the work masters. Change only by updating the master and re-copying. |
| `mock/mock_delinea.py` | `Simulator(Options)`: Platform (token, vault broker) and vault (the 25 operations, in-memory made-up data) on 127.0.0.1. `Options` flips the open Phase 0 questions. |
| `mock/foundry_sim.py` | `FoundryProxySim(spec, install, scheme, clientAuth, sendScope, clock)`: install-form checks, token fetch and cache, request validation against the spec, `execute(operationId, request)` returning `{status_code, body}`. |
| `ui-build/` | `package.json` + lockfile + `entry.js`: `npm ci && npm run bundle` rebuilds `vendor/foundry-js.js`. |
| `tests/` | `test_build_spec.py`, `test_simulation.py`, `test_phase0.py`, `test_app_files.py`, `ui/view.test.mjs`. |

## 4. Systems reference

- **Two hosts.** Server URL `{vaultHost}/api`; token URL `{platformHost}/identity/api/oauth2/token/xpmplatform`. Neither has a scheme or default (Foundry adds https and would show a dropdown for a default).
- **Open Phase 0 questions** (see FoundryNotes build plan, section 5): does Foundry resolve a second server variable in `tokenUrl`; does it send `scope`; does it send client auth in the body or as Basic; does it refresh after about an hour. The simulators cover both answers to each, so whatever work finds maps to a tested path.
- **Workflow data path:** `<action key>.API_Integration.Custom_Delinea_Secret_Server.<action name with underscores>.body`. Unverified on a real tenant; REAL-TEST.md says to compare it with the editor's Workflow data panel.
- **Query parameters are typed.** `take` is an integer. Foundry validates before sending; so does the simulator.
- Token lifetime about 3600 s; the simulator refreshes 60 s early.

## 5. How-to

- **Expose another operation:** add it to `spec/actions.json`, run `py -3 tools\build_spec.py --variants`, add a route in `mock/mock_delinea.py` and a line in `test_every_workflow_action_runs`, run the tests, update README counts and `app/app_docs/README.md`.
- **Switch to a spike variant that won at work:** change `build()` defaults in `build_spec.py`, rebuild, update tests that assert the token URL, update REAL-TEST.md.
- **Update the vendor spec:** replace the file, update the hash in `SOURCE.md` and `build_spec.py`, rebuild, run the tests (missing operationIds fail the build).
- **Update foundry-js:** change the version in `ui-build/package.json`, `npm install`, `npm run bundle`, run the UI tests.

## 6. Testing

`Run Tests.cmd`, or `py -3 -m unittest discover -s tests -p "test_*.py"` and `node --test tests\ui\view.test.mjs`. 34 Python tests and 5 UI tests, all offline. They must cover: the committed spec is current; every exposed action runs through the Foundry simulator against the Delinea simulator; token reuse and refresh; both answers to each open question; the Phase 0 report holds no secret, token or host; no em dashes, AI trailers or personal paths in the repo.

## 7. Backlog

- Phase 0 at work (REAL-TEST.md sections 1 and 2), then fix whatever it finds.
- Validate the hand-written manifest with the Foundry CLI.
- Phase 2, if needed: a Platform identity integration for user and directory actions (in Platform-linked vaults, users and AD sync usually belong to the Platform).
- Least-privilege role list for the service user.

## 8. Changelog

- **0.1.0** (2026-12-17): first build, offline. Spec builder, 25 actions, three workflows, Delinea Console page, simulators, Phase 0 check, tests, REAL-TEST.md.
