import unittest

from poe2price.search import suggest


ROWS = [
    {"name": "Headhunter", "baseType": "Heavy Belt", "variant": None, "category": "UniqueAccessories"},
    {"name": "Divine Orb", "baseType": "Divine Orb", "variant": None, "category": "Currency"},
    {"name": "Chaos Orb", "baseType": "Chaos Orb", "variant": None, "category": "Currency"},
    {"name": "Astramentis", "baseType": "Stellar Amulet", "variant": None, "category": "UniqueAccessories"},
]


class SearchTests(unittest.TestCase):
    def test_partial_case_insensitive(self) -> None:
        hints, note = suggest("head", ROWS)
        self.assertEqual(note, "Name match")
        self.assertEqual(hints[0]["name"], "Headhunter")

    def test_tokens_ignore_case(self) -> None:
        hints, _note = suggest("DIVINE orb", ROWS)
        self.assertEqual([row["name"] for row in hints], ["Divine Orb"])

    def test_regex(self) -> None:
        hints, note = suggest("head.*belt", ROWS)
        self.assertEqual(note, "Regex match")
        self.assertEqual(hints[0]["name"], "Headhunter")

    def test_slash_regex(self) -> None:
        hints, note = suggest("/^chaos/", ROWS)
        self.assertEqual(note, "Regex match")
        self.assertEqual(hints[0]["name"], "Chaos Orb")

    def test_invalid_regex_falls_back(self) -> None:
        hints, note = suggest("head(", ROWS)
        self.assertIn("not valid", note)
        self.assertEqual(hints, [])


if __name__ == "__main__":
    unittest.main()
