# COPYRIGHT (C) 2026 Nicotine+ Contributors
#
# GNU GENERAL PUBLIC LICENSE
#    Version 3, 29 June 2007

from unittest import TestCase
from unittest.mock import patch

from pynicotine.search import Search
from pynicotine.slskmessages import FileSearch
from pynicotine.slskmessages import RoomSearch
from pynicotine.slskmessages import UserSearch
from pynicotine.slskmessages import WishlistSearch


class SearchModeTests(TestCase):

    def setUp(self):
        self.fake_core = self._patch("pynicotine.search.core")
        self.fake_config = self._patch("pynicotine.search.config")
        self.events = self._patch("pynicotine.search.events")
        self.fake_core.users.login_username = "my_user"
        self.fake_core.buddies.users = ["first", "second"]
        self.fake_config.defaults = {"server": {"autojoin": ["default-room"]}}
        self.fake_config.sections = {"searches": {"enable_history": False}}
        self.plugins = self.fake_core.pluginhandler
        self.search = Search()

    def _patch(self, target):
        patcher = patch(target)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def _sent_messages(self):
        return [args[0][0] for args in self.fake_core.send_message_to_server.call_args_list]

    def test_global_search_passes_trimmed_term_to_plugin(self):
        """Проверяет обрезку пробелов до вызова расширения."""
        self.plugins.outgoing_global_search_event.return_value = ("rewritten",)
        self.search.do_search("  original  ", "global", switch_page=False)

        self.plugins.outgoing_global_search_event.assert_called_once_with("original")
        request = self.search.searches[self.search.token]
        self.events.emit.assert_called_once_with("add-search", request.token, request, False)
        message, = self._sent_messages()
        self.assertIsInstance(message, FileSearch)
        self.assertEqual((message.token, message.searchterm), (request.token, "rewritten"))

    def test_room_defaults_and_plugin_return_values_are_preserved(self):
        """Проверяет комнату по умолчанию и ответ расширения."""
        self.plugins.outgoing_room_search_event.return_value = ("changed room", "updated")
        self.search.do_search("original", "rooms")

        self.plugins.outgoing_room_search_event.assert_called_once_with("default-room", "original")
        message, = self._sent_messages()
        self.assertIsInstance(message, RoomSearch)
        self.assertEqual((message.room, message.searchterm), ("changed room", "updated"))

    def test_buddy_search_targets_each_buddy(self):
        """Проверяет адресацию поиска каждому контакту."""
        self.plugins.outgoing_buddy_search_event.return_value = None
        self.search.do_search("album", "buddies")

        self.plugins.outgoing_buddy_search_event.assert_called_once_with("album")
        messages = self._sent_messages()
        self.assertTrue(all(isinstance(message, UserSearch) for message in messages))
        self.assertEqual([message.search_username for message in messages], ["first", "second"])
        self.assertEqual([message.searchterm for message in messages], ["album", "album"])

    def test_user_search_defaults_to_local_name_and_keeps_own_token(self):
        """Проверяет имя по умолчанию и токен поиска пользователя."""
        self.plugins.outgoing_user_search_event.return_value = None
        self.search.do_search("album", "user")

        self.plugins.outgoing_user_search_event.assert_called_once_with(["my_user"], "album")
        message, = self._sent_messages()
        self.assertEqual((message.search_username, message.searchterm), ("my_user", "album"))
        self.assertIn(message.token, self.search._own_tokens)

    def test_wishlist_uses_its_own_plugin_and_scheduled_sender(self):
        """Проверяет выбор обработчика и отправку запроса списка желаний."""
        self.plugins.outgoing_wishlist_search_event.return_value = ("rewritten",)
        self.search.do_wishlist_search(5, "  original  ")

        self.plugins.outgoing_wishlist_search_event.assert_called_once_with("original")
        message, = self._sent_messages()
        self.assertIsInstance(message, WishlistSearch)
        self.assertEqual((message.token, message.searchterm), (5, "rewritten"))

    def test_unrecognized_mode_keeps_the_request_without_sending(self):
        """Проверяет отсутствие отправки для неизвестного режима."""
        self.search.do_search("  album  ", "unknown")

        self.assertEqual(self.plugins.mock_calls, [])
        self.fake_core.send_message_to_server.assert_not_called()
        self.assertEqual(self.search.searches[self.search.token].term, "album")
