import unittest

from helpers import CLIENT_ID, install, mainSpec
from mock_delinea import Options, Simulator
from foundry_sim import FoundryProxySim, SimError


class Clock:
	def __init__(self):
		self.now = 1_000_000.0

	def __call__(self):
		return self.now


class SimulatedInstallTests(unittest.TestCase):
	def setUp(self):
		self.sim = Simulator().start()
		self.proxy = FoundryProxySim(mainSpec(), install(self.sim), scheme="http")

	def tearDown(self):
		self.sim.stop()
		self.assertEqual(self.sim.errors, [])

	def call(self, opId, **request):
		return self.proxy.execute(opId, request)

	def test_token_request_matches_delinea_docs(self):
		self.assertEqual(self.call("FoldersService_Lookup", params={"query": {"take": 1}})["status_code"], 200)
		self.assertEqual(self.sim.tokenRequests, [{"grant_type": "client_credentials", "scope": "xpmheadless", "client_id": CLIENT_ID, "how": "body"}])

	def test_token_is_reused_then_refreshed_after_expiry(self):
		clock = Clock()
		proxy = FoundryProxySim(mainSpec(), install(self.sim), scheme="http", clock=clock)
		proxy.execute("FoldersService_Lookup", {"params": {"query": {"take": 1}}})
		proxy.execute("UsersService_SearchUsers", {"params": {"query": {"take": 1}}})
		self.assertEqual(proxy.tokenFetches, 1)
		clock.now += 3600
		proxy.execute("FoldersService_Lookup", {"params": {"query": {"take": 1}}})
		self.assertEqual(proxy.tokenFetches, 2)

	def test_expired_token_gets_vendor_401(self):
		self.call("FoldersService_Lookup", params={"query": {"take": 1}})
		self.sim.expireAllTokens()
		result = self.call("FoldersService_Lookup", params={"query": {"take": 1}})
		self.assertEqual(result["status_code"], 401)
		self.assertIn("expired token", result["body"]["message"])

	def test_every_workflow_action_runs(self):
		calls = [
			("AdvancedConfigSettingsService_Get", {}),
			("AdvancedConfigSettingsService_Post", {"json": {"configKey": "NewSetting", "configValue": "1"}}),
			("AdvancedConfigSettingsService_Put", {"json": {"id": 5, "configKey": "ExampleSetting", "configValue": "false"}}),
			("AdvancedConfigSettingsService_Delete", {"params": {"path": {"id": 5}}}),
			("UsersService_SearchUsers", {"params": {"query": {"take": 10}}}),
			("UsersService_Get", {"params": {"path": {"id": 3}}}),
			("UsersService_CreateUser", {"json": {"userName": "user02", "displayName": "Test User Two", "password": "Example-Pass-1"}}),
			("UsersService_UpdateUser", {"params": {"path": {"id": 3}}, "json": {"displayName": "Renamed"}}),
			("UsersService_Delete", {"params": {"path": {"id": 4}}}),
			("ApplicationAccountsService_LookupAccount", {"params": {"query": {"take": 5}}}),
			("SdkClientAccountsService_SearchClientAccounts", {"params": {"query": {"take": 5}}}),
			("SdkClientAccountsService_Get", {"params": {"path": {"id": 6}}}),
			("SdkClientAccountsService_CreateClientAccount", {"json": {"name": "web01"}}),
			("SdkClientAccountsService_Revoke", {"params": {"path": {"id": 6}}}),
			("FoldersService_Search", {"params": {"query": {"take": 5}}}),
			("FoldersService_Lookup", {"params": {"query": {"filter.searchText": "web", "take": 5}}}),
			("FoldersService_Get", {"params": {"path": {"id": 1}}}),
			("FoldersService_Create", {"json": {"folderName": "New", "folderTypeId": 1, "parentFolderId": 1}}),
			("FoldersService_Update", {"params": {"path": {"id": 2}}, "json": {"id": 2, "folderName": "Web"}}),
			("FoldersService_Delete", {"params": {"path": {"id": 2}}}),
			("SecretsService_SearchSecretLookup", {"params": {"query": {"filter.searchText": "web01", "take": 5}}}),
			("SecretsService_SearchV2", {"params": {"query": {"take": 5}}}),
			("ActiveDirectoryService_Synchronize", {}),
			("DirectoryServicesService_SynchronizeNow", {}),
			("DirectoryServicesService_GetSynchronizationStatus", {}),
		]
		for opId, request in calls:
			with self.subTest(opId):
				result = self.proxy.execute(opId, request)
				self.assertEqual(result["status_code"], 200, result)
		self.assertEqual(self.proxy.tokenFetches, 1)
		self.assertEqual(self.sim.store.syncRuns, 2)

	def test_lookup_returns_ids_and_names_only(self):
		body = self.call("SecretsService_SearchSecretLookup", params={"query": {"filter.searchText": "db02", "take": 5}})["body"]
		self.assertEqual(body["records"], [{"id": 11, "value": "db02 service account"}])

	def test_request_validated_against_spec_before_sending(self):
		with self.assertRaisesRegex(SimError, "schema validation"):
			self.call("FoldersService_Lookup", params={"query": {"take": "1"}})
		with self.assertRaisesRegex(SimError, "unknown query parameter"):
			self.call("FoldersService_Lookup", params={"query": {"nope": 1}})
		with self.assertRaisesRegex(SimError, "missing required path"):
			self.call("FoldersService_Get", params={})
		self.assertEqual(self.sim.tokenRequests, [])

	def test_install_form_rejects_https_and_missing_values(self):
		with self.assertRaisesRegex(SimError, "without https"):
			FoundryProxySim(mainSpec(), install(self.sim, variables={"vaultHost": "https://x.example.com", "platformHost": "p.example.com"}))
		with self.assertRaisesRegex(SimError, "platformHost is required"):
			FoundryProxySim(mainSpec(), install(self.sim, variables={"vaultHost": "x.example.com"}))
		with self.assertRaisesRegex(SimError, "client ID and secret"):
			FoundryProxySim(mainSpec(), install(self.sim, clientSecret=""))

	def test_wrong_secret_fails_at_token(self):
		proxy = FoundryProxySim(mainSpec(), install(self.sim, clientSecret="wrong"), scheme="http")
		with self.assertRaisesRegex(SimError, "invalid_client"):
			proxy.execute("FoldersService_Lookup", {"params": {"query": {"take": 1}}})


