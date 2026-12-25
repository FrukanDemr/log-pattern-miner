import unittest

from log_pattern_miner.miner import TemplateMiner


class TemplateMinerTests(unittest.TestCase):
    def test_dynamic_fields_reuse_one_template(self):
        miner = TemplateMiner()
        first = miner.parse(
            "2026-12-26T10:15:00Z nginx client=192.0.2.10 path=/orders/123456 "
            "status=200 request_id=abc12345 response_ms=12"
        )
        second = miner.parse(
            "2026-12-26T10:15:01Z nginx client=192.0.2.11 path=/orders/987654 "
            "status=200 request_id=def67890 response_ms=11"
        )
        self.assertEqual(first.template_id, second.template_id)
        self.assertEqual(second.count, 2)
        self.assertNotIn("192.0.2.", second.template)
        self.assertNotIn("123456", second.template)
        self.assertEqual(miner.summary()["lines"], 2)
        self.assertEqual(miner.summary()["templates"], 1)

    def test_mismatching_token_generalizes_to_wildcard(self):
        miner = TemplateMiner()
        miner.parse("WARN disk queue full")
        event = miner.parse("WARN memory queue full")
        self.assertEqual(event.template, "WARN <*> queue full")
        self.assertEqual(event.count, 2)

    def test_unrelated_prefixes_stay_separate(self):
        miner = TemplateMiner()
        first = miner.parse("WARN disk queue full")
        second = miner.parse("INFO user login accepted")
        self.assertNotEqual(first.template_id, second.template_id)
        self.assertEqual(len(miner.templates), 2)

    def test_frequency_and_entropy_components_are_bounded(self):
        miner = TemplateMiner(window_size=4)
        first = miner.parse("A event one")
        duplicate = miner.parse("A event one")
        another_template = miner.parse("B event two")
        mixed_context = miner.parse("A event one")
        self.assertTrue(first.anomaly)
        self.assertGreater(first.anomaly_score, duplicate.anomaly_score)
        self.assertFalse(duplicate.anomaly)
        self.assertEqual(another_template.entropy_score, 0.0)
        self.assertGreater(mixed_context.entropy_score, 0.0)
        for event in (first, duplicate, another_template, mixed_context):
            self.assertGreaterEqual(event.anomaly_score, 0.0)
            self.assertLessEqual(event.anomaly_score, 1.0)

    def test_raw_input_lines_are_not_retained(self):
        miner = TemplateMiner()
        miner.parse("secret-looking-line")
        self.assertFalse(hasattr(miner, "lines"))

    def test_invalid_configuration_is_rejected(self):
        with self.assertRaises(ValueError):
            TemplateMiner(similarity_threshold=1.1)
        with self.assertRaises(ValueError):
            TemplateMiner(anomaly_threshold=-0.1)
        with self.assertRaises(ValueError):
            TemplateMiner(window_size=0)


if __name__ == "__main__":
    unittest.main()
