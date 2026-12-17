#!/usr/bin/env python3
# Builds the Foundry API integration spec from the vendor's Secret Server OpenAPI spec:
# Delinea Platform OAuth2 client credentials, vault host as a server variable, chosen operations exposed to Fusion SOAR.
"""Usage:
	python tools/build_spec.py                    build app/api-integrations/Delinea_Secret_Server.json
	python tools/build_spec.py --variants         also build the small Phase 0 spike specs into spec/variants/
	python tools/build_spec.py --check            build in memory and fail if the committed file differs
	python tools/build_spec.py --variant fixed-platform --platform-host <tenant>.delinea.app
		builds spec/variants/local/spike-fixed-platform.json (git-ignored, holds a real host name)
"""

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import crash_log

APP = "DelineaPlatformApp"
ROOT = Path(__file__).resolve().parent.parent
VENDOR_SPEC = ROOT / "spec" / "vendor" / "secret-server-openapi.json"
VENDOR_SHA256 = "d1bf24aeba2f52f277e3fbf764f1a2d9ce08ae70162417960ca884d9e558ba3a"
ACTIONS = ROOT / "spec" / "actions.json"
OUTPUT = ROOT / "app" / "api-integrations" / "Delinea_Secret_Server.json"
VARIANTS_DIR = ROOT / "spec" / "variants"
MAX_SPEC_BYTES = 50_000_000
MAX_ACTIONS = 200

SCHEME = "delineaPlatform"
SCOPE = "xpmheadless"
TOKEN_PATH = "/identity/api/oauth2/token/xpmplatform"
METHODS = ("get", "put", "post", "delete", "patch", "head", "options", "trace")
HOST_PATTERN = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")
NAME_PATTERN = re.compile(r"^[A-Za-z0-9 ]{3,80}$")

INSTALL_HELP = """Secret Server through the Delinea Platform, signed in with OAuth2 client credentials.

Before installing:
1. In the Delinea Platform, create a role with the permissions the actions need, a group holding that role, and a service user in the group. The service user's name is the client ID and its password is the client secret.
2. In Secret Server, give that user the roles and folder permissions for the actions you will use.
3. Find the vault host under Platform Settings > Secret Server Connection (or GET /vaultbroker/api/vaults on the Platform).

Install form:
- platformHost: the Platform tenant host, for example example.delinea.app (no https://).
- vaultHost: the Secret Server vault host, for example example.secretservercloud.com (no https://).
- Client ID and client secret: the service user's name and password.

The token is requested from the Platform with grant_type=client_credentials and scope=xpmheadless, and sent as a Bearer token to the vault."""


class BuildError(Exception):
	pass


def loadJson(path, maxBytes):
	size = path.stat().st_size
	if size > maxBytes:
		raise BuildError("%s is %d bytes, over the %d byte limit" % (path.name, size, maxBytes))
	data = path.read_bytes()
	return data, json.loads(data.decode("utf-8"))


def loadVendor():
	data, spec = loadJson(VENDOR_SPEC, MAX_SPEC_BYTES)
	digest = hashlib.sha256(data).hexdigest()
	if digest != VENDOR_SHA256:
		raise BuildError("Vendor spec hash is %s, expected %s. See spec/vendor/SOURCE.md." % (digest, VENDOR_SHA256))
	if not str(spec.get("openapi", "")).startswith("3."):
		raise BuildError("Vendor spec is not OpenAPI 3")
	return spec


def loadActions():
	_, data = loadJson(ACTIONS, 1_000_000)
	actions = data.get("actions")
	if not isinstance(actions, list) or not actions or len(actions) > MAX_ACTIONS:
		raise BuildError("spec/actions.json needs 1 to %d actions" % MAX_ACTIONS)
	seenIds, seenNames = set(), set()
	for action in actions:
		opId, name, description = action.get("operationId"), action.get("name"), action.get("description")
		if not isinstance(opId, str) or not re.fullmatch(r"[A-Za-z0-9_]{1,120}", opId):
			raise BuildError("Bad operationId: %r" % (opId,))
		if not isinstance(name, str) or not NAME_PATTERN.fullmatch(name):
			raise BuildError("Action name must be 3 to 80 letters, digits or spaces: %r" % (name,))
		if not isinstance(description, str) or not 3 <= len(description) <= 200:
			raise BuildError("Action description must be 3 to 200 characters: %r" % (opId,))
		if opId in seenIds or name in seenNames:
			raise BuildError("Duplicate action: %s / %s" % (opId, name))
		seenIds.add(opId)
		seenNames.add(name)
	return actions


