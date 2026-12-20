import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pynicotine import chatrooms
from pynicotine.events import Events


class PrivateRoomMembershipTest(unittest.TestCase):
    def setUp(self):
        self.events = Events()
        settings = SimpleNamespace(sections={"words": {"roomnames": False}})
        test_core = SimpleNamespace(users=SimpleNamespace(login_username="owner"), pluginhandler=Mock())
        patches = patch.multiple(chatrooms, events=self.events, config=settings, core=test_core, log=Mock())
        patches.start()
        self.addCleanup(patches.stop)
        self.rooms = chatrooms.ChatRooms()
        self.rooms.joined_rooms["room"] = chatrooms.JoinedRoom("room")

    def emit(self, event_name, **fields):
        self.events.emit(event_name, SimpleNamespace(**fields))

    def test_partial_updates_merge_only_present_fields(self):
        """Проверяет обновление только переданных полей состава комнаты."""
        self.emit("join-room", room="room", private=True, owner="owner", operators=["op"], users=[])
        self.emit("private-room-users", room="room", users=["member"])
        self.emit("private-room-operators", room="room", operators=["new-op"])
        room = self.rooms.private_rooms["room"]
        self.assertEqual(room.owner, "owner")
        self.assertEqual(room.members, {"member"})
        self.assertEqual(room.operators, {"op", "new-op"})
        self.assertIn("room", self.rooms.server_rooms)

    def test_empty_and_absent_lists_keep_previous_values(self):
        """Проверяет сохранение состава при пустых и отсутствующих списках."""
        self.emit("join-room", room="room", private=True, owner="owner", operators=["op"], users=[])
        self.emit("private-room-users", room="room", users=["member"])
        self.emit("join-room", room="room", private=True, owner=None, operators=[], users=[])
        self.emit("private-room-users", room="room", users=None)
        self.emit("private-room-operators", room="room", operators=None)
        room = self.rooms.private_rooms["room"]
        self.assertEqual((room.owner, room.members, room.operators), ("owner", {"member"}, {"op"}))

    def test_room_list_preserves_membership_and_initializes_other_private_rooms(self):
        """Проверяет начальное заполнение и сохранение состава комнат."""
        self.emit(
            "room-list", rooms=[("public-room", 2)],
            ownedprivaterooms=[("known-room", 3)], otherprivaterooms=[("another-room", 4)]
        )
        self.assertEqual(self.rooms.server_rooms, {"public-room", "known-room", "another-room"})
        self.assertEqual(self.rooms.private_rooms["known-room"].owner, "owner")
        self.assertIsNone(self.rooms.private_rooms["another-room"].owner)
        self.assertNotIn("public-room", self.rooms.private_rooms)


if __name__ == "__main__":
    unittest.main()
