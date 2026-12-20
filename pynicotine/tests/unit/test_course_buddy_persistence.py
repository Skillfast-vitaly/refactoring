"""Compatibility checks for the historical buddy-list configuration rows."""

import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pynicotine import buddies as buddies_module
from pynicotine.buddies import Buddies
from pynicotine.events import Events
from pynicotine.slskmessages import UserStatus


class BuddyPersistenceTest(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(
            sections={"server": {"userlist": []}},
            write_configuration=Mock(),
        )
        self.events = Events()
        for override in (
            patch.object(buddies_module, "config", self.settings),
            patch.object(buddies_module, "events", self.events),
        ):
            override.start()
            self.addCleanup(override.stop)
        self.buddies = Buddies()

    def load_rows(self, rows):
        self.settings.sections["server"]["userlist"] = rows
        self.events.emit("start")

    def saved_rows(self):
        self.buddies.save_buddy_list()
        self.settings.write_configuration.assert_called_once_with()
        return self.settings.sections["server"]["userlist"]

    def test_complete_row_round_trips_in_legacy_order(self):
        """Проверяет запись всех полей в прежнем порядке."""
        row = ["alice", "First note", True, False, True, "07/19/2025 20:10:30", "flag_kz"]
        self.load_rows([row])

        buddy = self.buddies.users["alice"]
        self.assertEqual(buddy.note, "First note")
        self.assertTrue(buddy.notify_status)
        self.assertFalse(buddy.is_prioritized)
        self.assertTrue(buddy.is_trusted)
        self.assertEqual(buddy.last_seen, "07/19/2025 20:10:30")
        self.assertEqual(buddy.country, "flag_kz")
        self.assertEqual(self.saved_rows(), [row])

    def test_truncated_rows_keep_defaults_for_missing_fields(self):
        """Проверяет значения по умолчанию для коротких записей."""
        self.load_rows([["alice"], ["bob", "Keep note", True]])

        self.assertEqual(self.saved_rows(), [
            ["alice", "", False, False, False, "Never seen", ""],
            ["bob", "Keep note", True, False, False, "Never seen", ""],
        ])

    def test_invalid_optional_values_use_defaults_with_strict_boolean_fields(self):
        """Проверяет строгую проверку логических полей контакта."""
        self.load_rows([["alice", 3, 1, "true", None, [], False]])

        self.assertEqual(self.saved_rows(), [
            ["alice", "", False, False, False, "Never seen", ""],
        ])

    def test_invalid_rows_and_later_duplicates_do_not_replace_first_valid_record(self):
        """Проверяет сохранение первой корректной записи при дубликатах."""
        self.load_rows([
            ["alice", "First"],
            None,
            [],
            "string",
            ("tuple", "Record"),
            [5],
            ["alice", "Duplicate"],
            ["bob", "Second"],
        ])

        self.assertEqual(list(self.buddies.users), ["alice", "bob"])
        self.assertEqual(self.saved_rows(), [
            ["alice", "First", False, False, False, "Never seen", ""],
            ["bob", "Second", False, False, False, "Never seen", ""],
        ])

    def test_extra_columns_and_live_status_are_not_written(self):
        """Проверяет исключение дополнительных колонок и текущего статуса."""
        row = ["alice", "", False, True, False, "Never seen", ""]
        self.load_rows([row + ["extra", UserStatus.AWAY]])

        buddy = self.buddies.users["alice"]
        self.assertEqual(buddy.status, UserStatus.OFFLINE)
        buddy.status = UserStatus.ONLINE
        self.assertEqual(self.saved_rows(), [row])
