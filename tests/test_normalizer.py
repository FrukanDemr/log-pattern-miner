import unittest

from log_pattern_miner.normalizer import mask_dynamic, normalize_tokens


class NormalizerTests(unittest.TestCase):
    def test_masks_common_dynamic_values_and_keeps_status_code(self):
        raw = (
            "2026-12-26T10:15:00Z nginx client=192.0.2.10 "
            "path=/users/123456 status=404 request_id=abc12345 "
            "mail=person@example.invalid"
        )
        result = mask_dynamic(raw)
        self.assertIn("<TIMESTAMP>", result)
        self.assertIn("client=<IP>", result)
        self.assertIn("/users/<NUM>", result)
        self.assertIn("status=404", result)
        self.assertIn("request_id=<ID>", result)
        self.assertIn("mail=<EMAIL>", result)
        for raw_value in ("192.0.2.10", "123456", "abc12345", "person@example.invalid"):
            self.assertNotIn(raw_value, result)

    def test_masks_apache_timestamp_and_ipv6(self):
        result = mask_dynamic("[26/Dec/2026:10:15:00 +0000] peer=[2001:db8::1] event=ok")
        self.assertIn("<TIMESTAMP>", result)
        self.assertIn("peer=<IP>", result)
        self.assertNotIn("2001:db8::1", result)

    def test_masks_uuid_and_long_hex(self):
        result = mask_dynamic("id=550e8400-e29b-41d4-a716-446655440000 token=abcdef0123456789")
        self.assertIn("<UUID>", result)
        self.assertIn("<HEX_ID>", result)
        self.assertNotIn("550e8400-e29b-41d4-a716-446655440000", result)
        self.assertNotIn("abcdef0123456789", result)

    def test_empty_line_has_stable_token(self):
        self.assertEqual(normalize_tokens("\n"), ["<EMPTY>"])


if __name__ == "__main__":
    unittest.main()
