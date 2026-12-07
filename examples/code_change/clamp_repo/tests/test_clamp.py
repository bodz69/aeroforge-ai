from unittest import TestCase

from clamp import clamp


class ClampTests(TestCase):
    def test_below_lower_bound(self):
        self.assertEqual(clamp(-1, 0, 10), 0)

    def test_inside_range(self):
        self.assertEqual(clamp(5, 0, 10), 5)

    def test_above_upper_bound(self):
        self.assertEqual(clamp(11, 0, 10), 10)

    def test_at_lower_bound(self):
        self.assertEqual(clamp(0, 0, 10), 0)

    def test_at_upper_bound(self):
        self.assertEqual(clamp(10, 0, 10), 10)

    def test_inverted_bounds(self):
        with self.assertRaises(ValueError):
            clamp(5, 10, 0)
