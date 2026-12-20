from builtins import open as open_file
from contextlib import ExitStack
from io import DEFAULT_BUFFER_SIZE
from os import fsdecode
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from pynicotine import logfacility


class LoggerFileTests(TestCase):
    def setUp(self):
        patches = ExitStack()
        self.addCleanup(patches.close)
        self.folder = Path(patches.enter_context(TemporaryDirectory()))
        self.logging = {"log_timestamp": "", "debug_file_output": False}
        patches.enter_context(patch.object(logfacility, "config", SimpleNamespace(sections={"logging": self.logging})))
        self.events = patches.enter_context(patch.object(logfacility, "events", Mock()))
        self.logger = logfacility.Logger()
        self.close_on_quit = self.events.connect.call_args[0][1]
        self.addCleanup(self.close_on_quit)

    def test_reads_recent_lines_and_can_delete_closed_log(self):
        """Проверяет чтение последних строк и удаление закрытого журнала."""
        self.logger.write_log_file(str(self.folder), "room", "First")
        self.logger.write_log_file(str(self.folder), "room", "Вторая")

        self.assertEqual(self.logger.read_log(str(self.folder), "room", 1), ["Вторая".encode()])
        self.logger.delete_log(str(self.folder), "room")
        self.assertFalse((self.folder / "room.log").exists())

    def test_missing_log_does_not_create_directory_or_file(self):
        """Проверяет отсутствие создания файла при чтении."""
        missing_folder = self.folder / "missing"

        self.assertIsNone(self.logger.read_log(str(missing_folder), "room", 3))

        self.assertFalse(missing_folder.exists())

    def test_reads_recent_lines_across_the_read_buffer_boundary(self):
        """Проверяет чтение строк через границу буфера."""
        long_line = "a" * (DEFAULT_BUFFER_SIZE + 1)
        self.logger.write_log_file(str(self.folder), "room", "First")
        self.logger.write_log_file(str(self.folder), "room", long_line)
        self.logger.write_log_file(str(self.folder), "room", "Last")

        self.assertEqual(self.logger.read_log(str(self.folder), "room", 2), [long_line.encode(), b"Last"])
        self.events.emit.assert_not_called()

    def test_open_log_uses_existing_public_callback_behavior(self):
        """Проверяет обратный вызов при открытии журнала."""
        with patch.object(logfacility, "open_file_path") as open_path:
            self.logger.open_log(str(self.folder / "nested"), "room")

        self.assertTrue((self.folder / "nested").is_dir())
        open_path.assert_called_once_with(str(self.folder / "nested" / "room.log"), create_file=True)

    def test_inactive_files_close_at_ten_seconds(self):
        """Проверяет закрытие после десяти секунд простоя."""
        schedule = self.events.schedule.call_args[1]
        self.assertEqual((schedule["delay"], schedule["repeat"]), (10, True))
        handles = {}

        def capture_file(path, *args, **kwargs):
            handle = open_file(path, *args, **kwargs)
            handles[Path(fsdecode(path)).stem] = handle
            return handle

        with patch.object(logfacility.time, "monotonic", return_value=100) as clock:
            with patch.object(logfacility, "open", side_effect=capture_file, create=True):
                self.logger.write_log_file(str(self.folder), "stale", "Old line")
                clock.return_value = 105
                self.logger.write_log_file(str(self.folder), "current", "New line")
            clock.return_value = 109.9
            schedule["callback"]()
            self.assertFalse(handles["stale"].closed)

            clock.return_value = 110
            schedule["callback"]()

        self.assertTrue(handles["stale"].closed)
        self.assertFalse(handles["current"].closed)
        self.close_on_quit()
        self.assertTrue(handles["current"].closed)

    def test_write_preserves_timestamp_and_newline_format(self):
        """Проверяет формат отметки времени и переноса строки."""
        self.logging["log_timestamp"] = "%Y-%m-%d"
        with patch.object(logfacility.time, "localtime", return_value=(2026, 12, 4, 10, 0, 0, 4, 338, -1)) as localtime:
            self.logger.write_log_file(str(self.folder), "room", "A message", timestamp=123)

        localtime.assert_called_once_with(123)
        self.assertEqual(self.logger.read_log(str(self.folder), "room", 1), [b"2026-12-04 A message"])

    def test_debug_file_error_does_not_trigger_a_recursive_write(self):
        """Проверяет защиту от рекурсивной записи ошибки журнала."""
        blocked_path = self.folder / "blocked"
        blocked_path.write_text("already a file", encoding="utf-8")
        self.logger.debug_folder_path = str(blocked_path)
        self.logging["debug_file_output"] = True

        self.logger.write_log_file(str(blocked_path), "debug", "message")

        self.events.invoke_main_thread.assert_not_called()
        self.events.emit.assert_called_once()
        self.assertEqual(self.events.emit.call_args[0][0], "log-message")
        self.assertIn("debug.log", self.events.emit.call_args[0][2])

    def test_other_file_error_reports_once_and_schedules_debug_write(self):
        """Проверяет один отчёт об ошибке и отложенную запись."""
        blocked_path = self.folder / "blocked"
        blocked_path.write_text("already a file", encoding="utf-8")
        self.logger.debug_folder_path = str(self.folder / "debug")
        self.logging["debug_file_output"] = True

        self.logger.write_log_file(str(blocked_path), "room", "message")

        self.events.invoke_main_thread.assert_called_once()
        self.assertEqual(self.events.invoke_main_thread.call_args[0][0], self.logger.write_log_file)
        self.assertEqual(self.events.invoke_main_thread.call_args[1]["folder_path"], self.logger.debug_folder_path)
        self.events.emit.assert_called_once()
        self.assertIn("room.log", self.events.emit.call_args[0][2])
