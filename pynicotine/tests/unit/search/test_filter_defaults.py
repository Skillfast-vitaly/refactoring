# COPYRIGHT (C) 2026 Nicotine+ Contributors
#
# GNU GENERAL PUBLIC LICENSE
#    Version 3, 29 June 2007
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import os

from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from pynicotine import logfacility
from pynicotine.config import Config
from pynicotine.search_filter_defaults import DefaultSearchFilters


LEGACY_FILTERS = ["include", "exclude", ">20MiB", ">=192", 1, "GB", "audio"]
CURRENT_FILTERS = ["include", "exclude", ">20MiB", ">=192", True, "GB", "audio", ">=1:30"]


class DefaultSearchFiltersTest(TestCase):

    def test_reads_named_values_from_legacy_list(self):
        """Проверяет разбор полей старого списка по именам."""
        filters = DefaultSearchFilters.from_config_values(LEGACY_FILTERS)
        self.assertEqual(filters.include, "include")
        self.assertEqual(filters.exclude, "exclude")
        self.assertEqual(filters.file_size, ">20MiB")
        self.assertEqual(filters.bitrate, ">=192")
        self.assertIs(filters.free_slot, True)
        self.assertEqual(filters.country, "GB")
        self.assertEqual(filters.file_type, "audio")
        self.assertIsNone(filters.length)

    def test_round_trips_legacy_list_without_appending_missing_duration(self):
        """Проверяет преобразование старого флага в bool без добавления поля длительности."""
        values = DefaultSearchFilters.from_config_values(LEGACY_FILTERS).to_config_values()
        self.assertEqual(values, LEGACY_FILTERS)
        self.assertIs(values[4], True)

    def test_round_trips_complete_filter_list(self):
        """Проверяет обратимость полной записи фильтров."""
        self.assertEqual(DefaultSearchFilters.from_config_values(CURRENT_FILTERS).to_config_values(), CURRENT_FILTERS)

    def test_preserves_an_explicit_empty_duration(self):
        """Проверяет сохранение явно пустой длительности."""
        values = CURRENT_FILTERS[:-1] + [""]
        self.assertEqual(DefaultSearchFilters.from_config_values(values).to_config_values(), values)

    def test_ignores_unknown_future_positions(self):
        """Проверяет пропуск незнакомых дополнительных полей."""
        filters = DefaultSearchFilters.from_config_values(CURRENT_FILTERS + ["future field"])
        self.assertEqual(filters.to_config_values(), CURRENT_FILTERS)

    def test_preserves_missing_fields_for_preferences(self):
        """Проверяет пустые позиции в настройках."""
        for values in ([], None):
            with self.subTest(values=values):
                filters = DefaultSearchFilters.from_config_values(values)
                self.assertEqual(tuple(filters), (None,) * 8)

    def test_populates_defaults_for_search_tabs(self):
        """Проверяет исходные фильтры вкладки поиска."""
        filters = DefaultSearchFilters.from_config_values(LEGACY_FILTERS)
        self.assertEqual(filters.to_result_filters(), {
            "filterin": (None, "include"),
            "filterout": (None, "exclude"),
            "filtersize": (None, ">20MiB"),
            "filterbr": (None, ">=192"),
            "filterslot": (False, True),
            "filtercc": (None, "GB"),
            "filtertype": (None, "audio"),
            "filterlength": (None, "")
        })

    def test_converts_legacy_numeric_text_and_slot_flag(self):
        """Проверяет преобразование числового значения и флага слота."""
        filters = DefaultSearchFilters.from_config_values(["", "", 0, 192, 0])
        self.assertEqual(filters.file_size, "0")
        self.assertEqual(filters.bitrate, "192")
        self.assertIs(filters.free_slot, False)

    def test_config_persists_both_legacy_and_current_lists(self):
        """Проверяет запись обоих форматов фильтров в конфигурацию."""
        with TemporaryDirectory() as folder, patch.dict(os.environ), patch.object(logfacility, "log"):
            path = os.path.join(folder, "config")
            for values in (LEGACY_FILTERS, CURRENT_FILTERS):
                with self.subTest(values=values):
                    writer = Config()
                    writer.set_data_folder(folder)
                    writer.set_config_file(path)
                    writer.load_config()
                    filters = DefaultSearchFilters.from_config_values(values)
                    writer.sections["searches"]["defilter"] = filters.to_config_values()
                    writer.write_configuration()

                    reader = Config()
                    reader.set_data_folder(folder)
                    reader.set_config_file(path)
                    reader.load_config()
                    saved_values = reader.sections["searches"]["defilter"]
                    self.assertIsInstance(saved_values, list)
                    self.assertEqual(saved_values, filters.to_config_values())
                    self.assertEqual(DefaultSearchFilters.from_config_values(saved_values), filters)
