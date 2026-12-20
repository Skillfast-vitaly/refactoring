"""Nicotine+ 3.3.11 regression tests for buddy settings."""

import os
import unittest
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from pynicotine import buddies as buddies_module
from pynicotine import logfacility
from pynicotine.buddies import Buddies, Buddy
from pynicotine.config import Config
from pynicotine.events import Events


USERNAME = "alice"
UNKNOWN_USERNAME = "charlie"
BUDDY_ROWS = (
    (USERNAME, "Old note", False, False, False, "Never seen", "flag_ru"),
    ("bob", "Keep this note", True, True, True, "Never seen", "flag_gb"),
)
CONFIG_MODULE = import_module("pynicotine.config")


def existing_buddy_rows():
    return [list(row) for row in BUDDY_ROWS]


def buddy_fields(buddy):
    return {name: getattr(buddy, name) for name in Buddy.__slots__}


class BuddySettingsUnitTest(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(
            sections={"server": {"userlist": existing_buddy_rows()}},
            write_configuration=Mock(),
        )
        self.events = Mock(spec=Events)
        config_patch = patch.object(buddies_module, "config", self.settings)
        events_patch = patch.object(buddies_module, "events", self.events)
        for override in (config_patch, events_patch):
            override.start()
            self.addCleanup(override.stop)

        self.buddies = Buddies()
        self.buddies._start()
        self.before = {
            username: buddy_fields(buddy)
            for username, buddy in self.buddies.users.items()
        }

    def apply_to_existing(self, setter, field, value, event, saved_index):
        getattr(self.buddies, setter)(USERNAME, value)

        expected = {**self.before[USERNAME], field: value}
        self.assertEqual(buddy_fields(self.buddies.users[USERNAME]), expected)
        self.assertEqual(buddy_fields(self.buddies.users["bob"]), self.before["bob"])
        expected_rows = existing_buddy_rows()
        expected_rows[0][saved_index] = value
        self.assertEqual(self.settings.sections["server"]["userlist"], expected_rows)
        self.settings.write_configuration.assert_called_once_with()
        self.events.emit.assert_called_once_with(event, USERNAME, value)

    def apply_to_missing(self, setter, value):
        getattr(self.buddies, setter)(UNKNOWN_USERNAME, value)

        self.assertEqual(
            {name: buddy_fields(buddy) for name, buddy in self.buddies.users.items()},
            self.before,
        )
        self.assertEqual(self.settings.sections["server"]["userlist"], existing_buddy_rows())
        self.settings.write_configuration.assert_not_called()
        self.events.emit.assert_not_called()

    def test_set_note_for_existing_buddy(self):
        """Проверяет изменение заметки известного контакта."""
        self.apply_to_existing("set_buddy_note", "note", "New note", "buddy-note", 1)

    def test_set_note_for_missing_buddy(self):
        """Проверяет пропуск заметки для неизвестного контакта."""
        self.apply_to_missing("set_buddy_note", "New note")

    def test_enable_notifications_for_existing_buddy(self):
        """Проверяет включение уведомлений для известного контакта."""
        self.apply_to_existing("set_buddy_notify", "notify_status", True, "buddy-notify", 2)

    def test_enable_notifications_for_missing_buddy(self):
        """Проверяет пропуск уведомлений для неизвестного контакта."""
        self.apply_to_missing("set_buddy_notify", True)

    def test_set_priority_for_existing_buddy(self):
        """Проверяет изменение приоритета известного контакта."""
        self.apply_to_existing("set_buddy_prioritized", "is_prioritized", True, "buddy-prioritized", 3)

    def test_set_priority_for_missing_buddy(self):
        """Проверяет пропуск приоритета для неизвестного контакта."""
        self.apply_to_missing("set_buddy_prioritized", True)

    def test_set_trust_for_existing_buddy(self):
        """Проверяет изменение доверия к известному контакту."""
        self.apply_to_existing("set_buddy_trusted", "is_trusted", True, "buddy-trusted", 4)

    def test_set_trust_for_missing_buddy(self):
        """Проверяет пропуск доверия для неизвестного контакта."""
        self.apply_to_missing("set_buddy_trusted", True)


class BuddySettingsIntegrationTest(unittest.TestCase):
    def setUp(self):
        temp_directory = TemporaryDirectory(prefix="nicotine-buddy-test-")
        self.addCleanup(temp_directory.cleanup)
        self.config_path = Path(temp_directory.name) / "config"

        for override in (patch.dict(os.environ), patch.object(logfacility, "log", Mock())):
            override.start()
            self.addCleanup(override.stop)

        self.events = Events()
        self.settings = self.load_settings(self.events)
        self.settings.sections["server"]["userlist"] = existing_buddy_rows()
        self.settings.write_configuration()
        self.buddies = self.start_buddies(self.settings, self.events)
        for name, value in (("config", self.settings), ("events", self.events)):
            override = patch.object(buddies_module, name, value)
            override.start()
            self.addCleanup(override.stop)

    def load_settings(self, event_bus):
        settings = Config()
        settings.set_config_file(str(self.config_path))
        settings.set_data_folder(str(self.config_path.parent))
        with patch.object(CONFIG_MODULE, "events", event_bus):
            settings.load_config()
        return settings

    @staticmethod
    def start_buddies(settings, event_bus):
        with patch.object(buddies_module, "config", settings), patch.object(buddies_module, "events", event_bus):
            buddies = Buddies()
            event_bus.emit("start")
        return buddies

    def test_settings_survive_reloading_and_emit_matching_events(self):
        """Проверяет повторное чтение настроек и соответствующие события."""
        callback = Mock()
        for event_name in ("buddy-note", "buddy-notify", "buddy-prioritized", "buddy-trusted"):
            self.events.connect(event_name, callback)

        changes = (
            ("set_buddy_note", "Заметка о контакте"),
            ("set_buddy_notify", True),
            ("set_buddy_prioritized", True),
            ("set_buddy_trusted", True),
        )
        for setter, value in changes:
            getattr(self.buddies, setter)(USERNAME, value)

        self.assertEqual(callback.call_args_list, [call(USERNAME, value) for _, value in changes])
        new_event_bus = Events()
        restored = self.start_buddies(self.load_settings(new_event_bus), new_event_bus)
        alice = restored.users[USERNAME]
        self.assertEqual(alice.note, "Заметка о контакте")
        self.assertTrue(alice.notify_status)
        self.assertTrue(alice.is_prioritized)
        self.assertTrue(alice.is_trusted)
        self.assertEqual(buddy_fields(restored.users["bob"]), buddy_fields(self.buddies.users["bob"]))

    def test_notification_sees_the_saved_note(self):
        """Проверяет доступность сохранённой заметки в момент уведомления."""
        observations = []

        def read_note_from_disk(username, notified_note):
            new_bus = Events()
            restored = self.start_buddies(self.load_settings(new_bus), new_bus)
            observations.append((username, notified_note, restored.users[username].note))

        self.events.connect("buddy-note", read_note_from_disk)
        self.buddies.set_buddy_note(USERNAME, "Saved before notification")

        self.assertEqual(observations, [(USERNAME, "Saved before notification", "Saved before notification")])

    def test_unknown_buddy_leaves_file_and_notifications_unchanged(self):
        """Проверяет сохранность файла и отсутствие лишнего события."""
        before = self.config_path.read_bytes()
        notify = Mock()
        self.events.connect("buddy-note", notify)

        self.buddies.set_buddy_note(UNKNOWN_USERNAME, "Ignored note")

        self.assertEqual(self.config_path.read_bytes(), before)
        self.assertNotIn(UNKNOWN_USERNAME, self.buddies.users)
        notify.assert_not_called()


if __name__ == "__main__":
    unittest.main()
