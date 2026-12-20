# COPYRIGHT (C) 2020-2026 Nicotine+ Contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase

from pynicotine.search_filters import matches_numeric_filter
from pynicotine.search_filters import parse_result_filters


class NumericResultFilterTest(TestCase):
    def test_bitrate_without_operator_is_a_lower_bound(self):
        """Проверяет нижнюю границу битрейта без оператора."""
        self.assertTrue(matches_numeric_filter(["128"], 128))
        self.assertFalse(matches_numeric_filter(["128"], 127))

    def test_both_inequalities_must_hold(self):
        """Проверяет одновременное выполнение двух неравенств."""
        conditions = [">=90", "<91"]
        self.assertTrue(matches_numeric_filter(conditions, 90))
        self.assertFalse(matches_numeric_filter(conditions, 91))

    def test_duration_accepts_minutes_and_seconds(self):
        """Проверяет длительность в минутах и секундах."""
        self.assertTrue(matches_numeric_filter(["=1:30"], 90))
        self.assertFalse(matches_numeric_filter(["=1:30"], 91))

    def test_duration_accepts_hours(self):
        """Проверяет длительность с часами."""
        self.assertTrue(matches_numeric_filter(["=1:00:30"], 3630))

    def test_invalid_conditions_are_skipped(self):
        """Проверяет пропуск ошибочных условий."""
        self.assertTrue(matches_numeric_filter(["a:30", "invalid", ">=90"], 90))
        self.assertFalse(matches_numeric_filter(["invalid"], 90))
        self.assertFalse(matches_numeric_filter(["=1watts"], 90, file_size=True))

    def test_zero_matches_exact_equality(self):
        """Проверяет точное совпадение нуля."""
        self.assertTrue(matches_numeric_filter(["=0"], 0))
        self.assertFalse(matches_numeric_filter([">=0"], 0))

    def test_small_size_tolerance_includes_the_boundary(self):
        """Проверяет включение границы допуска малого размера."""
        upper_bound = 1024 ** 2 + 1024 ** 2 // 8
        self.assertTrue(matches_numeric_filter(["=1MiB"], upper_bound, file_size=True))
        self.assertFalse(matches_numeric_filter(["=1MiB"], upper_bound + 1, file_size=True))

    def test_size_tolerance_changes_at_one_hundred_mebibytes(self):
        """Проверяет смену допуска на границе 100 МиБ."""
        upper_bound = 101 * 1024 ** 2
        self.assertTrue(matches_numeric_filter(["=100MiB"], upper_bound, file_size=True))
        self.assertFalse(matches_numeric_filter(["=100MiB"], upper_bound + 1, file_size=True))

    def test_exact_comparison_preserves_early_return(self):
        """Проверяет ранний возврат при точном сравнении."""
        self.assertTrue(matches_numeric_filter([">100", "=90"], 90))
        self.assertFalse(matches_numeric_filter(["!=90", "=90"], 90))

    def test_parsed_duration_filters_use_the_same_comparison(self):
        """Проверяет сравнение длительности после разбора."""
        filters, errors = parse_result_filters({
            "filterin": "", "filterout": "", "filtersize": "", "filterbr": "",
            "filtercc": "", "filtertype": "", "filterlength": ">= 1:30 & <1:31"
        }, False)
        conditions, original = filters["filterlength"]
        self.assertEqual(original, ">= 1:30 & <1:31")
        self.assertFalse(errors)
        self.assertTrue(matches_numeric_filter(conditions, 90))
        self.assertFalse(matches_numeric_filter(conditions, 91))
