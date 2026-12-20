# COPYRIGHT (C) 2020-2024 Nicotine+ Contributors
#
# GNU GENERAL PUBLIC LICENSE
#    Version 3, 29 June 2007
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

from collections import deque
from threading import Thread

from pynicotine.config import config
from pynicotine.events import events
from pynicotine.logfacility import log
from pynicotine.utils import execute_command


class _SpeechQueue:
    __slots__ = ("messages", "_thread")

    def __init__(self):
        self.messages = deque()
        self._thread = None

    def enqueue(self, message, args=None):

        if not config.sections["ui"]["speechenabled"]:
            return

        if args:
            for key, value in args.items():
                args[key] = (value.replace("_", " ").replace("[", " ").replace("]", " ")
                                  .replace("(", " ").replace(")", " "))

            try:
                message %= args

            except Exception as error:
                log.add(_("Text-to-speech for message failed: %s"), error)
                return

        self.messages.append(message)

        if self._thread and self._thread.is_alive():
            return

        self._thread = Thread(target=self.play, name="TTS", daemon=True)
        self._thread.start()

    def play(self):

        while self.messages:
            try:
                message = self.messages.popleft()
                execute_command(config.sections["ui"]["speechcommand"], message, background=False, hidden=True)

            except Exception as error:
                log.add(_("Text-to-speech for message failed: %s"), error)


class Notifications:
    __slots__ = ("_speech",)

    def __init__(self):
        self._speech = _SpeechQueue()
        events.connect("quit", self._quit)

    @property
    def tts(self):
        return self._speech.messages

    @tts.setter
    def tts(self, messages):
        self._speech.messages = messages

    def _quit(self):
        self.tts.clear()

    def notify_room_message(self, room, user, text, *, mentioned=False):
        settings = config.sections["notifications"]
        if mentioned:
            if not settings["notification_popup_chatroom_mention"]:
                return
            title = _("Mentioned by %(user)s in Room %(room)s")
        else:
            if not settings["notification_popup_chatroom"]:
                return
            title = _("Message by %(user)s in Room %(room)s")

        self.show_chatroom_notification(
            room, text, title=title % {"user": user, "room": room}, high_priority=mentioned
        )

    def notify_private_message(self, user, text):
        if config.sections["notifications"]["notification_popup_private_message"]:
            self.show_private_chat_notification(
                user, text, title=_("Private Message from %(user)s") % {"user": user}
            )

    def notify_wish_result(self, token, text):
        if config.sections["notifications"]["notification_popup_wish"]:
            self.show_search_notification(str(token), text, title=_("Wishlist Results Found"))

    def show_notification(self, message, title=None):
        events.emit("show-notification", message, title=title)

    def show_chatroom_notification(self, room, message, title=None, high_priority=False):
        events.emit("show-chatroom-notification", room, message, title=title, high_priority=high_priority)

    def show_download_notification(self, message, title=None, high_priority=False):
        events.emit("show-download-notification", message, title=title, high_priority=high_priority)

    def show_private_chat_notification(self, username, message, title=None):
        events.emit("show-private-chat-notification", username, message, title=title)

    def show_search_notification(self, search_token, message, title=None):
        events.emit("show-search-notification", search_token, message, title=title)

    def new_tts(self, message, args=None):
        self._speech.enqueue(message, args)

    def play_tts(self):
        self._speech.play()
