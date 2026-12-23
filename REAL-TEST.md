# Real-system test checklist

Run after the code has passed security review. All components have been tested only against simulators. Tick each box and record the result in `logs\`.

## Contents

1. [Delinea side](#1-delinea-side-about-5-minutes)
2. [Foundry spike](#2-foundry-spike-about-30-minutes)
3. [Full app](#3-full-app-about-1-hour)
4. [Results](#4-results)

## Prerequisites

 a Delinea Platform test tenant with a service user (client ID and secret), a Secret Server vault connected to it, a Falcon test CID with Falcon Developer and Workflow Author roles, and the Foundry CLI 2.1.3 or later.

## 1. Delinea side (about 5 minutes)

- [ ] Copy `.env.example` to `.env` and fill it in. Never commit `.env`.
- [ ] Double-click **Phase0 Check.cmd** (add `--no-proxy` only if the proxy blocks the connection).
- [ ] "Token: scope and credentials in form body" is PASS. If FAIL: wrong host, client ID or secret, or the service user is disabled.
- [ ] Note the three INFO rows: no scope, HTTP Basic, scope in URL query. They say which spike spec can work.
- [ ] "Vault broker" is PASS and each "Vault:" row is PASS. A PERM row means the service user needs that Secret Server permission.

## 2. Foundry spike (about 30 minutes)

A temporary app with three read-only operations that shows how Foundry handles the Platform token.

- [ ] `foundry profile list` shows the test CID.
- [ ] In an empty folder: `foundry apps create --name "Delinea Spike" --description "Phase 0 token test" --no-prompt --no-git`, then `cd "Delinea Spike"`.
- [ ] `foundry api-integrations create --name "Delinea Spike" --description "Phase 0 spike" --spec <repo>\spec\variants\spike-main.json --no-prompt`
- [ ] `foundry apps validate --no-prompt` passes.
- [ ] `foundry apps deploy --no-prompt --change-type Major --change-log "Phase 0 spike"`, then `foundry apps list-deployments`, then `foundry apps release --change-type Major --deployment-id <id> --notes "Phase 0 spike release" --no-prompt`.
- [ ] Install from App catalog. The form asks for **both** platformHost and vaultHost. (If not: second variable in tokenUrl is not supported. Try `spike-https-token.json`, then the fixed-platform variant below.)
- [ ] In Fusion SOAR, make an on-demand workflow with the action "Delinea Lookup Folders" (take 1) and Print data. Run it. HTTP 200 means Foundry sent the scope and the token reached the vault.
- [ ] If the token is refused for scope: redo the spike with `spike-query-scope.json` (only useful if the Phase0 "scope only in URL query" row said accepted).
- [ ] Last resort: `python tools\build_spec.py --variant fixed-platform --platform-host <tenant host>` builds `spec\variants\local\spike-fixed-platform.json` (git-ignored, holds the real host). Try that.
- [ ] Wait more than an hour and run the workflow again: it must still work (token refresh).
- [ ] Uninstall and delete the spike app.

Record the outcome and the working spec variant.

## 3. Full app (about 1 hour)

Only after the spike works with `spike-main.json`. If another variant won, change `tools\build_spec.py` to build that one, rebuild, and run the tests first.

- [ ] `cd app`, then `foundry apps validate --no-prompt`. The manifest was written by hand, offline: if validate complains, fix the field it names, or recreate the app with `foundry apps create` and copy the folders in.
- [ ] Deploy and release (as above, `--change-type Major` the first time). Commit the IDs the deploy writes into `manifest.yml`.
- [ ] Install, fill the same four fields.
- [ ] Open the **Delinea Console** page: Test connection says Connected. Look up a secret and a folder by name.
- [ ] Run **Delinea Connection Check**, **Delinea Lookup Secrets** and **Delinea Create Folder** (use a test parent folder). Copy each Print data path from the editor's Workflow data panel and compare with the workflow file. Fix the file if it differs.
- [ ] Try one action from each group in a scratch workflow: list advanced settings, list users, look up application accounts, list app clients, directory sync status. Note any 403 (permission) or 404 (endpoint not on this vault).
- [ ] Do **not** run the delete, revoke or sync actions against anything that matters.

## 4. Results

Record the Phase 0 report and the list of failures.

> [!NOTE]
> Remove host names, tenant names and secrets before sharing results.
