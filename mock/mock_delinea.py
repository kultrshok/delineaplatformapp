#!/usr/bin/env python3
# Simulated Delinea Platform (token, vault broker) and Secret Server vault for offline tests and demos.
# Standard library only. Listens on 127.0.0.1 only. Made-up data.
"""Run alone for a manual demo:
	python mock/mock_delinea.py
prints the two hosts, a test client ID and secret, and serves until Ctrl+C.
"""

import base64
import itertools
import json
import re
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

TOKEN_PATH = "/identity/api/oauth2/token/xpmplatform"
SCOPE = "xpmheadless"
MAX_BODY = 1_000_000
AUTH_FAILED = {"message": "Authentication failed or expired token."}


class Options:
	"""What the simulated Platform accepts. The real answers are Phase 0 questions, so tests flip these."""

	def __init__(self, **values):
		self.requireScope = values.get("requireScope", True)
		self.acceptBodyCredentials = values.get("acceptBodyCredentials", True)
		self.acceptBasicCredentials = values.get("acceptBasicCredentials", True)
		self.acceptQueryScope = values.get("acceptQueryScope", False)
		self.tokenLifetime = values.get("tokenLifetime", 3600)
		self.clients = values.get("clients", {"svc-test@example.com": "example-secret-123"})


class Store:
	"""In-memory Secret Server data, made up."""

	def __init__(self):
		self.ids = itertools.count(100)
		self.lock = threading.Lock()
		self.folders = {1: {"id": 1, "folderName": "Infrastructure", "parentFolderId": -1, "folderPath": "\\Infrastructure"},
			2: {"id": 2, "folderName": "Web Servers", "parentFolderId": 1, "folderPath": "\\Infrastructure\\Web Servers"}}
		self.secrets = {10: {"id": 10, "name": "web01 admin", "folderId": 2, "secretTemplateName": "Windows Account"},
			11: {"id": 11, "name": "db02 service account", "folderId": 1, "secretTemplateName": "Active Directory Account"}}
		self.users = {3: {"id": 3, "userName": "user01", "displayName": "Test User One", "emailAddress": "user1@example.com", "enabled": True, "isApplicationAccount": False},
			4: {"id": 4, "userName": "svc-app", "displayName": "App Account", "emailAddress": "app@example.org", "enabled": True, "isApplicationAccount": True}}
		self.settings = {5: {"id": 5, "configKey": "ExampleSetting", "configValue": "true"}}
		self.clients = {6: {"id": 6, "name": "build01", "clientId": "00000000-0000-0000-0000-000000000006", "enabled": True, "revoked": False}}
		self.syncRuns = 0


def lookupPage(records, query, field):
	text = (query.get("filter.searchText") or [""])[0].lower()
	rows = [{"id": r["id"], "value": r[field]} for r in records.values() if text in str(r[field]).lower()]
	return page(rows, query)


def page(rows, query):
	skip = intParam(query, "skip", 0)
	take = intParam(query, "take", 10)
	return {"records": rows[skip:skip + take], "skip": skip, "take": take, "total": len(rows), "hasNext": skip + take < len(rows)}


def intParam(query, name, default):
	raw = (query.get(name) or [None])[0]
	if raw is None:
		return default
	if not re.fullmatch(r"-?\d{1,9}", raw):
		raise BadRequest("%s must be an integer" % name)
	return max(0, min(int(raw), 1000))


class BadRequest(Exception):
	pass


