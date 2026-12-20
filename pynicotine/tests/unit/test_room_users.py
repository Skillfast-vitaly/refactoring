import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pynicotine import chatrooms, users
from pynicotine.events import Events
from pynicotine.slskmessages import GetPeerAddress, UserData, UserJoinedRoom, UserStatus


class RoomUsersTest(unittest.TestCase):
    def setUp(self):
        patches = ExitStack()
        self.addCleanup(patches.close)
        self.events = Events()

        for module in (chatrooms, users):
            patches.enter_context(patch.object(module, "events", self.events))
            patches.enter_context(patch.object(module, "log", Mock()))

        self.users = users.Users()
        self.users.login_status = UserStatus.ONLINE
        self.chatrooms = chatrooms.ChatRooms()
        self.send_to_server = Mock()
        self.plugins = Mock()
        test_core = SimpleNamespace(
            users=self.users, pluginhandler=self.plugins,
            send_message_to_server=self.send_to_server
        )

        for module in (chatrooms, users):
            patches.enter_context(patch.object(module, "core", test_core))

        self.room = self.chatrooms.joined_rooms["lobby"] = chatrooms.JoinedRoom("lobby")

    def emit_room_join(self, country="US"):
        update = UserJoinedRoom()
        update.room = "lobby"
        update.userdata = UserData(
            username="peer", status=UserStatus.AWAY, avgspeed=120,
            files=4, dirs=2, country=country
        )
        self.events.emit("user-joined-room", update)
        return update.userdata

    def test_room_event_updates_membership_and_user_profile(self):
        """Проверяет обновление состава и профиля при событии комнаты."""
        self.emit_room_join()

        self.assertIn("peer", self.room.users)
        watched = self.users.watched["peer"]
        self.assertTrue(watched.is_implicit)
        self.assertEqual(watched.contexts, {"chatrooms_lobby"})
        self.assertEqual((watched.upload_speed, watched.files, watched.folders), (120, 4, 2))
        self.assertEqual(self.users.statuses["peer"], UserStatus.AWAY)
        self.plugins.user_join_chatroom_notification.assert_called_once_with("lobby", "peer")

    def test_requests_unknown_address_once_and_keeps_server_country(self):
        """Проверяет единственный запрос неизвестного адреса и сохранение страны."""
        first = self.emit_room_join()
        second = self.emit_room_join()

        self.assertEqual((first.country, second.country), ("US", "US"))
        self.send_to_server.assert_called_once()
        request = self.send_to_server.call_args[0][0]
        self.assertIsInstance(request, GetPeerAddress)
        self.assertEqual(request.user, "peer")

    def test_known_address_and_country_prevent_a_request(self):
        """Проверяет отсутствие лишнего запроса известного адреса."""
        self.users.addresses["peer"] = ("203.0.113.8", 3200)
        self.users.countries["peer"] = "CA"

        user_data = self.emit_room_join()

        self.assertEqual(user_data.country, "CA")
        self.send_to_server.assert_not_called()


if __name__ == "__main__":
    unittest.main()
