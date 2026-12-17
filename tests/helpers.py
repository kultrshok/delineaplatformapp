# Shared test setup: paths and imports for the tools and mocks. Tests never touch the network beyond 127.0.0.1.
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "mock"))

SPEC_PATH = ROOT / "app" / "api-integrations" / "Delinea_Secret_Server.json"
CLIENT_ID = "svc-test@example.com"
CLIENT_SECRET = "example-secret-123"
_spec = None


def mainSpec():
	global _spec
	if _spec is None:
		_spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
	return _spec


def install(sim, **extra):
	values = {"variables": {"vaultHost": sim.vaultHost, "platformHost": sim.platformHost}, "clientId": CLIENT_ID, "clientSecret": CLIENT_SECRET}
	values.update(extra)
	return values
