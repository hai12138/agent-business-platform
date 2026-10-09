"""Pure string-boundary checks: no files, network, services or credentials are used."""

import copy
import json
import unittest

from tools.local_acceptance.preflight import (
    MAX_PROFILE_BYTES,
    RESERVED_PORTS,
    validate_profile,
)

PROFILE = {
    "schema_version": 1,
    "environment": "TEST",
    "bind_address": "127.0.0.1",
    "resources": {
        "project": "local_acceptance_manual",
        "platform_database": "local_acceptance_platform",
        "identity_database": "local_acceptance_identity",
        "platform_volume": "local_acceptance_platform_data",
        "identity_volume": "local_acceptance_identity_data",
    },
    "ports": {"web": 19443, "api": 19444, "identity": 19445,
              "platform_database": 55434, "identity_database": 55435},
    "origins": {"web": "https://web.acceptance.invalid:19443",
                "api": "https://api.acceptance.invalid:19444",
                "identity": "https://identity.acceptance.invalid:19445"},
    "issuer": "https://identity.acceptance.invalid:19445/realms/local-acceptance-manual",
    "provider_transport": "synthetic",
    "secret_store": {"mode": "ephemeral_process", "approval": "DEVELOPMENT_APPROVED"},
}


class ProfileTests(unittest.TestCase):
    def assert_invalid(self, profile):
        result = validate_profile(json.dumps(profile))
        self.assertEqual(result["status"], "INVALID_CONFIGURATION")
        self.assertFalse(result["real_calls_allowed"])
        self.assertNotIn("do-not-echo", json.dumps(result))

    def test_prepared_is_not_live_evidence(self):
        result = validate_profile(json.dumps(PROFILE))
        self.assertEqual(result["status"], "PREPARED_WITH_GATES")
        self.assertFalse(result["real_calls_allowed"])
        self.assertIn("NO_REAL_TLS_LOGIN_OR_PROVIDER_EVIDENCE", result["evidence"])
        self.assertEqual(len(result["gates"]), 6)
        self.assertEqual(result["gates"][3]["status"], "DEVELOPMENT_APPROVED; DEPLOYMENT_NOT_VERIFIED")
        self.assertTrue(all(gate["status"].startswith("NOT_") for i, gate in enumerate(result["gates"]) if i != 3))
        self.assertNotIn("READY", json.dumps(result))
        self.assertNotIn("acceptance.invalid", json.dumps(result))

    def test_closed_objects_reject_extra_sensitive_fields(self):
        for target in (None, "resources", "ports", "origins", "secret_store"):
            for field in ("api_key", "token", "password", "value", "certificate", "anything"):
                with self.subTest(target=target, field=field):
                    profile = copy.deepcopy(PROFILE)
                    row = profile if target is None else profile[target]
                    row[field] = "do-not-echo"
                    self.assert_invalid(profile)

    def test_missing_and_wrong_object_shapes(self):
        for field in PROFILE:
            profile = copy.deepcopy(PROFILE)
            del profile[field]
            self.assert_invalid(profile)
        for field in ("resources", "ports", "origins", "secret_store"):
            for value in (None, [], "do-not-echo", True):
                profile = copy.deepcopy(PROFILE)
                profile[field] = value
                self.assert_invalid(profile)
        for value in (None, [], "do-not-echo", True):
            self.assert_invalid(value)

    def test_test_synthetic_development_only(self):
        for field, values in {
            "schema_version": (True, 1.0, 2, "1"),
            "environment": ("PROD", "test", "TEST "),
            "provider_transport": ("real", "http", "synthetic "),
            "bind_address": ("0.0.0.0", "localhost", "192.0.2.1", "::", "127.0.0.1 "),
        }.items():
            for value in values:
                profile = copy.deepcopy(PROFILE)
                profile[field] = value
                self.assert_invalid(profile)
        for field, value in (("mode", "persistent"), ("approval", "APPROVED")):
            profile = copy.deepcopy(PROFILE)
            profile["secret_store"][field] = value
            self.assert_invalid(profile)
        profile = copy.deepcopy(PROFILE)
        profile["bind_address"] = "::1"
        self.assertEqual(validate_profile(json.dumps(profile))["status"], "PREPARED_WITH_GATES")

    def test_resource_isolation(self):
        for value in ("agent-business-platform", "arm64-dev-project", "s1_identity_test",
                      "local_acceptance_", "local_acceptance_A", "local_acceptance_x/../../x",
                      "local_acceptance_" + "x" * 64, None):
            profile = copy.deepcopy(PROFILE)
            profile["resources"]["project"] = value
            self.assert_invalid(profile)
        profile = copy.deepcopy(PROFILE)
        profile["resources"]["platform_volume"] = profile["resources"]["project"]
        self.assert_invalid(profile)

    def test_reserved_invalid_and_duplicate_ports(self):
        for port in (*RESERVED_PORTS, 0, 1023, 65536, True, 19443.0, "19443", None):
            profile = copy.deepcopy(PROFILE)
            profile["ports"]["platform_database"] = port
            self.assert_invalid(profile)
        profile = copy.deepcopy(PROFILE)
        profile["ports"]["platform_database"] = profile["ports"]["web"]
        self.assert_invalid(profile)

    def test_origins_require_exact_https_origin_and_port(self):
        for origin in (
            "http://web.acceptance.invalid:19443", "https://web.acceptance.invalid",
            "https://web.acceptance.invalid:443", "https://web.acceptance.invalid:19443/",
            "https://web.acceptance.invalid:19443/path", "https://web.acceptance.invalid:19443?",
            "https://web.acceptance.invalid:19443#", "https://user@web.acceptance.invalid:19443",
            "https://user:do-not-echo@web.acceptance.invalid:19443",
            "https://web.acceptance.invalid:19443\n", "https://web.acceptance.invalid:19443\\evil",
            "https://web%2eacceptance.invalid:19443", "https://web.acceptance.invalid.:19443",
            "https://web.acceptance.invalid:019443", "https://web.acceptance.invalid:bad",
            "https://web.acceptance.invalid:19443/#fragment", "//web.acceptance.invalid:19443",
            "https://-invalid.example:19443", "https://invalid..example:19443", None,
        ):
            profile = copy.deepcopy(PROFILE)
            profile["origins"]["web"] = origin
            self.assert_invalid(profile)

    def test_issuer_exact_origin_and_strict_dedicated_realm(self):
        for issuer in (
            PROFILE["origins"]["web"] + "/realms/local-acceptance-manual",
            PROFILE["origins"]["identity"] + "/realms/master",
            PROFILE["issuer"] + "/", PROFILE["issuer"] + "?", PROFILE["issuer"] + "#",
            PROFILE["issuer"] + "/other", PROFILE["issuer"] + "%2fother",
            PROFILE["issuer"] + "\n", PROFILE["issuer"].replace("/realms/", "/realm/"),
            PROFILE["issuer"].replace("https://", "https://user:do-not-echo@"), None,
        ):
            profile = copy.deepcopy(PROFILE)
            profile["issuer"] = issuer
            self.assert_invalid(profile)

    def test_json_duplicates_constants_and_malformed_input(self):
        encoded = json.dumps(PROFILE)
        for text in (
            '{"schema_version": 1,' + encoded[1:],
            encoded.replace('"approval": "DEVELOPMENT_APPROVED"', '"approval": "DEVELOPMENT_APPROVED", "approval": "DEVELOPMENT_APPROVED"'),
            encoded.replace('"schema_version": 1', '"schema_version": NaN'),
            encoded.replace('"schema_version": 1', '"schema_version": Infinity'),
            encoded + encoded, "{", "", "[]", "null", "true",
            " " * (MAX_PROFILE_BYTES + 1), "[" * 2000, "\ud800",
        ):
            with self.subTest(text=text[:40]):
                self.assertEqual(validate_profile(text)["status"], "INVALID_CONFIGURATION")


if __name__ == "__main__":
    unittest.main()
