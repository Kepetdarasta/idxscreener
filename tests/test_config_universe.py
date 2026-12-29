import unittest

import config


class DefaultUniverseTests(unittest.TestCase):
    def test_default_universe_is_the_full_verified_ordinary_share_snapshot(self):
        self.assertEqual(len(config.DEFAULT_UNIVERSE), 945)
        self.assertEqual(len(set(config.DEFAULT_UNIVERSE)), 945)
        self.assertEqual(config.DEFAULT_UNIVERSE, sorted(config.DEFAULT_UNIVERSE))
        self.assertIn("ANDA", config.DEFAULT_UNIVERSE)
        self.assertIn("AALI", config.DEFAULT_UNIVERSE)
        self.assertIn("BWPT", config.DEFAULT_UNIVERSE)
        self.assertNotEqual(config.DEFAULT_UNIVERSE, config.LQ45)


if __name__ == "__main__":
    unittest.main()
