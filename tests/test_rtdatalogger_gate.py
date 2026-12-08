"""RTDataLogger safety gate (SPEC 8.4, 2.7 constraint 4): every rule fails closed, TEST host only."""
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from config import AmolConfig
from rtdatalogger_gate import NOT_CONFIGURED, METOCEANRT_CLIENT_ID, allowed_test_hosts, evaluate_gate

TEST_URL = "https://api-test.example.invalid"
AMOL = AmolConfig(test_mode=0, logging_mode=5, met_ocean_version="4.0.0.0", location_id=900,
                  location_name="TEST", location_short_name="TEST", web_svc_url=TEST_URL)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.dict(os.environ, {"METRTGEN2_RTDL_TEST_HOST": "api-test.example.invalid"}))
        self.tmp = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.dll = self.tmp / "dll"
        self.dll.mkdir()
        (self.dll / "RTDataLogger4.dll").write_bytes(b"")
        (self.dll / "host.config").write_text("<configuration/>")
        self.logs = self.tmp / "logs" / "not" / "yet"  # nearest existing parent is self.tmp

    def gate(self, opt_in=True, amol=AMOL, client_id=METOCEANRT_CLIENT_ID, dll=None, logs=None):
        return evaluate_gate(opt_in, amol, client_id, dll or self.dll, logs or self.logs)

    def assertBlocked(self, result, fragment):
        self.assertFalse(result.passed)
        self.assertTrue(any(fragment in r for r in result.reasons), result.reasons)

    def test_test_config_passes(self):
        result = self.gate()
        self.assertEqual((result.passed, result.reasons), (True, []))
        self.assertEqual(allowed_test_hosts(), frozenset({"api-test.example.invalid"}))
        self.assertTrue(self.gate(amol=replace(AMOL, web_svc_url=TEST_URL + ":443/")).passed)
        self.assertTrue(self.gate(amol=replace(AMOL, web_svc_url="HTTPS://API-Test.Example.invalid")).passed)

    def test_host_not_configured_blocks(self):
        missing = self.tmp / "none.ini"
        with mock.patch.dict(os.environ), mock.patch("rtdatalogger_gate.LOCAL_INI", missing):
            os.environ.pop("METRTGEN2_RTDL_TEST_HOST")
            self.assertEqual(allowed_test_hosts(), frozenset())
            self.assertBlocked(self.gate(), NOT_CONFIGURED)

    def test_host_read_from_local_ini_and_env_overrides(self):
        ini = self.tmp / "local.ini"
        ini.write_text("[RTDataLogger]\nAllowedTestHost = File-Host.example.invalid\n")
        with mock.patch.dict(os.environ), mock.patch("rtdatalogger_gate.LOCAL_INI", ini):
            os.environ.pop("METRTGEN2_RTDL_TEST_HOST")
            self.assertEqual(allowed_test_hosts(), frozenset({"file-host.example.invalid"}))
            os.environ["METRTGEN2_RTDL_TEST_HOST"] = "env-host.example.invalid"
            self.assertEqual(allowed_test_hosts(), frozenset({"env-host.example.invalid"}))
            self.assertBlocked(self.gate(), "is not the TEST host")  # AMOL url uses api-test host

    def test_malformed_local_ini_blocks_without_raising(self):
        ini = self.tmp / "local.ini"
        for text in ("garbage without header\n", "[RTDataLogger]\nAllowedTestHost = a%b.invalid\n",
                     "[RTDataLogger]\nAllowedTestHost = a\nAllowedTestHost = b\n"):
            ini.write_text(text)
            with self.subTest(text=text), mock.patch.dict(os.environ), mock.patch("rtdatalogger_gate.LOCAL_INI", ini):
                os.environ.pop("METRTGEN2_RTDL_TEST_HOST")
                self.assertBlocked(self.gate(), NOT_CONFIGURED)

    def test_env_host_uppercase_normalised(self):
        with mock.patch.dict(os.environ, {"METRTGEN2_RTDL_TEST_HOST": "API-Test.Example.INVALID"}):
            self.assertEqual(allowed_test_hosts(), frozenset({"api-test.example.invalid"}))

    def test_invalid_or_empty_host_blocks(self):
        for value in ("", "  ", "https://x.invalid", "a.invalid/x", "a b.invalid", "a@b.invalid", "h:443", ".bad"):
            with self.subTest(value=value), mock.patch.dict(os.environ, {"METRTGEN2_RTDL_TEST_HOST": value}):
                self.assertEqual(allowed_test_hosts(), frozenset())
                self.assertBlocked(self.gate(), NOT_CONFIGURED)

    def test_opt_in_and_amol_required(self):
        self.assertBlocked(self.gate(opt_in=False), "Enabled")
        self.assertBlocked(self.gate(amol=None), "[AMOL]")

    def test_url_rules_fail_closed(self):
        bad = {
            "https://meto-api-prod.invalid": "TEST host",  # PROD-like
            "https://api-test.example.invalid.evil.com": "TEST host",
            "https://evil.com/api-test.example.invalid": "TEST host",
            "https://user:pw@api-test.example.invalid": "user info",
            "https://evil.com@api-test.example.invalid": "user info",
            "https://api-test.example.invalid:8443": "port",
            "https://api-test.example.invalid:abc": "port",
            "https://api-test.example.invalid/x": "path",
            "https://api-test.example.invalid/?a=1": "query",
            "https://api-test.example.invalid#f": "query",
            "http://api-test.example.invalid": "https",
            "https://api-test.example.invalid.": "TEST host",
            "https://api-test.example.invalid\t": "whitespace",
            "": "https",
            "https://[abc": "not a valid URL",
            "https://api-test.example.invalid]": "not a valid URL",
            "https://evil.com\u2100@x": "not a valid URL",
        }
        for url, fragment in bad.items():
            with self.subTest(url=url):
                self.assertBlocked(self.gate(amol=replace(AMOL, web_svc_url=url)), fragment)

    def test_test_mode_must_be_zero(self):
        for mode in (1, 2):
            with self.subTest(mode=mode):
                self.assertBlocked(self.gate(amol=replace(AMOL, test_mode=mode)), "TestMode")

    def test_version_location_and_client(self):
        for version in ("3.9.9.9", "4.0", "x"):
            with self.subTest(version=version):
                self.assertBlocked(self.gate(amol=replace(AMOL, met_ocean_version=version)), "MetOceanVersion")
        self.assertBlocked(self.gate(amol=replace(AMOL, location_id=0)), "LocationID")
        self.assertBlocked(self.gate(client_id="00000000-0000-0000-0000-000000000000"), "client")

    def test_dll_files_required(self):
        (self.dll / "host.config").unlink()
        self.assertBlocked(self.gate(), "host.config")
        (self.dll / "RTDataLogger4.dll").unlink()
        self.assertBlocked(self.gate(), "RTDataLogger4.dll")

    def test_logging_dir_must_be_writable_directory(self):
        afile = self.tmp / "afile"
        afile.write_text("")
        self.assertBlocked(self.gate(logs=afile / "sub"), "LoggingDir")
        locked = self.tmp / "locked"
        locked.mkdir(mode=0o500)
        self.addCleanup(locked.chmod, 0o700)
        if os.access(locked, os.W_OK):
            self.skipTest("running as a user that ignores permissions")
        self.assertBlocked(self.gate(logs=locked / "logs"), "LoggingDir")

    def test_all_failures_reported(self):
        result = self.gate(opt_in=False, amol=replace(AMOL, test_mode=1, location_id=0), client_id="x")
        self.assertGreaterEqual(len(result.reasons), 4)


if __name__ == "__main__":
    unittest.main()
