#!/usr/bin/env python3
# Phase 0 check, Delinea side: run at work against a real Delinea Platform test tenant.
# Answers what the Platform accepts on the token call and whether the token reaches the vault.
# Network: contacts only the two hosts in your .env. Read-only calls. Secrets and tokens are never written out.
"""Usage:
	python tools/phase0_check.py                 reads .env beside the project root
	python tools/phase0_check.py --env path\\to\\.env --no-proxy
Writes logs/phase0-report-<time>.md and prints the same table.
"""

import argparse
import base64
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crash_log

APP = "DelineaPlatformApp"
ROOT = Path(__file__).resolve().parent.parent
TOKEN_PATH = "/identity/api/oauth2/token/xpmplatform"
SCOPE = "xpmheadless"
TIMEOUT = 20
MAX_ENV_BYTES = 20_000
MAX_RESPONSE = 5_000_000
HOST = re.compile(r"^(?=.{1,253}(:\d{1,5})?$)[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?(:\d{1,5})?$")
KEYS = ("DELINEA_PLATFORM_HOST", "DELINEA_CLIENT_ID", "DELINEA_CLIENT_SECRET", "DELINEA_VAULT_HOST")

READ_CHECKS = (
	("Folders lookup", "/api/v1/folders/lookup", {"take": 1}),
	("Secrets lookup", "/api/v1/secrets/lookup", {"take": 1}),
	("Users search", "/api/v1/users", {"take": 1}),
	("Application accounts lookup", "/api/v1/application-accounts/lookup", {"take": 1}),
	("App clients search", "/api/v1/sdk-client-accounts", {"take": 1}),
	("Advanced settings list", "/api/v1/advanced-config-settings", {}),
	("Directory sync status", "/api/v1/directory-services/synchronization", {}),
)


class CheckError(Exception):
	pass


def readEnv(path):
	if not path.is_file():
		raise CheckError("No .env at %s. Copy .env.example to .env and fill it in." % path)
	if path.stat().st_size > MAX_ENV_BYTES:
		raise CheckError(".env is too large")
	values = {}
	for line in path.read_text(encoding="utf-8-sig").splitlines():
		line = line.strip()
		if not line or line.startswith("#") or "=" not in line:
			continue
		key, _, value = line.partition("=")
		key, value = key.strip(), value.strip().strip('"').strip("'")
		if key in KEYS:
			values[key] = value[:2000]
	for key in KEYS[:3]:
		if not values.get(key):
			raise CheckError("%s is missing in .env" % key)
	for key in ("DELINEA_PLATFORM_HOST", "DELINEA_VAULT_HOST"):
		if values.get(key):
			values[key] = values[key].removeprefix("https://").removeprefix("http://").rstrip("/")
			if not HOST.fullmatch(values[key]):
				raise CheckError("%s must be a plain host name, like example.delinea.app" % key)
	return values


class Client:
	def __init__(self, scheme, useProxy):
		self.scheme = scheme
		handlers = [] if useProxy else [urllib.request.ProxyHandler({})]
		self.opener = urllib.request.build_opener(*handlers)

	def call(self, method, host, path, headers=None, form=None, query=None):
		url = "%s://%s%s" % (self.scheme, host, path)
		if query:
			url += "?" + urllib.parse.urlencode(query)
		data = urllib.parse.urlencode(form).encode("utf-8") if form is not None else None
		request = urllib.request.Request(url, data=data, method=method, headers=dict(headers or {}, Accept="application/json"))
		if form is not None:
			request.add_header("Content-Type", "application/x-www-form-urlencoded")
		try:
			with self.opener.open(request, timeout=TIMEOUT) as response:
				return response.status, parse(response.read(MAX_RESPONSE))
		except urllib.error.HTTPError as error:
			return error.code, parse(error.read(MAX_RESPONSE))
		except (urllib.error.URLError, TimeoutError, OSError) as error:
			return 0, {"message": "%s: %s" % (type(error).__name__, getattr(error, "reason", error))}


def parse(raw):
	try:
		return json.loads(raw.decode("utf-8")) if raw else None
	except (ValueError, UnicodeDecodeError):
		return {"message": raw[:200].decode("utf-8", "replace")}


def brief(body):
	"""A short, safe summary of a response: never the token or any field values."""
	if isinstance(body, dict):
		for key in ("error_description", "error", "message"):
			if body.get(key):
				return clean(str(body[key]))
		if "records" in body:
			return "%s record(s) returned" % len(body.get("records") or [])
		return "keys: %s" % ", ".join(sorted(k for k in body if k != "access_token"))[:150]
	if isinstance(body, list):
		return "%d item(s)" % len(body)
	return clean(str(body))


def clean(text):
	return re.sub(r"[|\r\n`<>]", " ", text)[:150]


def tokenAttempt(client, env, scopeIn="body", credentialsIn="body"):
	form = {"grant_type": "client_credentials"}
	headers = {}
	path = TOKEN_PATH
	if scopeIn == "body":
		form["scope"] = SCOPE
	elif scopeIn == "query":
		path += "?scope=" + SCOPE
	if credentialsIn == "body":
		form["client_id"] = env["DELINEA_CLIENT_ID"]
		form["client_secret"] = env["DELINEA_CLIENT_SECRET"]
	else:
		pair = "%s:%s" % (env["DELINEA_CLIENT_ID"], env["DELINEA_CLIENT_SECRET"])
		headers["Authorization"] = "Basic " + base64.b64encode(pair.encode("utf-8")).decode("ascii")
	status, body = client.call("POST", env["DELINEA_PLATFORM_HOST"], path, headers=headers, form=form)
	token = body.get("access_token") if status == 200 and isinstance(body, dict) else None
	return status, body, token


