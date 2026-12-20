from unittest import TestCase
from unittest.mock import patch

from pynicotine.userbrowse import BrowsedUser
from pynicotine.userbrowse import UserBrowse


class BrowseDownloadRequestTest(TestCase):
    def setUp(self):
        self.browsed_user = BrowsedUser("alice")
        self.browser = UserBrowse.__new__(UserBrowse)
        self.browser.users = {"alice": self.browsed_user}

    def set_file_count(self, num_files):
        self.browsed_user.public_folders["Music\\Live"] = [
            (1, "Track {:04}.mp3".format(index), 200, "mp3", {})
            for index in range(num_files)
        ]

    @patch("pynicotine.userbrowse.events")
    @patch("pynicotine.userbrowse.core")
    def test_limit_downloads_without_confirmation(self, core, events):
        """Проверяет загрузку ровно на пороге подтверждения."""
        self.set_file_count(1000)
        core.downloads.get_folder_destination.return_value = "Local/Live"

        self.browser.download_folder("alice", "Music", download_folder_path="Local", recurse=True)

        events.emit.assert_not_called()
        self.assertEqual(core.downloads.enqueue_download.call_count, 1000)
        core.downloads.get_folder_destination.assert_called_once_with(
            "alice", "Music\\Live", root_folder_path="Music", download_folder_path="Local"
        )

    @patch("pynicotine.userbrowse.events")
    @patch("pynicotine.userbrowse.core")
    def test_above_limit_resumes_once_with_original_arguments(self, core, events):
        """Проверяет однократное продолжение после подтверждения."""
        self.set_file_count(1001)
        core.downloads.get_folder_destination.return_value = "Local/Live"

        self.browser.download_folder("alice", "Music", download_folder_path="Local", recurse=True)

        events.emit.assert_called_once()
        event_name, username, folder_path, count, callback, args = events.emit.call_args[0]
        self.assertEqual((event_name, username, folder_path, count), ("download-large-folder", "alice", "Music", 1001))
        self.assertEqual(args, ("alice", "Music", "Local", True, False))
        core.downloads.enqueue_download.assert_not_called()

        callback(*args)

        events.emit.assert_called_once()
        self.assertEqual(core.downloads.enqueue_download.call_count, 1001)
        core.downloads.enqueue_download.assert_any_call(
            "alice", "Music\\Live\\Track 0000.mp3", folder_path="Local/Live", size=200, file_attributes={}
        )