def operations(spec):
	for path, item in spec.get("paths", {}).items():
		if not isinstance(item, dict):
			continue
		for method in METHODS:
			op = item.get(method)
			if isinstance(op, dict):
				yield path, method, item, op


def tokenUrl(variant, platformHost=None):
	if variant == "main":
		return "{platformHost}" + TOKEN_PATH
	if variant == "https-token":
		return "https://{platformHost}" + TOKEN_PATH
	if variant == "query-scope":
		return "{platformHost}" + TOKEN_PATH + "?scope=" + SCOPE
	if variant == "fixed-platform":
		if not platformHost or not HOST_PATTERN.fullmatch(platformHost):
			raise BuildError("fixed-platform needs --platform-host as a plain host name, like example.delinea.app")
		return "https://" + platformHost + TOKEN_PATH
	raise BuildError("Unknown variant: %s" % variant)


def dedupParameters(spec):
	"""Operation parameters that repeat a path-level one (same name and place) are dropped. Foundry rejects them as 'items are equal'."""
	removed = 0
	for _, _, item, op in operations(spec):
		pathParams = {(p.get("name"), p.get("in")) for p in item.get("parameters", []) if isinstance(p, dict)}
		if not pathParams or not isinstance(op.get("parameters"), list):
			continue
		before = len(op["parameters"])
		op["parameters"] = [p for p in op["parameters"] if not (isinstance(p, dict) and (p.get("name"), p.get("in")) in pathParams)]
		removed += before - len(op["parameters"])
	return removed


def build(variant="main", platformHost=None):
	spec = copy.deepcopy(loadVendor())
	actions = loadActions()

	spec["info"]["title"] = "Delinea Secret Server via Delinea Platform"
	spec["info"]["description"] = INSTALL_HELP
	spec["info"].pop("termsOfService", None)

	variables = {"vaultHost": {"description": "Secret Server vault host, for example example.secretservercloud.com. No https://."}}
	if variant != "fixed-platform":
		variables["platformHost"] = {"description": "Delinea Platform tenant host, for example example.delinea.app. No https://."}
	spec["servers"] = [{"url": "{vaultHost}/api", "variables": variables}]

	scopes = {} if variant == "query-scope" else {SCOPE: "Delinea Platform headless API access"}
	spec.setdefault("components", {})["securitySchemes"] = {
		SCHEME: {
			"type": "oauth2",
			"description": "Delinea Platform service user, OAuth2 client credentials, scope xpmheadless.",
			"flows": {"clientCredentials": {"tokenUrl": tokenUrl(variant, platformHost), "scopes": scopes}},
			"x-cs-client-id-label": "Client ID (service user name)",
			"x-cs-client-secret-label": "Client secret (service user password)",
		}
	}
	spec["security"] = [{SCHEME: [] if variant == "query-scope" else [SCOPE]}]

	byId = {}
	for _, _, _, op in operations(spec):
		op.pop("security", None)
		op.pop("x-cs-operation-config", None)
		if op.get("operationId"):
			byId[op["operationId"]] = op
	dedupParameters(spec)

	missing = [a["operationId"] for a in actions if a["operationId"] not in byId]
	if missing:
		raise BuildError("Not in the vendor spec: %s" % ", ".join(missing))
	for action in actions:
		byId[action["operationId"]]["x-cs-operation-config"] = {
			"workflow": {
				"name": action["name"],
				"description": action["description"],
				"expose_to_workflow": True,
				"system": False,
			}
		}
	check(spec, actions)
	return spec


