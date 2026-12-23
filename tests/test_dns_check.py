#!/usr/bin/env python3
"""Offline unit tests for DNS A/AAAA validation scenarios."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "lib"))
import dns_check  # noqa: E402


class TestDnsValidation(unittest.TestCase):
    EXPECTED = "192.0.2.113"
    DOMAIN = "panel.example.com"

    def test_no_aaaa_passes(self):
        r = dns_check.evaluate(self.DOMAIN, [self.EXPECTED], [], self.EXPECTED)
        self.assertTrue(r["ok"], r["reason"])

    def test_ipv4_mapped_only_passes(self):
        r = dns_check.evaluate(self.DOMAIN, [self.EXPECTED], ["::ffff:192.0.2.113"], self.EXPECTED)
        self.assertTrue(r["ok"], r["reason"])
        self.assertEqual(r["genuine_ipv6"], [])

    def test_genuine_ipv6_fails_with_address(self):
        r = dns_check.evaluate(self.DOMAIN, [self.EXPECTED], ["2001:db8::1"], self.EXPECTED)
        self.assertFalse(r["ok"])
        self.assertIn("2001:db8::1", r["reason"])
        self.assertNotIn("point AAAA", r["reason"])

    def test_mapped_and_genuine_fails(self):
        r = dns_check.evaluate(self.DOMAIN, [self.EXPECTED],
                               ["::ffff:192.0.2.113", "2001:db8::dead"], self.EXPECTED)
        self.assertFalse(r["ok"])
        self.assertIn("2001:db8::dead", r["reason"])
        self.assertNotIn("::ffff", r["reason"])

    def test_no_dns_answer_is_not_aaaa_conflict(self):
        r = dns_check.evaluate(self.DOMAIN, [], [], self.EXPECTED)
        self.assertFalse(r["ok"])
        self.assertIn("No A record", r["reason"])
        self.assertNotIn("AAAA", r["reason"])

    def test_all_ipv4_addresses_checked(self):
        r = dns_check.evaluate(self.DOMAIN, [self.EXPECTED, "203.0.113.9"], [], self.EXPECTED)
        self.assertFalse(r["ok"])
        self.assertIn("203.0.113.9", r["reason"])

    def test_matching_local_ipv6_allowed(self):
        r = dns_check.evaluate(self.DOMAIN, [self.EXPECTED], ["2001:db8::7"],
                               self.EXPECTED, ["2001:db8::7"])
        self.assertTrue(r["ok"], r["reason"])

    def test_genuine_ipv6_filters_invalid_and_multiple(self):
        got = dns_check.genuine_ipv6(
            ["::ffff:1.2.3.4", "2001:db8::1", "not-an-ip", "fe80::1", "2606:4700::1111"])
        self.assertEqual(got, ["2001:db8::1", "fe80::1", "2606:4700::1111"])

    def test_resolve_returns_list_on_dns_error(self):
        self.assertEqual(dns_check.resolve("nonexistent.invalid.test", 28), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
