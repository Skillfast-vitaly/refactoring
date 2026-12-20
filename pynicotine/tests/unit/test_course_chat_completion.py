"""Проверки автодополнения Nicotine+ для участка №9 из реестра."""

import unittest
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import Mock, patch

from pynicotine import chatrooms, pluginsystem, privatechat
from pynicotine.core import Core
from pynicotine.events import Events
from pynicotine.slskmessages import RoomList


LOGIN = "alice"
ROOMS = {"lobby", "alex"}
BUDDIES = {"bob", "alex"}
ROOM_COMMAND = "/room-command "
PRIVATE_COMMAND = "/private-command "


def configuration(roomnames, buddies, commands):
    return SimpleNamespace(
        sections={
            "server": {"login": LOGIN},
            "words": {
                "roomnames": roomnames,
                "buddies": buddies,
                "commands": commands,
            },
        },
        data_folder_path="unused-in-this-test",
    )


class ChatCompletionUnitTests(unittest.TestCase):
    def assert_completions(self, roomnames, buddies, commands, expected_names):
        contexts = (
            (chatrooms, chatrooms.ChatRooms, "chatroom", "room-completions", ROOM_COMMAND),
            (
                privatechat,
                privatechat.PrivateChat,
                "private_chat",
                "private-chat-completions",
                PRIVATE_COMMAND,
            ),
        )
        for module, chat_type, interface, event_name, expected_command in contexts:
            with self.subTest(chat=chat_type.__name__):
                mock_events = Mock(spec=Events)
                mock_plugins = Mock(spec=pluginsystem.PluginHandler)
                commands_by_interface = {
                    "chatroom": [ROOM_COMMAND, LOGIN],
                    "private_chat": [PRIVATE_COMMAND, LOGIN],
                }
                mock_plugins.get_command_list.side_effect = commands_by_interface.__getitem__
                test_core = SimpleNamespace(
                    buddies=SimpleNamespace(users=dict.fromkeys(BUDDIES)),
                    chatrooms=SimpleNamespace(server_rooms=ROOMS.copy()),
                    pluginhandler=mock_plugins,
                )
                with ExitStack() as patches:
                    patches.enter_context(patch.object(module, "config", configuration(roomnames, buddies, commands)))
                    patches.enter_context(patch.object(module, "core", test_core))
                    patches.enter_context(patch.object(module, "events", mock_events))

                    chat = chat_type()
                    if chat_type is chatrooms.ChatRooms:
                        chat.server_rooms.update(ROOMS)
                    chat.completions.add("stale suggestion")

                    chat.update_completions()

                expected = expected_names | ({expected_command} if commands else set())
                self.assertEqual(chat.completions, expected)
                if commands:
                    mock_plugins.get_command_list.assert_called_once_with(interface)
                else:
                    mock_plugins.get_command_list.assert_not_called()
                mock_events.emit.assert_called_once_with(event_name, expected)
                _, published = mock_events.emit.call_args[0]
                self.assertIsNot(published, chat.completions)
                chat.completions.add("new suggestion")
                self.assertEqual(published, expected)

    def test_all_sources_disabled(self):
        """Проверяет подсказки при отключённых источниках."""
        self.assert_completions(False, False, False, {LOGIN})

    def test_only_rooms(self):
        """Проверяет подсказки только с комнатами."""
        self.assert_completions(True, False, False, {LOGIN, "lobby", "alex"})

    def test_only_buddies(self):
        """Проверяет подсказки только с контактами."""
        self.assert_completions(False, True, False, {LOGIN, "bob", "alex"})

    def test_only_commands(self):
        """Проверяет подсказки только с командами."""
        self.assert_completions(False, False, True, {LOGIN})

    def test_rooms_and_buddies_share_one_suggestion(self):
        """Проверяет одну подсказку при совпадении имён комнаты и контакта."""
        self.assert_completions(True, True, False, {LOGIN, "lobby", "alex", "bob"})

    def test_rooms_and_commands(self):
        """Проверяет совместную выдачу комнат и команд."""
        self.assert_completions(True, False, True, {LOGIN, "lobby", "alex"})

    def test_buddies_and_commands(self):
        """Проверяет совместную выдачу контактов и команд."""
        self.assert_completions(False, True, True, {LOGIN, "bob", "alex"})

    def test_all_sources_enabled(self):
        """Проверяет подсказки при всех включённых источниках."""
        self.assert_completions(True, True, True, {LOGIN, "lobby", "alex", "bob"})


class ChatCompletionIntegrationTests(unittest.TestCase):
    def test_room_list_event_updates_both_chats_with_their_own_plugin_commands(self):
        """Проверяет обновление обоих чатов с раздельными наборами команд."""
        event_bus = Events()
        test_config = configuration(roomnames=True, buddies=True, commands=True)
        test_core = Core()
        test_core.buddies = SimpleNamespace(users=dict.fromkeys({"bob"}))
        room_updates = []
        private_updates = []

        with ExitStack() as patches:
            for module in (chatrooms, privatechat, pluginsystem):
                patches.enter_context(patch.object(module, "events", event_bus))
                patches.enter_context(patch.object(module, "config", test_config))
                patches.enter_context(patch.object(module, "core", test_core))

            test_core.chatrooms = chatrooms.ChatRooms()
            test_core.privatechat = privatechat.PrivateChat()
            test_core.pluginhandler = pluginsystem.PluginHandler(isolated_mode=True)
            test_core.pluginhandler.commands["chatroom"]["topic"] = {"aliases": ["t"]}
            test_core.pluginhandler.commands["private_chat"]["close"] = None
            event_bus.connect("room-completions", room_updates.append)
            event_bus.connect("private-chat-completions", private_updates.append)

            response = RoomList()
            response.rooms = [("lobby", 5)]
            event_bus.emit("room-list", response)

        self.assertEqual(room_updates, [{LOGIN, "lobby", "bob", "/topic ", "/t "}])
        self.assertEqual(private_updates, [{LOGIN, "lobby", "bob", "/close "}])
        self.assertEqual(test_core.chatrooms.completions, room_updates[0])
        self.assertEqual(test_core.privatechat.completions, private_updates[0])
        test_core.chatrooms.completions.clear()
        self.assertIn("lobby", room_updates[0])
        self.assertIn("lobby", test_core.privatechat.completions)


if __name__ == "__main__":
    unittest.main()
