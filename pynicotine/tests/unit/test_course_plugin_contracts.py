from unittest import TestCase
from unittest.mock import Mock, patch

from pynicotine.plugins import auto_user_browse
from pynicotine.plugins import leech_detector
from pynicotine.pluginsystem import BasePlugin
from pynicotine.slskmessages import UserStatus


class PluginContractTest(TestCase):

    def setUp(self):
        self.browse = auto_user_browse.Plugin()
        self.browse.settings["users"] = ["alice"]
        self.detector = leech_detector.Plugin()
        self.detector.probed_users = {"alice": "pending_leecher"}
        self.detector.settings["message"] = ""
        self.detector.log = Mock()

    def test_status_keyword(self):
        """Базовый класс и плагин принимают одинаковые имена аргументов."""
        params = {"user": "alice", "status": UserStatus.ONLINE, "privileged": True}
        BasePlugin().user_status_notification(**params)
        with patch.object(auto_user_browse.events.__class__, "schedule") as schedule:
            self.browse.user_status_notification(**params)
            schedule.assert_called_once_with(delay=30, callback=self.browse.browse_user, callback_args=("alice",))

    def test_status_positional(self):
        """Повторный статус не создаёт второй таймер."""
        with patch.object(auto_user_browse.events.__class__, "schedule") as schedule:
            self.browse.user_status_notification("alice", UserStatus.ONLINE, False)
            self.browse.user_status_notification("alice", UserStatus.ONLINE, True)
            schedule.assert_called_once()

    def test_status_offline(self):
        """Отключение снимает отметку пользователя и не создаёт таймер."""
        self.browse.processed_users.add("alice")
        with patch.object(auto_user_browse.events.__class__, "schedule") as schedule:
            self.browse.user_status_notification(user="alice", status=UserStatus.OFFLINE, privileged=False)
            self.assertNotIn("alice", self.browse.processed_users)
            schedule.assert_not_called()

    def test_status_unlisted(self):
        """Пользователь вне списка не вызывает просмотр папок."""
        with patch.object(auto_user_browse.events.__class__, "schedule") as schedule:
            self.browse.user_status_notification("bob", UserStatus.ONLINE, False)
            schedule.assert_not_called()

    def test_upload_keyword(self):
        """Оба обработчика принимают именованные пути к файлу."""
        params = {"user": "alice", "virtual_path": "Music", "real_path": "local"}
        BasePlugin().upload_finished_notification(**params)
        self.detector.upload_finished_notification(**params)
        self.assertEqual(self.detector.probed_users["alice"], "processed_leecher")
        self.detector.log.assert_called_once()

    def test_upload_positional(self):
        """При обычном вызове по позиции пользователь обрабатывается один раз."""
        self.detector.upload_finished_notification("alice", "Music", "local")
        self.detector.upload_finished_notification("alice", "Music", "local")
        self.detector.log.assert_called_once()

    def test_upload_unknown(self):
        """Незнакомый пользователь не получает отметку."""
        self.detector.upload_finished_notification("bob", "Music", "local")
        self.assertNotIn("bob", self.detector.probed_users)
        self.detector.log.assert_not_called()

    def test_upload_legacy(self):
        """Прежний сокращённый вызов без путей по-прежнему допустим."""
        self.detector.upload_finished_notification("alice")
        self.detector.log.assert_called_once()