class Simulator:
	"""Two local servers: the Platform host and the vault host."""

	def __init__(self, options=None):
		self.options = options or Options()
		self.store = Store()
		self.tokens = {}
		self.tokenRequests = []
		self.apiRequests = []
		self.errors = []
		self.lock = threading.Lock()
		self.platform = ThreadingHTTPServer(("127.0.0.1", 0), self.handlerFor("platform"))
		self.vault = ThreadingHTTPServer(("127.0.0.1", 0), self.handlerFor("vault"))
		self.threads = []

	@property
	def platformHost(self):
		return "127.0.0.1:%d" % self.platform.server_address[1]

	@property
	def vaultHost(self):
		return "127.0.0.1:%d" % self.vault.server_address[1]

	def start(self):
		for server in (self.platform, self.vault):
			thread = threading.Thread(target=server.serve_forever, daemon=True)
			thread.start()
			self.threads.append(thread)
		return self

	def stop(self):
		for server in (self.platform, self.vault):
			server.shutdown()
			server.server_close()

	def __enter__(self):
		return self.start()

	def __exit__(self, *exc):
		self.stop()

	def expireAllTokens(self):
		with self.lock:
			for token in self.tokens:
				self.tokens[token] = 0

	def handlerFor(self, role):
		sim = self

		class Handler(BaseHTTPRequestHandler):
			def log_message(self, *args):
				pass

			def do_GET(self):
				sim.dispatch(self, role, "GET")

			def do_POST(self):
				sim.dispatch(self, role, "POST")

			def do_PUT(self):
				sim.dispatch(self, role, "PUT")

			def do_DELETE(self):
				sim.dispatch(self, role, "DELETE")

			def do_PATCH(self):
				sim.dispatch(self, role, "PATCH")

		return Handler

	def dispatch(self, request, role, method):
		try:
			length = int(request.headers.get("Content-Length") or 0)
			if length < 0 or length > MAX_BODY:
				return self.reply(request, 413, {"message": "Request too large"})
			body = request.rfile.read(length) if length else b""
			url = urlsplit(request.path)
			query = parse_qs(url.query, keep_blank_values=True)
			if role == "platform":
				if method == "POST" and url.path == TOKEN_PATH:
					return self.token(request, body, query)
				if method == "GET" and url.path == "/vaultbroker/api/vaults":
					if not self.authorized(request):
						return self.reply(request, 401, AUTH_FAILED)
					return self.reply(request, 200, {"vaults": [{"vaultId": "vault-1", "name": "Default vault", "type": "SecretServer", "isDefault": True, "isActive": True, "connection": {"url": "http://%s/" % self.vaultHost}}]})
				return self.reply(request, 404, {"message": "Not found"})
			if not self.authorized(request):
				return self.reply(request, 401, AUTH_FAILED)
			with self.lock:
				self.apiRequests.append((method, url.path, url.query))
			data = json.loads(body.decode("utf-8")) if body else None
			status, result = self.vaultRoute(method, url.path, query, data)
			return self.reply(request, status, result)
		except BadRequest as error:
			return self.reply(request, 400, {"message": str(error)})
		except (ValueError, UnicodeDecodeError) as error:
			return self.reply(request, 400, {"message": "Bad request: %s" % type(error).__name__})
		except Exception as error:
			# a bug in the simulator answers 500 like a real server would, and is logged
			self.errors.append(repr(error))
			return self.reply(request, 500, {"message": "Simulator error: %s" % type(error).__name__})

	def reply(self, request, status, payload):
		data = json.dumps(payload).encode("utf-8")
		request.send_response(status)
		request.send_header("Content-Type", "application/json")
		request.send_header("Content-Length", str(len(data)))
		request.end_headers()
		request.wfile.write(data)

	def token(self, request, body, query):
		if not (request.headers.get("Content-Type") or "").startswith("application/x-www-form-urlencoded"):
			return self.reply(request, 400, {"error": "invalid_request", "error_description": "form body required"})
		form = parse_qs(body.decode("utf-8"), keep_blank_values=True)
		value = lambda name: (form.get(name) or [None])[0]
		clientId, clientSecret, how = value("client_id"), value("client_secret"), "body"
		header = request.headers.get("Authorization") or ""
		if header.startswith("Basic "):
			try:
				clientId, _, clientSecret = base64.b64decode(header[6:]).decode("utf-8").partition(":")
				how = "basic"
			except (ValueError, UnicodeDecodeError):
				return self.reply(request, 400, {"error": "invalid_request"})
		scope = value("scope")
		if scope is None and self.options.acceptQueryScope:
			scope = (query.get("scope") or [None])[0]
		with self.lock:
			self.tokenRequests.append({"grant_type": value("grant_type"), "scope": scope, "client_id": clientId, "how": how})
		if value("grant_type") != "client_credentials":
			return self.reply(request, 400, {"error": "unsupported_grant_type"})
		if (how == "basic" and not self.options.acceptBasicCredentials) or (how == "body" and not self.options.acceptBodyCredentials):
			return self.reply(request, 401, {"error": "invalid_client"})
		if self.options.requireScope and scope != SCOPE:
			return self.reply(request, 400, {"error": "invalid_scope"})
		if not clientId or self.options.clients.get(clientId) != clientSecret:
			return self.reply(request, 401, {"error": "invalid_client"})
		token = "mock." + secrets.token_urlsafe(24)
		with self.lock:
			self.tokens[token] = time.time() + self.options.tokenLifetime
		return self.reply(request, 200, {"access_token": token, "token_type": "Bearer", "expires_in": self.options.tokenLifetime, "session_expires_in": 43200, "scope": SCOPE})

	def authorized(self, request):
		header = request.headers.get("Authorization") or ""
		if not header.startswith("Bearer "):
			return False
		with self.lock:
			return self.tokens.get(header[7:], 0) > time.time()

	def vaultRoute(self, method, path, query, data):
		store = self.store
		match = lambda pattern: re.fullmatch(pattern, path)
		with store.lock:
			if method == "GET" and path == "/api/v1/folders/lookup":
				return 200, lookupPage(store.folders, query, "folderName")
			if method == "GET" and path == "/api/v1/folders":
				return 200, page(list(store.folders.values()), query)
			if method == "POST" and path == "/api/v1/folders":
				return self.create(store.folders, data, "folderName")
			if method == "GET" and path == "/api/v1/secrets/lookup":
				return 200, lookupPage(store.secrets, query, "name")
			if method == "GET" and path == "/api/v2/secrets":
				return 200, page(list(store.secrets.values()), query)
			if method == "GET" and path == "/api/v1/users":
				return 200, page(list(store.users.values()), query)
			if method == "POST" and path == "/api/v1/users":
				return self.create(store.users, data, "userName")
			if method == "GET" and path == "/api/v1/application-accounts/lookup":
				return 200, lookupPage({k: v for k, v in store.users.items() if v.get("isApplicationAccount")}, query, "userName")
			if method == "GET" and path == "/api/v1/advanced-config-settings":
				return 200, list(store.settings.values())
			if method in ("POST", "PUT") and path == "/api/v1/advanced-config-settings":
				return self.create(store.settings, data, "configKey") if method == "POST" else self.replace(store.settings, data)
			if method == "GET" and path == "/api/v1/sdk-client-accounts":
				return 200, page(list(store.clients.values()), query)
			if method == "POST" and path == "/api/v1/sdk-client-accounts":
				return self.create(store.clients, data, "name")
			if method == "POST" and path in ("/api/v1/active-directory/synchronize", "/api/v1/directory-services/synchronization-now"):
				store.syncRuns += 1
				return 200, True
			if method == "GET" and path == "/api/v1/directory-services/synchronization":
				return 200, {"isRunning": False, "runs": store.syncRuns}
			found = match(r"/api/v1/(folders|users|sdk-client-accounts|advanced-config-settings)/(\d{1,9})(/revoke)?")
			if found:
				table = {"folders": store.folders, "users": store.users, "sdk-client-accounts": store.clients, "advanced-config-settings": store.settings}[found.group(1)]
				itemId = int(found.group(2))
				if itemId not in table:
					return 404, {"message": "Not found"}
				if found.group(3) and method == "POST" and found.group(1) == "sdk-client-accounts":
					table[itemId]["revoked"] = True
					return 200, table[itemId]
				if method == "GET" and not found.group(3):
					return 200, table[itemId]
				if method == "PUT" and not found.group(3):
					return self.replace(table, dict(data or {}, id=itemId))
				if method == "DELETE" and not found.group(3):
					del table[itemId]
					return 200, {"id": itemId, "objectType": found.group(1), "responseCodes": []}
		return 404, {"message": "Not found"}

	def create(self, table, data, required):
		if not isinstance(data, dict) or not data.get(required):
			raise BadRequest("%s is required" % required)
		item = dict(data, id=next(self.store.ids))
		table[item["id"]] = item
		return 200, item

	def replace(self, table, data):
		if not isinstance(data, dict) or data.get("id") not in table:
			return 404, {"message": "Not found"}
		table[data["id"]].update(data)
		return 200, table[data["id"]]


def main():
	sim = Simulator().start()
	clientId, clientSecret = next(iter(sim.options.clients.items()))
	print("Simulated Delinea Platform: http://%s" % sim.platformHost)
	print("Simulated Secret Server vault: http://%s" % sim.vaultHost)
	print("Client ID: %s" % clientId)
	print("Client secret: %s" % clientSecret)
	print("Ctrl+C to stop.")
	try:
		while True:
			time.sleep(1)
	except KeyboardInterrupt:
		sim.stop()
	return 0


if __name__ == "__main__":
	sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
	import crash_log
	sys.exit(crash_log.run("DelineaPlatformApp", main))
