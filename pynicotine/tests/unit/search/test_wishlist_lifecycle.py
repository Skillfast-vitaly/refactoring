# COPYRIGHT (C) 2026 Nicotine+ Contributors
#
# GNU GENERAL PUBLIC LICENSE
#    Version 3, 29 June 2007

from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import call
from unittest.mock import patch

from pynicotine.search import Search


class WishlistLifecycleTests(TestCase):

    def setUp(self):
        config_patch = patch("pynicotine.search.config")
        events_patch = patch("pynicotine.search.events")
        self.addCleanup(config_patch.stop)
        self.addCleanup(events_patch.stop)
        self.config = config_patch.start()
        self.events = events_patch.start()
        self.terms = []
        self.config.sections = {"server": {"autosearch": self.terms}}
        self.search = Search()

    def test_tick_does_not_send_without_wishes(self):
        """Проверяет отсутствие отправки при пустом списке желаний."""
        with patch.object(Search, "do_wishlist_search") as send:
            self.search.do_wishlist_search_interval()

        send.assert_not_called()
        self.config.write_configuration.assert_not_called()

    def test_each_tick_rotates_and_sends_one_saved_wish(self):
        """Проверяет одну отправку и сдвиг очереди на каждом такте."""
        self.terms.extend(("first", "second"))
        self.search._start()
        first, second = self.search.searches.values()
        self.assertTrue(first.is_ignored)
        self.assertTrue(second.is_ignored)

        with patch.object(Search, "do_wishlist_search") as send:
            self.search.do_wishlist_search_interval()

            self.assertEqual(self.terms, ["second", "first"])
            send.assert_called_once_with(second.token, "second")
            self.assertFalse(second.is_ignored)
            self.assertTrue(first.is_ignored)

            self.search.do_wishlist_search_interval()

        self.assertEqual(self.terms, ["first", "second"])
        self.assertEqual(send.call_args_list, [call(second.token, "second"), call(first.token, "first")])
        self.assertFalse(first.is_ignored)
        self.config.write_configuration.assert_not_called()

    def test_duplicate_add_notifies_without_resaving_or_allocating(self):
        """Проверяет уведомление без повторной записи дубликата."""
        self.search.add_wish("artist")
        token = self.search.token
        self.search.add_wish("artist")

        self.assertEqual(self.terms, ["artist"])
        self.assertEqual(self.search.token, token)
        self.assertEqual(list(self.search.searches), [token])
        self.config.write_configuration.assert_called_once_with()
        self.assertEqual(self.events.emit.call_args_list, [call("add-wish", "artist"), call("add-wish", "artist")])

    def test_removing_ignored_wish_drops_its_request(self):
        """Проверяет удаление скрытого запроса вместе с записью."""
        self.search.add_wish("artist")
        token = self.search.token
        self.config.write_configuration.reset_mock()
        self.events.emit.reset_mock()
        self.search.remove_wish("artist")

        self.assertFalse(self.search.is_wish("artist"))
        self.assertNotIn(token, self.search.searches)
        self.config.write_configuration.assert_called_once_with()
        self.events.emit.assert_called_once_with("remove-wish", "artist")

    def test_removing_visible_wish_leaves_its_search_request(self):
        """Проверяет сохранение видимого запроса после удаления записи."""
        self.search.add_wish("artist")
        token = self.search.token
        self.search.searches[token].is_ignored = False
        self.search.remove_wish("artist")

        self.assertFalse(self.search.is_wish("artist"))
        self.assertIn(token, self.search.searches)

    def test_disconnect_cancels_the_scheduled_tick(self):
        """Проверяет отмену таймера при отключении."""
        self.events.schedule.return_value = 41
        self.search._set_wishlist_interval(SimpleNamespace(seconds=20))

        self.assertEqual(self.search.wishlist_interval, 20)
        self.events.schedule.assert_called_once_with(
            delay=20, callback=self.search.do_wishlist_search_interval, repeat=True)
        self.search._server_disconnect(None)

        self.assertEqual(self.search.wishlist_interval, 0)
        self.assertEqual(self.events.cancel_scheduled.call_args_list, [call(None), call(41)])
