import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from pynicotine import privatechat
from pynicotine.events import Events
from pynicotine.slskmessages import MessageAcked, MessageUser, UserStatus


class PrivateChatTestCase(unittest.TestCase):
    def setUp(self):
        self.settings = SimpleNamespace(sections={
            "server": {"login": "local", "autoreply": "", "ctcpmsgs": False},
            "words": {"censorwords": False, "roomnames": False, "buddies": False, "commands": False},
            "logging": {"privatechat": True, "private_chats": []}
        })
        self.users = SimpleNamespace(
            login_username="local", login_status=UserStatus.ONLINE,
            addresses={"peer": ("203.0.113.8", 3200)}, request_ip_address=Mock()
        )
        self.filters = Mock()
        self.filters.is_user_ignored.return_value = False
        self.filters.is_user_ip_ignored.return_value = False
        self.plugins = Mock()
        self.plugins.incoming_private_chat_event.side_effect = lambda name, text: (name, text)
        self.send_to_server = Mock()
        self.log = Mock(private_chat_folder_path="chat-logs")
        core = SimpleNamespace(
            users=self.users, pluginhandler=self.plugins,
            send_message_to_server=self.send_to_server, network_filter=self.filters
        )
        module_patches = patch.multiple(
            privatechat, config=self.settings, core=core, events=Mock(spec=Events), log=self.log
        )
        module_patches.start()
        self.addCleanup(module_patches.stop)
        show_user_patch = patch.object(privatechat.PrivateChat, "show_user", autospec=True)
        self.show_user = show_user_patch.start()
        self.addCleanup(show_user_patch.stop)
        self.chat = privatechat.PrivateChat()

    @staticmethod
    def incoming_message(username="peer", text="Hello", is_new=True):
        message = MessageUser(username, text)
        message.message_id = 42
        message.timestamp = 123
        message.is_new_message = is_new
        return message


class PrivateChatAdmissionTest(PrivateChatTestCase):
    def test_ignored_user_is_acknowledged_but_does_not_open_chat(self):
        """Проверяет подтверждение сообщения без открытия чата."""
        self.filters.is_user_ignored.return_value = True
        message = self.incoming_message()

        self.chat._message_user(message)

        self.assertIsNone(message.user)
        self.log.add_chat.assert_called_once()
        self.send_to_server.assert_called_once()
        acknowledgement = self.send_to_server.call_args[0][0]
        self.assertIsInstance(acknowledgement, MessageAcked)
        self.assertEqual(acknowledgement.msgid, 42)
        self.show_user.assert_not_called()
        self.plugins.incoming_private_chat_event.assert_not_called()

    def test_ignored_address_does_not_open_chat(self):
        """Проверяет отсутствие чата для игнорируемого адреса."""
        self.filters.is_user_ip_ignored.return_value = True
        message = self.incoming_message()

        self.chat._message_user(message)

        self.assertIsNone(message.user)
        self.filters.is_user_ip_ignored.assert_called_once_with("peer")
        self.show_user.assert_not_called()

    def test_requests_address_once_when_queuing_two_messages(self):
        """Проверяет один запрос адреса на два сообщения."""
        self.users.addresses.clear()
        first = self.incoming_message(text="First")
        second = self.incoming_message(text="Second")

        self.chat._message_user(first)
        self.chat._message_user(second)

        self.assertIsNone(first.user)
        self.assertIsNone(second.user)
        self.assertEqual([msg.message for msg in self.chat.private_message_queue["peer"]], ["First", "Second"])
        self.users.request_ip_address.assert_called_once_with("peer")
        self.show_user.assert_not_called()

    def test_replayed_queued_message_does_not_acknowledge_again(self):
        """Проверяет отсутствие повторного подтверждения при чтении очереди."""
        self.users.addresses.clear()
        message = self.incoming_message()

        self.chat._message_user(message, queued_message=True)

        self.send_to_server.assert_not_called()
        self.log.add_chat.assert_not_called()
        self.users.request_ip_address.assert_not_called()
        self.show_user.assert_called_once_with(self.chat, "peer", switch_page=False)
        self.assertEqual(message.formatted_message, "[peer] Hello")

    def test_plugin_can_cancel_incoming_message(self):
        """Проверяет отмену входящего сообщения расширением."""
        self.plugins.incoming_private_chat_event.side_effect = None
        self.plugins.incoming_private_chat_event.return_value = None
        message = self.incoming_message()

        self.chat._message_user(message)

        self.assertIsNone(message.user)
        self.show_user.assert_not_called()
        self.log.write_log_file.assert_not_called()
        self.plugins.incoming_private_chat_notification.assert_not_called()

    def test_accepted_message_preserves_acknowledgement_and_notification_order(self):
        """Проверяет порядок подтверждения и уведомления."""
        self.plugins.incoming_private_chat_event.side_effect = lambda _name, _text: ("other-name", "Rewritten")
        trace = Mock()
        for label, method in (
            ("log_incoming", self.log.add_chat), ("acknowledge", self.send_to_server),
            ("plugin_event", self.plugins.incoming_private_chat_event), ("show_chat", self.show_user),
            ("write_log", self.log.write_log_file), ("notify_plugin", self.plugins.incoming_private_chat_notification)
        ):
            trace.attach_mock(method, label)
        message = self.incoming_message(is_new=False)

        self.chat._message_user(message)

        self.assertEqual([entry[0] for entry in trace.mock_calls], [
            "log_incoming", "acknowledge", "plugin_event", "show_chat", "write_log", "notify_plugin"
        ])
        self.assertEqual(message.formatted_message, "[peer] Rewritten")
        self.show_user.assert_called_once_with(self.chat, "peer", switch_page=False)
        self.log.write_log_file.assert_called_once_with(
            folder_path="chat-logs", basename="peer", text="[peer] Rewritten", timestamp=123
        )
        self.plugins.incoming_private_chat_notification.assert_called_once_with("peer", "Rewritten")


