from contextlib import ExitStack
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import call, patch

from pynicotine import notifications
from pynicotine.events import Events


class NotificationsSpeechTests(TestCase):
    def setUp(self):
        patches = ExitStack()
        self.addCleanup(patches.close)
        self.settings = {"speechenabled": True, "speechcommand": "say"}
        self.events = patches.enter_context(patch.object(notifications, "events", Events()))
        patches.enter_context(patch.object(notifications, "config", SimpleNamespace(sections={"ui": self.settings})))
        self.thread = patches.enter_context(patch.object(notifications, "Thread"))
        self.command = patches.enter_context(patch.object(notifications, "execute_command"))
        self.log = patches.enter_context(patch.object(notifications, "log"))
        self.notifications = notifications.Notifications()

    def test_disabled_speech_still_allows_visual_notification(self):
        """Проверяет визуальное уведомление при выключенной озвучке."""
        received = []
        self.events.connect("show-private-chat-notification", lambda *args, **kwargs: received.append((args, kwargs)))
        self.settings["speechenabled"] = False

        self.notifications.new_tts("Do not read")
        self.notifications.show_private_chat_notification("alina", "Hello", title="Message")

        self.assertEqual(received, [(("alina", "Hello"), {"title": "Message"})])
        self.assertFalse(self.notifications.tts)
        self.thread.assert_not_called()
        self.command.assert_not_called()

    def test_sanitizes_format_args_and_starts_a_daemon_thread(self):
        """Проверяет подготовку аргументов и запуск фонового потока."""
        args = {"user": "a_b[c](d)"}

        self.notifications.new_tts("From %(user)s", args)

        self.assertEqual(args, {"user": "a b c  d "})
        self.assertEqual(list(self.notifications.tts), ["From a b c  d "])
        self.assertEqual(self.thread.call_args[1]["name"], "TTS")
        self.assertTrue(self.thread.call_args[1]["daemon"])
        self.thread.return_value.start.assert_called_once_with()

    def test_keeps_one_worker_and_plays_messages_in_order(self):
        """Проверяет очерёдность сообщений в одном потоке."""
        self.thread.return_value.is_alive.return_value = True
        self.notifications.new_tts("first")
        self.notifications.new_tts("second")

        self.thread.return_value.start.assert_called_once_with()
        self.thread.call_args[1]["target"]()

        self.assertEqual(self.command.call_args_list, [
            call("say", "first", background=False, hidden=True),
            call("say", "second", background=False, hidden=True),
        ])
        self.assertFalse(self.notifications.tts)

    def test_starts_worker_again_when_previous_worker_is_finished(self):
        """Проверяет перезапуск завершившегося обработчика."""
        self.thread.return_value.is_alive.return_value = False
        self.notifications.new_tts("first")
        self.notifications.play_tts()

        self.notifications.new_tts("second")

        self.assertEqual(self.thread.call_count, 2)
        self.assertEqual(self.thread.return_value.start.call_count, 2)
        self.assertEqual(list(self.notifications.tts), ["second"])

    def test_format_failure_logs_error_without_queuing(self):
        """Проверяет журналирование ошибки формата без добавления в очередь."""
        self.notifications.new_tts("%(missing)s", {"user": "alina"})

        self.log.add.assert_called_once()
        self.assertIsInstance(self.log.add.call_args[0][1], KeyError)
        self.assertFalse(self.notifications.tts)
        self.thread.assert_not_called()

    def test_playback_failure_logs_error_and_continues(self):
        """Проверяет продолжение после ошибки воспроизведения."""
        self.command.side_effect = [OSError("cannot play"), None]
        self.notifications.tts.extend(("first", "second"))

        self.notifications.play_tts()

        self.log.add.assert_called_once()
        self.assertEqual(self.command.call_count, 2)
        self.assertFalse(self.notifications.tts)

    def test_quit_clears_pending_messages(self):
        """Проверяет очистку очереди при выходе."""
        self.notifications.new_tts("pending")

        self.events.emit("quit")

        self.assertFalse(self.notifications.tts)
        self.command.assert_not_called()
