import os
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, call, patch

from pynicotine import downloadcompletion
from pynicotine import downloads
from pynicotine.downloadcompletion import DownloadCompletionActions
from pynicotine.downloads import Downloads


class DownloadCompletionTest(TestCase):
    def setUp(self):
        self.notifications = Mock()
        self.settings = SimpleNamespace(sections={
            "notifications": {"notification_popup_file": True, "notification_popup_folder": True},
            "transfers": {"afterfinish": "file-hook", "afterfolder": "folder-hook"}
        })
        self.actions = DownloadCompletionActions(self.settings, SimpleNamespace(notifications=self.notifications))

    def test_file_notification_precedes_command_and_success_log(self):
        """Проверяет уведомление о файле перед командой и записью журнала."""
        observed = Mock()
        observed.attach_mock(self.notifications, "notifications")
        file_path = os.path.join("downloads", "example.flac")

        with patch.object(downloadcompletion, "execute_command", observed.execute), \
                patch.object(downloadcompletion, "log", observed.log):
            self.actions.file_downloaded("alice", file_path)

        self.assertEqual(observed.mock_calls, [
            call.notifications.show_download_notification("example.flac downloaded from alice", title="File Downloaded"),
            call.execute("file-hook", file_path, hidden=True),
            call.log.add("Executed: %s", "file-hook")
        ])

    def test_folder_notification_and_command_use_folder_settings(self):
        """Проверяет применение параметров папки к уведомлению и команде."""
        with patch.object(downloadcompletion, "execute_command") as execute, \
                patch.object(downloadcompletion, "log") as log:
            self.actions.folder_downloaded("alice", "album")

        self.notifications.show_download_notification.assert_called_once_with(
            "album downloaded from alice", title="Folder Downloaded")
        execute.assert_called_once_with("folder-hook", "album", hidden=True)
        log.add.assert_called_once_with("Executed on folder: %s", "folder-hook")

    def test_disabled_popup_and_unset_command_have_no_effects(self):
        """Проверяет отсутствие действий при отключённых настройках."""
        self.settings.sections["notifications"]["notification_popup_file"] = False
        self.settings.sections["transfers"]["afterfinish"] = ""

        with patch.object(downloadcompletion, "execute_command") as execute, \
                patch.object(downloadcompletion, "log") as log:
            self.actions.file_downloaded("alice", "example.flac")

        self.notifications.show_download_notification.assert_not_called()
        execute.assert_not_called()
        log.add.assert_not_called()

    def test_failed_command_preserves_the_error_log(self):
        """Проверяет запись ошибки команды в журнал."""
        failure = OSError("command failure")

        with patch.object(downloadcompletion, "execute_command", side_effect=failure), \
                patch.object(downloadcompletion, "log") as log:
            self.actions.folder_downloaded("alice", "album")

        self.notifications.show_download_notification.assert_called_once_with(
            "album downloaded from alice", title="Folder Downloaded")
        log.add.assert_called_once_with("Executing '%(command)s' failed: %(error)s", {
            "command": "folder-hook",
            "error": failure
        })

    def test_folder_event_precedes_actions_once_no_related_transfer_remains(self):
        """Проверяет событие завершения папки до выполнения действий."""
        observed = Mock()
        transfer_controller = SimpleNamespace(
            get_default_download_folder=lambda _username: "downloads",
            queued_users={"alice": {"file": SimpleNamespace(folder_path="album")}},
            active_users={},
            failed_users={},
            _completion_actions=observed.actions
        )

        with patch.object(downloads, "events", observed.events):
            Downloads._folder_downloaded_actions(transfer_controller, "alice", "downloads")
            Downloads._folder_downloaded_actions(transfer_controller, "alice", "album")
            self.assertEqual(observed.mock_calls, [])
            transfer_controller.queued_users.clear()
            Downloads._folder_downloaded_actions(transfer_controller, "alice", "album")

        self.assertEqual(observed.mock_calls, [
            call.events.emit("folder-download-finished", "album"),
            call.actions.folder_downloaded("alice", "album")
        ])