class PrivateChatAwayReplyTest(PrivateChatTestCase):
    def setUp(self):
        super().setUp()
        self.settings.sections["server"]["autoreply"] = "I'm away"
        self.users.login_status = UserStatus.AWAY
        send_patch = patch.object(privatechat.PrivateChat, "send_automatic_message", autospec=True)
        self.send_reply = send_patch.start()
        self.addCleanup(send_patch.stop)

    def test_sends_one_reply_per_sender(self):
        """Проверяет один автоответ каждому отправителю."""
        self.users.addresses["second-peer"] = ("203.0.113.9", 3200)
        self.chat._message_user(self.incoming_message())
        self.chat._message_user(self.incoming_message(text="Again"))
        self.chat._message_user(self.incoming_message(username="second-peer"))

        self.assertEqual(self.send_reply.call_args_list, [
            call(self.chat, "peer", "I'm away"), call(self.chat, "second-peer", "I'm away")
        ])

    def test_own_return_online_allows_a_reply_in_the_next_away_session(self):
        """Проверяет повторный ответ в следующем периоде отсутствия."""
        self.chat._message_user(self.incoming_message())
        self.users.login_status = UserStatus.ONLINE
        self.chat._user_status(SimpleNamespace(user="local", status=UserStatus.ONLINE))
        self.users.login_status = UserStatus.AWAY
        self.chat._message_user(self.incoming_message())

        self.assertEqual(self.send_reply.call_args_list, [call(self.chat, "peer", "I'm away")] * 2)

    def test_peer_status_does_not_reset_own_session(self):
        """Проверяет сохранение периода при изменении чужого статуса."""
        self.chat._message_user(self.incoming_message())
        self.chat._user_status(SimpleNamespace(user="peer", status=UserStatus.ONLINE))
        self.chat._message_user(self.incoming_message())

        self.send_reply.assert_called_once_with(self.chat, "peer", "I'm away")

    def test_disconnect_resets_previously_replied_senders(self):
        """Проверяет очистку отправителей при отключении."""
        self.chat._message_user(self.incoming_message())
        self.chat._server_disconnect(None)
        self.chat._message_user(self.incoming_message())

        self.assertEqual(self.send_reply.call_args_list, [call(self.chat, "peer", "I'm away")] * 2)

    def test_archived_message_does_not_send_or_consume_the_reply(self):
        """Проверяет пропуск архивного сообщения без расходования автоответа."""
        self.chat._message_user(self.incoming_message(is_new=False))
        self.send_reply.assert_not_called()

        self.chat._message_user(self.incoming_message())
        self.send_reply.assert_called_once_with(self.chat, "peer", "I'm away")

    def test_failed_reply_does_not_mark_sender_as_replied(self):
        """Проверяет повторную возможность ответа после ошибки отправки."""
        self.send_reply.side_effect = [RuntimeError("send failed"), None]

        with self.assertRaises(RuntimeError):
            self.chat._message_user(self.incoming_message())
        self.chat._message_user(self.incoming_message())

        self.assertEqual(self.send_reply.call_args_list, [call(self.chat, "peer", "I'm away")] * 2)


if __name__ == "__main__":
    unittest.main()
