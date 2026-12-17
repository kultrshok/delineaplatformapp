# Vendor spec source

- File: `secret-server-openapi.json` (Secret Server REST API 11.7.2, OpenAPI 3.0.0, 826 paths, 1037 operations)
- From: https://github.com/DelineaXPM/delinea-mcp, `docs/delinea-secret-server-openapi-spec.json`, commit 7a8bd860b860618f28f503270d536183ad69e8ac (2026-12-15)
- SHA-256: d1bf24aeba2f52f277e3fbf764f1a2d9ce08ae70162417960ca884d9e558ba3a
- License: MIT, see `LICENSE-secret-server-spec.txt` (kept because the license requires it)

`tools/build_spec.py` checks the hash before it builds. To update the spec, download the new file, replace this one, update the hash here and in `tools/build_spec.py`, rebuild and run the tests.