def check(spec, actions):
	"""Foundry rules the built spec must keep. Raises BuildError on the first broken one."""
	server = spec["servers"][0]
	if "://" in server["url"]:
		raise BuildError("Server URL must not include a scheme")
	for name, var in server.get("variables", {}).items():
		if "default" in var or "enum" in var:
			raise BuildError("Server variable %s must have no default or enum (it becomes a dropdown)" % name)
	schemes = spec["components"]["securitySchemes"]
	if list(schemes) != [SCHEME]:
		raise BuildError("Exactly one security scheme expected")
	flows = schemes[SCHEME]["flows"]
	if list(flows) != ["clientCredentials"]:
		raise BuildError("Only the clientCredentials flow is supported by Foundry")
	ids, exposed = set(), 0
	for path, method, item, op in operations(spec):
		opId = op.get("operationId")
		if opId in ids:
			raise BuildError("Duplicate operationId %s" % opId)
		ids.add(opId)
		if "security" in op:
			raise BuildError("Per-operation security left on %s %s" % (method, path))
		pathParams = {(p.get("name"), p.get("in")) for p in item.get("parameters", []) if isinstance(p, dict)}
		for p in op.get("parameters", []):
			if isinstance(p, dict) and (p.get("name"), p.get("in")) in pathParams:
				raise BuildError("Duplicate parameter %s on %s" % (p.get("name"), opId))
		config = op.get("x-cs-operation-config")
		if config:
			workflow = config.get("workflow", {})
			if workflow.get("expose_to_workflow") is not True or "expose_to_workflow" in config:
				raise BuildError("x-cs-operation-config must nest expose_to_workflow under workflow on %s" % opId)
			exposed += 1
	if exposed != len(actions):
		raise BuildError("Exposed %d operations, expected %d" % (exposed, len(actions)))


def refsIn(node, found):
	if isinstance(node, dict):
		ref = node.get("$ref")
		if isinstance(ref, str) and ref.startswith("#/components/"):
			found.add(tuple(ref[len("#/components/"):].split("/", 1)))
		for value in node.values():
			refsIn(value, found)
	elif isinstance(node, list):
		for value in node:
			refsIn(value, found)
	return found


def trimForSpike(spec):
	"""Keeps only the read-only spike operations and the components they reference, so a spike app deploys fast."""
	keep = {opId for opId in SPIKE_OPERATIONS}
	paths = {}
	for path, item in spec["paths"].items():
		ops = {m: o for m, o in item.items() if m in METHODS and isinstance(o, dict) and o.get("operationId") in keep}
		if ops:
			extra = {k: v for k, v in item.items() if k not in METHODS}
			paths[path] = {**extra, **ops}
	spec["paths"] = paths
	components = spec["components"]
	wanted, queue = set(), list(refsIn(paths, set()))
	while queue:
		key = queue.pop()
		if key in wanted:
			continue
		wanted.add(key)
		section, name = key
		queue.extend(refsIn(components.get(section, {}).get(name, {}), set()))
	for section in list(components):
		if section == "securitySchemes":
			continue
		components[section] = {n: v for n, v in components[section].items() if (section, n) in wanted}
	spec["info"]["title"] += " (Phase 0 spike)"
	return spec


SPIKE_OPERATIONS = ("FoldersService_Lookup", "SecretsService_SearchSecretLookup", "UsersService_SearchUsers")


def render(spec):
	return json.dumps(spec, indent=1, ensure_ascii=False) + "\n"


def writeFile(path, text):
	path.parent.mkdir(parents=True, exist_ok=True)
	temp = path.with_suffix(path.suffix + ".tmp")
	temp.write_text(text, encoding="utf-8", newline="\n")
	temp.replace(path)
	print("wrote %s" % path.relative_to(ROOT))


def main(argv=None):
	parser = argparse.ArgumentParser(description="Build the Foundry API integration spec.")
	parser.add_argument("--check", action="store_true", help="fail if the committed spec is out of date")
	parser.add_argument("--variants", action="store_true", help="also build the Phase 0 spike variants")
	parser.add_argument("--variant", choices=["fixed-platform"], help="build one local-only variant")
	parser.add_argument("--platform-host", help="plain host name for the fixed-platform variant")
	args = parser.parse_args(argv)
	try:
		if args.variant:
			writeFile(VARIANTS_DIR / "local" / "spike-fixed-platform.json", render(trimForSpike(build("fixed-platform", args.platform_host))))
			return 0
		text = render(build("main"))
		if args.check:
			current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
			if current != text:
				print("app/api-integrations/Delinea_Secret_Server.json is out of date: run tools/build_spec.py", file=sys.stderr)
				return 1
			print("spec is up to date")
			return 0
		writeFile(OUTPUT, text)
		if args.variants:
			for variant in ("main", "https-token", "query-scope"):
				writeFile(VARIANTS_DIR / ("spike-%s.json" % variant), render(trimForSpike(build(variant))))
		return 0
	except (BuildError, OSError, ValueError) as error:
		crash_log.record("build_spec failed", error)
		print("build_spec: %s" % error, file=sys.stderr)
		return 1


if __name__ == "__main__":
	crash_log.install(APP)
	sys.exit(crash_log.run(APP, main))
