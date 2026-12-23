import unittest

from poe2price.app import (
    BAR_FULL_DIVINE,
    BAR_MIN_DIVINE,
    _place_scale_labels,
    one_divine_fraction,
    price_bar_fraction,
    stack_bar_value,
)


class BarTests(unittest.TestCase):
    def test_empty_at_floor(self) -> None:
        self.assertEqual(price_bar_fraction(BAR_MIN_DIVINE), 0.0)
        self.assertEqual(price_bar_fraction(0.0), 0.0)

    def test_full_at_cap(self) -> None:
        self.assertEqual(price_bar_fraction(BAR_FULL_DIVINE), 1.0)
        self.assertEqual(price_bar_fraction(5000.0), 1.0)

    def test_mid_price_is_partial(self) -> None:
        fraction = price_bar_fraction(348.0)
        self.assertGreater(fraction, 0.7)
        self.assertLess(fraction, 1.0)

    def test_one_divine_is_visible(self) -> None:
        fraction = price_bar_fraction(1.0)
        self.assertGreater(fraction, 0.3)
        self.assertLess(fraction, 0.7)
        self.assertEqual(fraction, one_divine_fraction())

    def test_exalted_and_chaos_sit_left_of_one_divine(self) -> None:
        exalted = price_bar_fraction(0.003293)
        chaos = price_bar_fraction(0.03623)
        divine = one_divine_fraction()
        self.assertLess(exalted, chaos)
        self.assertLess(chaos, divine)

    def test_stack_value_uses_the_current_stack_count(self) -> None:
        self.assertIsNone(stack_bar_value(1.0, None))
        self.assertIsNone(stack_bar_value(1.0, 1))
        self.assertEqual(stack_bar_value(1.0, 8), 8.0)
        self.assertGreater(price_bar_fraction(8.0), price_bar_fraction(1.0))

    def test_close_labels_do_not_overlap(self) -> None:
        placed = _place_scale_labels(
            [(40, "1 Exalted"), (48, "1 Chaos"), (250, "1 Divine")],
            520,
            lambda text: 8 * len(text),
        )
        centers = [center for center, _text in placed]
        widths = [8 * len(text) for _center, text in placed]
        for index in range(1, len(placed)):
            prev_right = centers[index - 1] + widths[index - 1] // 2
            left = centers[index] - widths[index] // 2
            self.assertGreaterEqual(left, prev_right)


if __name__ == "__main__":
    unittest.main()
