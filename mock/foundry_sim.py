#!/usr/bin/env python3
# Simulates how Falcon Foundry runs an API integration: install-form values, OAuth2 client-credentials token
# from the spec's tokenUrl, request validation against the spec, Bearer call to the server URL.
# Foundry's real behavior on the open Phase 0 points (scope, client auth style) is a setting here, not a fact.

import base64
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

METHODS = ("get", "put", "post", "delete", "patch")
VARIABLE = re.compile(r"\{([A-Za-z0-9_]+)\}")
MAX_RESPONSE = 10_000_000
TIMEOUT = 15
TOKEN_SKEW = 60


class SimError(Exception):
	pass


class FoundryProxySim:
	def __init__(self, spec, install, scheme="https", clientAuth="body", sendScope=True, clock=time.time):
		"""install: {"variables": {...}, "clientId": ..., "clientSecret": ...}, as typed into the install form."""
		self.spec = spec
		self.scheme = scheme
		self.clientAuth = clientAuth
		self.sendScope = sendScope
		self.clock = clock
		self.token = None
		self.tokenExpires = 0
		self.tokenFetches = 0
		server = spec["servers"][0]
		self.variables = {}
		for name in server.get("variables", {}):
			value = str(install.get("variables", {}).get(name, "")).strip()
			if not value:
				raise SimError("Install form: %s is required" % name)
			if "://" in value or "/" in value:
				raise SimError("Install form: %s must be a host name without https:// or a path" % name)
			self.variables[name] = value
		self.clientId = install.get("clientId") or ""
		self.clientSecret = install.get("clientSecret") or ""
		if not self.clientId or not self.clientSecret:
			raise SimError("Install form: client ID and secret are required")
		schemes = spec["components"]["securitySchemes"]
		requirement = spec["security"][0]
		self.schemeName = next(iter(requirement))
		self.scopes = requirement[self.schemeName]
		flow = schemes[self.schemeName]["flows"]["clientCredentials"]
		self.tokenUrl = self.absolute(self.resolve(flow["tokenUrl"]))
		self.baseUrl = self.absolute(self.resolve(server["url"]))
		self.operations = {}
		for path, item in spec["paths"].items():
			for method in METHODS:
				op = item.get(method)
				if isinstance(op, dict) and op.get("operationId"):
					params = [p for p in item.get("parameters", []) + op.get("parameters", []) if isinstance(p, dict)]
					self.operations[op["operationId"]] = (method.upper(), path, params, op)

	def resolve(self, template):
		def swap(found):
			if found.group(1) not in self.variables:
				raise SimError("Unknown variable {%s}" % found.group(1))
			return self.variables[found.group(1)]
		return VARIABLE.sub(swap, template)

	def absolute(self, url):
		if url.startswith(("http://", "https://")):
			return url if self.scheme == "https" else "http://" + url.split("://", 1)[1]
		return "%s://%s" % (self.scheme, url)

	def fetchToken(self):
		form = {"grant_type": "client_credentials"}
		headers = {"Content-Type": "application/x-www-form-urlencoded", "Accept": "application/json"}
		if self.sendScope and self.scopes:
			form["scope"] = " ".join(self.scopes)
		if self.clientAuth == "basic":
			pair = "%s:%s" % (self.clientId, self.clientSecret)
			headers["Authorization"] = "Basic " + base64.b64encode(pair.encode("utf-8")).decode("ascii")
		else:
			form["client_id"] = self.clientId
			form["client_secret"] = self.clientSecret
		status, body = send("POST", self.tokenUrl, headers, urllib.parse.urlencode(form).encode("utf-8"))
		self.tokenFetches += 1
		if status != 200 or not isinstance(body, dict) or not body.get("access_token"):
			raise SimError("Token request failed with HTTP %s: %s" % (status, describe(body)))
		self.token = body["access_token"]
		lifetime = body.get("expires_in")
		lifetime = lifetime if isinstance(lifetime, int) and 0 < lifetime < 86400 else 300
		self.tokenExpires = self.clock() + lifetime - TOKEN_SKEW

	def execute(self, operationId, request=None):
		"""Same shape as the function proxy: returns {"status_code": int, "body": vendor JSON}."""
		if operationId not in self.operations:
			raise SimError("No operation %s in the spec" % operationId)
		method, path, params, op = self.operations[operationId]
		request = request or {}
		given = request.get("params", {})
		self.validate(operationId, params, given)
		url = self.baseUrl + VARIABLE.sub(lambda m: urllib.parse.quote(str(given["path"][m.group(1)]), safe=""), path)
		query = given.get("query") or {}
		if query:
			url += "?" + urllib.parse.urlencode({k: str(v).lower() if isinstance(v, bool) else v for k, v in query.items()})
		if not self.token or self.clock() >= self.tokenExpires:
			self.fetchToken()
		headers = {"Authorization": "Bearer " + self.token, "Accept": "application/json"}
		data = None
		if "json" in request:
			headers["Content-Type"] = "application/json"
			data = json.dumps(request["json"]).encode("utf-8")
		status, body = send(method, url, headers, data)
		return {"status_code": status, "body": body}

	def validate(self, operationId, params, given):
		"""Foundry validates the request against the spec before proxying it."""
		known = {(p["name"], p["in"]): p for p in params}
		for place in ("path", "query", "header"):
			values = given.get(place) or {}
			if not isinstance(values, dict):
				raise SimError("400 request failed schema validation: params.%s must be an object" % place)
			for name, value in values.items():
				spec = known.get((name, place))
				if spec is None:
					raise SimError("400 request failed schema validation: unknown %s parameter %s on %s" % (place, name, operationId))
				kind = (spec.get("schema") or {}).get("type")
				ok = {"integer": isinstance(value, int) and not isinstance(value, bool),
					"number": isinstance(value, (int, float)) and not isinstance(value, bool),
					"boolean": isinstance(value, bool),
					"string": isinstance(value, str)}.get(kind, True)
				if not ok:
					raise SimError("400 request failed schema validation: /properties/params/properties/%s/%s must be %s" % (place, name, kind))
		for (name, place), spec in known.items():
			if spec.get("required") and name not in (given.get(place) or {}):
				raise SimError("400 request failed schema validation: missing required %s parameter %s" % (place, name))


# the simulator only ever talks to the local mock, so system proxy settings are ignored
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def send(method, url, headers, data):
	request = urllib.request.Request(url, data=data, headers=headers, method=method)
	try:
		with OPENER.open(request, timeout=TIMEOUT) as response:
			return response.status, parse(response.read(MAX_RESPONSE + 1))
	except urllib.error.HTTPError as error:
		return error.code, parse(error.read(MAX_RESPONSE + 1))


def parse(raw):
	if len(raw) > MAX_RESPONSE:
		raise SimError("Response too large")
	if not raw:
		return None
	try:
		return json.loads(raw.decode("utf-8"))
	except (ValueError, UnicodeDecodeError):
		return raw[:500].decode("utf-8", "replace")


def describe(body):
	if isinstance(body, dict):
		return str(body.get("error_description") or body.get("error") or body.get("message") or "")[:200]
	return str(body)[:200]
