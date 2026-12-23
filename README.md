# Delinea Platform Secret Server (Falcon Foundry app)

Version 0.1.0 · built and tested offline against simulators · not yet tried on a real tenant

> [!WARNING]
> Use at your own risk. This app has run only against simulators. It has not been tested on a real Delinea Platform, Secret Server vault or Falcon tenant. Test it in a non-production tenant first.

This is an independent project. It is not made, endorsed or supported by Delinea or CrowdStrike. Delinea, Secret Server, CrowdStrike, Falcon, Falcon Foundry and Falcon Fusion are trademarks of their owners and are used only to identify what the app works with.

A Falcon Foundry app that gives Falcon Fusion SOAR 25 Secret Server actions, signed in through the **Delinea Platform** with OAuth2 client credentials (scope `xpmheadless`). It replaces an older Secret Server app that signed in to Secret Server directly with a username and password, which the Platform does not support.

## Contents

1. [Components](#components)
2. [Setup](#setup)
3. [Tests](#tests)
   - [Offline tests](#offline-tests)
   - [Simulator](#simulator)
   - [Real systems](#real-systems)
4. [Maintenance](#maintenance)
   - [Rebuilding the spec](#rebuilding-the-spec)
   - [Deployment](#deployment)
5. [Error log](#error-log)
6. [Third-party files](#third-party-files)
7. [License](#license)

## Components

| Component | Path | Function |
|---|---|---|
| API integration | `app/api-integrations/Delinea_Secret_Server.json` | The vendor's full Secret Server OpenAPI spec, rebuilt by `tools/build_spec.py`: OAuth2 token from the Platform, calls to the vault, 25 operations exposed as Fusion SOAR actions. |
| Workflows | `app/workflows/` | On demand: Connection Check, Lookup Secrets, Create Folder. |
| UI page | `app/ui/pages/delinea-console/src/` | Delinea Console: connection test, secret and folder name lookups. IDs and names only. |
| App docs | `app/app_docs/README.md` | Falcon App catalog text: setup and install fields. |
| Manifest | `app/manifest.yml` | The Foundry app definition. The app root is `app/`. |
| Simulators | `mock/` | A simulated Delinea Platform and vault, and a simulator of how Foundry runs an API integration. |
| Phase 0 check | `tools/phase0_check.py` | Run against a real Platform test tenant to resolve the open token questions. |
| Tests | `tests/` | Python tests (spec, simulated install, Phase 0 check, file rules) and UI tests (Node). |

## Setup

Perform once per computer.

1. Copy or clone the repository.
2. Run **Setup.cmd**. It locates Python 3.12 or later and installs it for the current user if absent. The tools use the standard library only.
3. Optional: install Node.js 22 or later for the UI tests.

## Tests

### Offline tests

Run **Run Tests.cmd**, or run each suite directly. All tests run offline against the simulators on 127.0.0.1.

Command Prompt:

```bat
py -3 -m unittest discover -s tests -p "test_*.py"
```

Command Prompt:

```bat
node --test tests\ui\view.test.mjs
```

### Simulator

Run **Simulator.cmd**. It prints a simulated Platform host, vault host, client ID and secret, and serves until Ctrl+C. To produce a report, put those values in `.env` and run the Phase 0 check against it.

Command Prompt:

```bat
py -3 tools\phase0_check.py --scheme http --no-proxy
```

### Real systems

Follow [REAL-TEST.md](REAL-TEST.md): the Phase 0 check, then a spike app, then the full app.

> [!NOTE]
> Only `Phase0 Check.cmd` makes network connections, and only to the two hosts in `.env`.

## Maintenance

### Rebuilding the spec

Run after changing `spec/actions.json` or the vendor spec.

Command Prompt:

```bat
py -3 tools\build_spec.py --variants
```

The check fails if the committed spec is out of date. The tests run the same check.

Command Prompt:

```bat
py -3 tools\build_spec.py --check
```

### Deployment

Owner only. Run from `app\`. The full procedure is in [REAL-TEST.md](REAL-TEST.md), section 3.

Command Prompt:

```bat
foundry apps validate --no-prompt
```

Command Prompt:

```bat
foundry apps deploy
```

Command Prompt:

```bat
foundry apps list-deployments
```

Command Prompt:

```bat
foundry apps release
```

## Error log

Every tool logs errors with their traceback to `%APPDATA%\DelineaPlatformApp\logs\errors.log` on this computer. Nothing is sent anywhere.

## Third-party files

- `spec/vendor/secret-server-openapi.json`: Delinea's Secret Server OpenAPI spec, MIT license (`spec/vendor/LICENSE-secret-server-spec.txt`). Source and hash in `spec/vendor/SOURCE.md`.
- `app/ui/pages/delinea-console/src/vendor/foundry-js.js`: CrowdStrike foundry-js 0.22.0 (MIT) and its dependencies, bundled into one file by `ui-build/` so the page loads nothing from other servers.

## License

MIT, see `LICENSE`. Third-party parts and their notices are listed in `THIRD-PARTY-NOTICES.md`.