class OpenQuestionTests(unittest.TestCase):
	"""The Phase 0 unknowns, both ways round, so the outcome at work maps to a known code path."""

	def run_case(self, options, **proxyArgs):
		with Simulator(Options(**options)) as sim:
			proxy = FoundryProxySim(mainSpec(), install(sim), scheme="http", **proxyArgs)
			try:
				return proxy.execute("FoldersService_Lookup", {"params": {"query": {"take": 1}}})["status_code"]
			except SimError as error:
				return str(error)

	def test_foundry_omits_scope_and_platform_requires_it(self):
		self.assertIn("invalid_scope", self.run_case({"requireScope": True}, sendScope=False))

	def test_foundry_omits_scope_and_platform_does_not_require_it(self):
		self.assertEqual(self.run_case({"requireScope": False}, sendScope=False), 200)

	def test_foundry_sends_basic_auth(self):
		self.assertEqual(self.run_case({"acceptBasicCredentials": True}, clientAuth="basic"), 200)
		self.assertIn("invalid_client", self.run_case({"acceptBasicCredentials": False}, clientAuth="basic"))

	def test_query_scope_fallback(self):
		import json
		from helpers import ROOT
		spec = json.loads((ROOT / "spec/variants/spike-query-scope.json").read_text(encoding="utf-8"))
		for accepts, expected in ((True, 200), (False, "invalid_scope")):
			with Simulator(Options(acceptQueryScope=accepts)) as sim:
				proxy = FoundryProxySim(spec, install(sim), scheme="http")
				try:
					result = proxy.execute("FoldersService_Lookup", {"params": {"query": {"take": 1}}})["status_code"]
				except SimError as error:
					result = str(error)
				if isinstance(expected, int):
					self.assertEqual(result, expected)
				else:
					self.assertIn(expected, result)


if __name__ == "__main__":
	unittest.main()