def run(env, client):
	rows = []
	add = lambda name, result, status, note, meaning="": rows.append((name, result, status, note, meaning))

	status, body, token = tokenAttempt(client, env)
	add("Token: scope and credentials in form body", "PASS" if token else "FAIL", status, brief(body), "Documented flow. Must pass.")
	if token and isinstance(body, dict):
		add("Token lifetime", "INFO", status, "expires_in=%s, session_expires_in=%s" % (body.get("expires_in"), body.get("session_expires_in")))
	for label, scopeIn, credentialsIn, meaning in (
		("Token: no scope", "none", "body", "PASS means Foundry works even if it never sends scope."),
		("Token: credentials as HTTP Basic", "body", "basic", "PASS means Foundry works if it sends client auth as Basic."),
		("Token: scope only in URL query", "query", "body", "PASS means the spike-query-scope spec is a usable fallback."),
	):
		attemptStatus, attemptBody, attemptToken = tokenAttempt(client, env, scopeIn, credentialsIn)
		add(label, "INFO", attemptStatus, "accepted" if attemptToken else brief(attemptBody), meaning)
	if not token:
		return rows, None

	auth = {"Authorization": "Bearer " + token}
	status, body = client.call("GET", env["DELINEA_PLATFORM_HOST"], "/vaultbroker/api/vaults", headers=auth)
	vaults = body.get("vaults", []) if status == 200 and isinstance(body, dict) else []
	vaultHost = env.get("DELINEA_VAULT_HOST")
	hosts = []
	for vault in vaults if isinstance(vaults, list) else []:
		url = str((vault.get("connection") or {}).get("url", "")) if isinstance(vault, dict) else ""
		host = urllib.parse.urlsplit(url).netloc
		if host and HOST.fullmatch(host):
			hosts.append((host, bool(vault.get("isDefault"))))
	add("Vault broker", "PASS" if hosts else "FAIL", status, "%d vault(s) listed" % len(hosts) if hosts else brief(body), "Where the vault host for the install form comes from.")
	if not vaultHost and hosts:
		vaultHost = next((h for h, isDefault in hosts if isDefault), hosts[0][0])
	if not vaultHost:
		return rows, None
	if env.get("DELINEA_VAULT_HOST") and hosts and env["DELINEA_VAULT_HOST"] not in [h for h, _ in hosts]:
		add("Vault host in .env", "INFO", "", "not in the broker's list; using the .env value")

	for label, path, query in READ_CHECKS:
		status, body = client.call("GET", vaultHost, path, headers=auth, query=query)
		result = "PASS" if status == 200 else ("PERM" if status == 403 else "FAIL")
		add("Vault: " + label, result, status, brief(body), "PERM: give the service user this Secret Server permission." if result == "PERM" else "")
	return rows, vaultHost


def report(rows, vaultHost, outDir):
	stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
	lines = ["# Phase 0 check, Delinea side", "", "Run: %s" % datetime.now().astimezone().isoformat(" ", "seconds"),
		"Vault host used: %s" % ("found" if vaultHost else "none"), "",
		"| Check | Result | HTTP | Note | What it means |", "|---|---|---|---|---|"]
	for name, result, status, note, meaning in rows:
		lines.append("| %s | %s | %s | %s | %s |" % (name, result, status, note, meaning))
	lines += ["", "Host names, client ID, secret and tokens are left out of this report on purpose."]
	text = "\n".join(lines) + "\n"
	outDir.mkdir(parents=True, exist_ok=True)
	path = outDir / ("phase0-report-%s.md" % stamp)
	path.write_text(text, encoding="utf-8")
	return path, text


def main(argv=None):
	parser = argparse.ArgumentParser(description="Phase 0 check against a real Delinea Platform test tenant (read-only).")
	parser.add_argument("--env", type=Path, default=ROOT / ".env", help="path to the .env file")
	parser.add_argument("--no-proxy", action="store_true", help="ignore system proxy settings")
	parser.add_argument("--out", type=Path, default=ROOT / "logs", help="folder for the report")
	# tests point this at the local simulator; real tenants are always https
	parser.add_argument("--scheme", choices=["https", "http"], default="https", help=argparse.SUPPRESS)
	args = parser.parse_args(argv)
	try:
		env = readEnv(args.env)
		rows, vaultHost = run(env, Client(args.scheme, not args.no_proxy))
		path, text = report(rows, vaultHost, args.out)
		print(text)
		print("Report saved to %s" % path)
		return 0 if rows and rows[0][1] == "PASS" else 2
	except (CheckError, OSError) as error:
		crash_log.record("phase0_check failed", error)
		print("phase0_check: %s" % error, file=sys.stderr)
		return 1


if __name__ == "__main__":
	crash_log.install(APP)
	sys.exit(crash_log.run(APP, main))
