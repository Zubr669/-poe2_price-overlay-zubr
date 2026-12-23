import unittest

from poe2price.hover import (
    is_poe2_title,
    normalize_shortcut,
    shortcut_is_safe,
)


class HoverTests(unittest.TestCase):
    def test_default_f10_is_safe(self) -> None:
        self.assertTrue(shortcut_is_safe("F10"))
        self.assertEqual(normalize_shortcut("f10"), "F10")

    def test_reserved_bare_keys_are_rejected(self) -> None:
        self.assertFalse(shortcut_is_safe("F8"))
        self.assertFalse(shortcut_is_safe("F9"))
        self.assertTrue(shortcut_is_safe("Ctrl+F8"))

    def test_poe2_title(self) -> None:
        self.assertTrue(is_poe2_title("Path of Exile 2"))
        self.assertFalse(is_poe2_title("PoE2 Prices"))


if __name__ == "__main__":
    unittest.main()
