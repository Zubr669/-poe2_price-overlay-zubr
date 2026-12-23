import unittest

from poe2price.parser import parse_item_text


HEADHUNTER = """Item Class: Belts
Rarity: Unique
Headhunter
Heavy Belt
--------
Requirements:
Level: 50
"""

DIVINE = """Item Class: Stackable Currency
Rarity: Currency
Divine Orb
--------
Stack Size: 4/10
"""

RARE = """Item Class: Gloves
Rarity: Rare
Dragon Vise
Moulded Mitts
--------
Armour: 72
"""


class ParserTests(unittest.TestCase):
    def test_unique(self) -> None:
        item = parse_item_text(HEADHUNTER)
        assert item is not None
        self.assertEqual(item.name, "Headhunter")
        self.assertEqual(item.base_type, "Heavy Belt")
        self.assertEqual(item.rarity, "Unique")

    def test_currency_stack(self) -> None:
        item = parse_item_text(DIVINE)
        assert item is not None
        self.assertEqual(item.name, "Divine Orb")
        self.assertEqual(item.stack_size, 4)
        self.assertEqual(item.stack_max, 10)

    def test_rare(self) -> None:
        item = parse_item_text(RARE)
        assert item is not None
        self.assertEqual(item.name, "Dragon Vise")
        self.assertEqual(item.base_type, "Moulded Mitts")

    def test_rejects_chat(self) -> None:
        self.assertIsNone(parse_item_text("hello there exile"))


if __name__ == "__main__":
    unittest.main()
