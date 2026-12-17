import tempfile
import unittest
from pathlib import Path

from helpers import CLIENT_ID, CLIENT_SECRET
from mock_delinea import Options, Simulator
import phase0_check


def writeEnv(folder, sim, **overrides):
	values = {"DELINEA_PLATFORM_HOST": sim.platformHost, "DELINEA_CLIENT_ID": CLIENT_ID, "DELINEA_CLIENT_SECRET": CLIENT_SECRET}
	values.update(overrides)
	path = Path(folder) / ".env"
	path.write_text("# test\n" + "\n".join("%s=%s" % kv for kv in values.items()) + "\n", encoding="utf-8")
	return path


class Phase0Tests(unittest.TestCase):
	def runCheck(self, options=None, **env):
		with Simulator(Options(**(options or {}))) as sim, tempfile.TemporaryDirectory() as folder:
			path = writeEnv(folder, sim, **env)
			code = phase0_check.main(["--env", str(path), "--out", folder, "--scheme", "http", "--no-proxy"])
			reports = list(Path(folder).glob("phase0-report-*.md"))
			text = reports[0].read_text(encoding="utf-8") if reports else ""
			return code, text, sim

	def row(self, text, name):
		return next(line for line in text.splitlines() if line.startswith("| " + name))

	def test_happy_path_against_simulator(self):
		code, text, sim = self.runCheck()
		self.assertEqual(code, 0)
		self.assertIn("| PASS |", self.row(text, "Token: scope and credentials"))
		self.assertIn("| PASS |", self.row(text, "Vault broker"))
		for label, _, _ in phase0_check.READ_CHECKS:
			self.assertIn("| PASS |", self.row(text, "Vault: " + label))
		self.assertIn("accepted", self.row(text, "Token: credentials as HTTP Basic"))
		self.assertIn("invalid_scope", self.row(text, "Token: no scope"))

	def test_report_never_holds_secret_token_or_hosts(self):
		code, text, sim = self.runCheck()
		for secret in (CLIENT_SECRET, CLIENT_ID, sim.platformHost, sim.vaultHost, "mock."):
			self.assertNotIn(secret, text)

	def test_answers_open_questions_both_ways(self):
		_, text, _ = self.runCheck({"requireScope": False, "acceptBasicCredentials": False, "acceptQueryScope": True})
		self.assertIn("accepted", self.row(text, "Token: no scope"))
		self.assertIn("invalid_client", self.row(text, "Token: credentials as HTTP Basic"))
		self.assertIn("accepted", self.row(text, "Token: scope only in URL query"))

	def test_bad_secret_fails_cleanly(self):
		code, text, _ = self.runCheck(DELINEA_CLIENT_SECRET="wrong")
		self.assertEqual(code, 2)
		self.assertIn("| FAIL |", self.row(text, "Token: scope and credentials"))

	def test_env_validation(self):
		with tempfile.TemporaryDirectory() as folder:
			path = Path(folder) / ".env"
			path.write_text("DELINEA_PLATFORM_HOST=evil.example.com/x?y\nDELINEA_CLIENT_ID=a\nDELINEA_CLIENT_SECRET=b\n", encoding="utf-8")
			with self.assertRaises(phase0_check.CheckError):
				phase0_check.readEnv(path)
			path.write_text("DELINEA_PLATFORM_HOST=https://example.delinea.app/\nDELINEA_CLIENT_ID=a\nDELINEA_CLIENT_SECRET=b\n", encoding="utf-8")
			self.assertEqual(phase0_check.readEnv(path)["DELINEA_PLATFORM_HOST"], "example.delinea.app")
			path.write_text("DELINEA_CLIENT_ID=a\n", encoding="utf-8")
			with self.assertRaises(phase0_check.CheckError):
				phase0_check.readEnv(path)
			self.assertEqual(phase0_check.main(["--env", str(Path(folder) / "missing.env"), "--out", folder]), 1)

	def test_unreachable_host_is_reported_not_crashed(self):
		with tempfile.TemporaryDirectory() as folder, Simulator() as sim:
			path = writeEnv(folder, sim, DELINEA_PLATFORM_HOST="127.0.0.1:9")
			code = phase0_check.main(["--env", str(path), "--out", folder, "--scheme", "http", "--no-proxy"])
			self.assertEqual(code, 2)


if __name__ == "__main__":
	unittest.main()
