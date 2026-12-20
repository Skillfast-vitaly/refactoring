# COPYRIGHT (C) 2020-2026 Nicotine+ Contributors
#
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase

from pynicotine.search_filters import parse_result_filters
from pynicotine.shares import FileTypes


class ResultFilterParsingTest(TestCase):
    EMPTY_FIELDS = {
        "filterin": "", "filterout": "", "filtersize": "", "filterbr": "",
        "filtercc": "", "filtertype": "", "filterlength": ""
    }

    def parse(self, free_slot=False, **fields):
        return parse_result_filters(dict(self.EMPTY_FIELDS, **fields), free_slot)

    def test_empty_fields_keep_filter_order(self):
        """Проверяет порядок фильтров при пустом вводе."""
        filters, invalid_fields = self.parse()
        self.assertEqual(list(filters), [
            "filterin", "filterout", "filtersize", "filterbr",
            "filterslot", "filtercc", "filtertype", "filterlength"
        ])
        self.assertEqual(filters["filterin"], (None, ""))
        self.assertEqual(filters["filterlength"], (None, ""))
        self.assertEqual(filters["filterslot"], (False, False))
        self.assertFalse(invalid_fields)

    def test_valid_include_and_exclude_regexes_ignore_case(self):
        """Проверяет сопоставление без учёта регистра."""
        filters, invalid_fields = self.parse(filterin="  song  ", filterout="DEMO")
        self.assertTrue(filters["filterin"][0].search("A SONG"))
        self.assertTrue(filters["filterout"][0].search("demo recording"))
        self.assertEqual(filters["filterin"][1], "song")
        self.assertFalse(invalid_fields)

    def test_invalid_regex_reports_only_its_field(self):
        """Проверяет диагностику ровно одного ошибочного поля."""
        filters, invalid_fields = self.parse(filterin="[", filterout="demo")
        self.assertEqual(filters["filterin"], (None, "["))
        self.assertTrue(filters["filterout"][0].search("DEMO"))
        self.assertEqual(invalid_fields, {"filterin"})

    def test_both_invalid_regexes_are_reported(self):
        """Проверяет диагностику двух ошибочных выражений."""
        filters, invalid_fields = self.parse(filterin="[", filterout="(")
        self.assertEqual(filters["filterout"], (None, "("))
        self.assertEqual(invalid_fields, {"filterin", "filterout"})

    def test_numeric_fields_preserve_spaces_after_operators(self):
        """Проверяет сохранение пробелов после операторов."""
        filters, invalid_fields = self.parse(
            filtersize=" >= 1MiB | <2MiB ", filterbr="128 & <=192", filterlength="> 1:30")
        self.assertEqual(filters["filtersize"], ([">= 1MiB", "<2MiB"], ">= 1MiB | <2MiB"))
        self.assertEqual(filters["filterbr"], (["128", "<=192"], "128 & <=192"))
        self.assertEqual(filters["filterlength"], (["> 1:30"], "> 1:30"))
        self.assertFalse(invalid_fields)

    def test_country_codes_normalize_only_the_parsed_part(self):
        """Проверяет нормализацию разобранного кода страны."""
        filters, _invalid_fields = self.parse(filtercc="se, !us; FR")
        self.assertEqual(filters["filtercc"], (["SE", "!US", "FR"], "se, !us; FR"))

    def test_positive_file_type_category_expands_to_extensions(self):
        """Проверяет раскрытие категории файлов в расширения."""
        filters, _invalid_fields = self.parse(filtertype="AUDIO custom")
        parsed, original = filters["filtertype"]
        self.assertCountEqual(parsed, ["custom", *FileTypes.AUDIO])
        self.assertEqual(original, "AUDIO custom")

    def test_negative_file_type_expands_and_keeps_free_slot(self):
        """Проверяет исключение типа файлов и флаг свободного слота."""
        filters, invalid_fields = self.parse(True, filtertype="!image")
        self.assertCountEqual(filters["filtertype"][0], [f"!{extension}" for extension in FileTypes.IMAGE])
        self.assertEqual(filters["filterslot"], (True, True))
        self.assertFalse(invalid_fields)
