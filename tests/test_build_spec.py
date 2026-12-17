import copy
import json
import unittest

from helpers import ROOT, mainSpec
import build_spec


class BuildSpecTests(unittest.TestCase):
	def test_committed_spec_is_current(self):
		self.assertEqual(build_spec.render(build_spec.build("main")), (ROOT / "app/api-integrations/Delinea_Secret_Server.json").read_text(encoding="utf-8"))

	def test_server_is_vault_variable_without_scheme_or_default(self):
		server = mainSpec()["servers"][0]
		self.assertEqual(server["url"], "{vaultHost}/api")
		self.assertEqual(set(server["variables"]), {"vaultHost", "platformHost"})
		for var in server["variables"].values():
			self.assertNotIn("default", var)
			self.assertNotIn("enum", var)

	def test_oauth2_client_credentials_through_platform(self):
		spec = mainSpec()
		scheme = spec["components"]["securitySchemes"]["delineaPlatform"]
		self.assertEqual(list(spec["components"]["securitySchemes"]), ["delineaPlatform"])
		flow = scheme["flows"]["clientCredentials"]
		self.assertEqual(flow["tokenUrl"], "{platformHost}/identity/api/oauth2/token/xpmplatform")
		self.assertIn("xpmheadless", flow["scopes"])
		self.assertEqual(spec["security"], [{"delineaPlatform": ["xpmheadless"]}])
		self.assertEqual(list(scheme["flows"]), ["clientCredentials"])

	def test_every_action_is_exposed_once_with_nested_config(self):
		actions = json.loads((ROOT / "spec/actions.json").read_text(encoding="utf-8"))["actions"]
		exposed = {}
		for item in mainSpec()["paths"].values():
			for op in item.values():
				if isinstance(op, dict) and "x-cs-operation-config" in op:
					config = op["x-cs-operation-config"]
					self.assertNotIn("expose_to_workflow", config)
					self.assertTrue(config["workflow"]["expose_to_workflow"])
					self.assertFalse(config["workflow"]["system"])
					exposed[op["operationId"]] = config["workflow"]["name"]
		self.assertEqual(exposed, {a["operationId"]: a["name"] for a in actions})
		self.assertEqual(len(exposed), 25)

	def test_no_operation_security_overrides_and_no_duplicate_params(self):
		build_spec.check(mainSpec(), json.loads((ROOT / "spec/actions.json").read_text(encoding="utf-8"))["actions"])

	def test_vendor_operations_kept(self):
		count = sum(1 for _ in build_spec.operations(mainSpec()))
		self.assertEqual(count, 1037)

	def test_manifest_description_limit(self):
		manifest = (ROOT / "app/manifest.yml").read_text(encoding="utf-8")
		line = [l for l in manifest.splitlines() if "description: Secret Server via" in l][0]
		self.assertLessEqual(len(line.split("description: ", 1)[1]), 50)

	def test_check_rejects_broken_specs(self):
		actions = json.loads((ROOT / "spec/actions.json").read_text(encoding="utf-8"))["actions"]
		broken = copy.deepcopy(mainSpec())
		broken["servers"][0]["url"] = "https://{vaultHost}/api"
		with self.assertRaises(build_spec.BuildError):
			build_spec.check(broken, actions)
		broken = copy.deepcopy(mainSpec())
		broken["servers"][0]["variables"]["vaultHost"]["default"] = "x"
		with self.assertRaises(build_spec.BuildError):
			build_spec.check(broken, actions)
		broken = copy.deepcopy(mainSpec())
		broken["paths"]["/v1/folders/lookup"]["get"]["security"] = []
		with self.assertRaises(build_spec.BuildError):
			build_spec.check(broken, actions)

	def test_spike_variants(self):
		for name in ("main", "https-token", "query-scope"):
			spec = json.loads((ROOT / "spec/variants" / ("spike-%s.json" % name)).read_text(encoding="utf-8"))
			ops = {op["operationId"] for item in spec["paths"].values() for op in item.values() if isinstance(op, dict) and "operationId" in op}
			self.assertEqual(ops, set(build_spec.SPIKE_OPERATIONS))
			for ref in build_spec.refsIn(spec["paths"], set()) | build_spec.refsIn(spec["components"], set()):
				self.assertIn(ref[1], spec["components"][ref[0]], ref)
		query = json.loads((ROOT / "spec/variants/spike-query-scope.json").read_text(encoding="utf-8"))
		self.assertTrue(query["components"]["securitySchemes"]["delineaPlatform"]["flows"]["clientCredentials"]["tokenUrl"].endswith("?scope=xpmheadless"))

	def test_fixed_platform_host_is_validated(self):
		with self.assertRaises(build_spec.BuildError):
			build_spec.tokenUrl("fixed-platform", "evil.example.com/x?")
		self.assertEqual(build_spec.tokenUrl("fixed-platform", "example.delinea.app"), "https://example.delinea.app/identity/api/oauth2/token/xpmplatform")


if __name__ == "__main__":
	unittest.main()
