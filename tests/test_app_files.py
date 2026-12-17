import json
import re
import unittest

from helpers import ROOT, mainSpec

APP = ROOT / "app"


def manifestPaths():
	text = (APP / "manifest.yml").read_text(encoding="utf-8")
	return re.findall(r"^\s+(?:path|entrypoint): (\S+)", text, re.M)


class AppFileTests(unittest.TestCase):
	def test_manifest_paths_exist(self):
		for path in manifestPaths():
			# the docs entrypoint is relative to the docs folder
			self.assertTrue((APP / path).exists() or (APP / "app_docs" / path).exists(), path)

	def test_manifest_lists_every_workflow(self):
		listed = set(re.findall(r"path: (workflows/\S+)", (APP / "manifest.yml").read_text(encoding="utf-8")))
		self.assertEqual(listed, {"workflows/" + p.name for p in (APP / "workflows").glob("*.yml")})

	def test_workflows_call_exposed_operations_with_matching_data_paths(self):
		exposed = {}
		for item in mainSpec()["paths"].values():
			for op in item.values():
				if isinstance(op, dict) and "x-cs-operation-config" in op:
					exposed[op["operationId"]] = op["x-cs-operation-config"]["workflow"]["name"]
		for path in (APP / "workflows").glob("*.yml"):
			text = path.read_text(encoding="utf-8")
			with self.subTest(path.name):
				self.assertIn("provision_on_install: true", text)
				calls = dict(re.findall(r"^    (\w+):\n        id: api_integrations\.Delinea Secret Server\.(\w+)", text, re.M))
				self.assertTrue(calls)
				for key, opId in calls.items():
					self.assertIn(opId, exposed)
					expected = "%s.API_Integration.Custom_Delinea_Secret_Server.%s.body" % (key, exposed[opId].replace(" ", "_"))
					self.assertIn(expected, text)
				self.assertNotIn("$action_name", text)

	def test_ui_page_loads_nothing_from_other_servers(self):
		src = APP / "ui/pages/delinea-console/src"
		for name in ("index.html", "app.js", "view.js", "styles.css"):
			text = (src / name).read_text(encoding="utf-8")
			self.assertIsNone(re.search(r"(src|href)=\"https?://", text), name)
			self.assertNotIn("innerHTML", text, name)
			self.assertNotIn("@import", text, name)

	def test_repo_text_rules(self):
		checked = 0
		for path in ROOT.rglob("*"):
			if not path.is_file() or any(part in ("node_modules", ".git", "vendor", "logs", "__pycache__", "local") for part in path.parts):
				continue
			if path.suffix not in (".md", ".py", ".js", ".mjs", ".html", ".css", ".yml", ".json", ".cmd", ".example", ".txt") or path.stat().st_size > 2_000_000:
				continue
			text = path.read_text(encoding="utf-8", errors="replace")
			checked += 1
			with self.subTest(str(path.relative_to(ROOT))):
				self.assertNotIn(chr(0x2014), text)
				self.assertNotIn("Co-Authored" + "-By", text)
				# no absolute drive paths (machine details) in the repo
				self.assertIsNone(re.search(r"\b[A-Za-z]:\\[A-Za-z]", text))
		self.assertGreater(checked, 10)

	def test_env_example_has_no_values(self):
		for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
			if line and not line.startswith("#"):
				key, _, value = line.partition("=")
				self.assertIn(value, ("", "example.delinea.app", "example.secretservercloud.com"), key)


if __name__ == "__main__":
	unittest.main()
