# Delinea Platform Secret Server (Falcon Foundry app)

Version 0.1.0 · built and tested offline against simulators · not yet tried on a real tenant

> **Use at your own risk.** So far this app has only run against simulators. It has not been tested on a real Delinea Platform, Secret Server vault or Falcon tenant. Test it in a non-production tenant first.
>
> This is an independent project. It is not made, endorsed or supported by Delinea or CrowdStrike. Delinea, Secret Server, CrowdStrike, Falcon, Falcon Foundry and Falcon Fusion are trademarks of their owners and are used here only to say what the app works with.

A Falcon Foundry app that gives Falcon Fusion SOAR 25 Secret Server actions, signed in through the **Delinea Platform** with OAuth2 client credentials (scope `xpmheadless`). It replaces an older Secret Server app that signed in to Secret Server directly with a username and password, which the Platform does not support.

## What's in it

| Part | Where | What it does |
|---|---|---|
| API integration | `app/api-integrations/Delinea_Secret_Server.json` | The vendor's full Secret Server OpenAPI spec, rebuilt by `tools/build_spec.py`: OAuth2 token from the Platform, calls to the vault, 25 operations exposed as Fusion SOAR actions. |
| Workflows | `app/workflows/` | On demand: Connection Check, Lookup Secrets, Create Folder. |
| UI page | `app/ui/pages/delinea-console/src/` | Delinea Console: connection test, secret and folder name lookups. IDs and names only. |
| App docs | `app/app_docs/README.md` | What the Falcon App catalog shows: setup and install fields. |
| Manifest | `app/manifest.yml` | The Foundry app definition. The app root is `app/`. |
| Simulators | `mock/` | A simulated Delinea Platform and vault, and a simulator of how Foundry runs an API integration. |
| Phase 0 check | `tools/phase0_check.py` | Run at work against a real Platform test tenant to answer the open token questions. |
| Tests | `tests/` | Python tests (spec, simulated install, Phase 0 check, file rules) and UI tests (Node). |

## Set up (once per computer)

1. Copy the folder anywhere, or clone the repo.
2. Double-click **Setup.cmd**. It finds Python 3.12+ and installs it for your user if it's missing. No packages: the tools use the standard library only.
3. For the UI tests, install Node.js 22 or later (optional).

## Run the tests

Double-click **Run Tests.cmd**, or:

```
py -3 -m unittest discover -s tests -p "test_*.py"
node --test tests\ui\view.test.mjs
```

All tests run offline against the simulators on 127.0.0.1.

## Try it without a tenant

Double-click **Simulator.cmd**. It prints a simulated Platform host, vault host, client ID and secret, and serves until Ctrl+C. Point `tools\phase0_check.py --scheme http --no-proxy` at it with a matching `.env` to see a report.

## Test against real systems

Follow **REAL-TEST.md**. In short: Phase0 Check.cmd, then a small spike app, then the real app. Network use: only `Phase0 Check.cmd` contacts anything, and only the two hosts in your `.env`.

## Rebuild the spec

After changing `spec/actions.json` or the vendor spec:

```
py -3 tools\build_spec.py --variants
```

`py -3 tools\build_spec.py --check` fails if the committed spec is out of date. The tests run the same check.

## Deploy (owner only)

From `app\`: `foundry apps validate --no-prompt`, then `foundry apps deploy`, `foundry apps list-deployments`, `foundry apps release`. Full steps in REAL-TEST.md, section 3.

## Errors

Every tool logs errors with their traceback to `%APPDATA%\DelineaPlatformApp\logs\errors.log` on this computer. Nothing is sent anywhere.

## Third-party files

- `spec/vendor/secret-server-openapi.json`: Delinea's Secret Server OpenAPI spec, MIT license (`spec/vendor/LICENSE-secret-server-spec.txt`). Source and hash in `spec/vendor/SOURCE.md`.
- `app/ui/pages/delinea-console/src/vendor/foundry-js.js`: CrowdStrike foundry-js 0.22.0 (MIT) and its dependencies, bundled into one file by `ui-build/` so the page loads nothing from other servers.

## License

MIT, see `LICENSE`. Third-party parts and their notices are listed in `THIRD-PARTY-NOTICES.md`.
