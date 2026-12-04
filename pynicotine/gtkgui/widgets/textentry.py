# COPYRIGHT (C) 2020-2026 Nicotine+ Contributors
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

import os
from enum import Enum

import gi
from gi.repository import Gtk

from pynicotine.config import config
from pynicotine.gtkgui.application import GTK_API_VERSION
from pynicotine.gtkgui.widgets.accelerator import Accelerator
from pynicotine.gtkgui.widgets.theme import add_css_class


def _parse_chat_command(text):
    if not text.startswith("/") or text.startswith("//"):
        return None

    name, _separator, args = text[1:].partition(" ")
    return name, args.strip()


class _ChatDrafts:
    def __init__(self):
        self._texts = {}

    def save_from(self, entity, get_text):
        if entity:
            self._texts[entity] = get_text()

    def get(self, entity):
        return self._texts.get(entity, "")

    def discard(self, entity):
        self._texts.pop(entity, None)


class _TabCompletion:
    def __init__(self):
        self._matches = []
        self._index = -1
        self.inserting = False

    @property
    def active(self):
        return bool(self._matches)

    @property
    def current_match(self):
        return self._matches[self._index]

    def start(self, prefix, completions):
        prefix_lower = prefix.lower()
        prefix_length = len(prefix)
        self._matches = [
            word for word in completions if word.lower().startswith(prefix_lower) and len(word) >= prefix_length
        ]
        self._index = -1

    def advance(self, backwards):
        direction = -1 if backwards else 1
        self._index = (self._index + direction) % len(self._matches)
        return self.current_match

    def reset(self):
        self._matches.clear()
        self._index = -1


class ChatEntry:
    """Custom text entry with support for chat commands and completions."""

    def __init__(self, application, send_message_callback, command_callback, enable_spell_check=False):

        self.application = application
        self.widget = Gtk.Entry(
            hexpand=True, placeholder_text=_("Send message…"), primary_icon_name="mail-send-symbolic",
            sensitive=False, show_emoji_icon=True, width_chars=8, visible=True
        )
        self.send_message_callback = send_message_callback
        self.command_callback = command_callback
        self.spell_checker = None
        self.entity = None
        self.chat_view = None
        self._drafts = _ChatDrafts()
        self.completions = {}
        self._tab_completion = _TabCompletion()
        self.selecting_completion = False  # True if the list box is open with suggestions

        self.model = Gtk.ListStore(str)
        self.column_numbers = list(range(self.model.get_n_columns()))

        self.entry_completion = Gtk.EntryCompletion(model=self.model, popup_single_match=False)
        self.entry_completion.set_text_column(0)
        self.entry_completion.set_match_func(self.entry_completion_find_match)
        self.entry_completion.connect("match-selected", self.entry_completion_found_match)

        self.widget.set_completion(self.entry_completion)
        CompletionEntry.patch_popover_hide_broadway(self.widget)

        self.widget.connect("activate", self.on_send_message)
        self.widget.connect("changed", self.on_changed)
        self.widget.connect("icon-press", self.on_icon_pressed)

        Accelerator("<Shift>Tab", self.widget, self.on_tab_complete_accelerator, True)
        Accelerator("Tab", self.widget, self.on_tab_complete_accelerator)
        Accelerator("Down", self.widget, self.on_page_down_accelerator)
        Accelerator("Page_Down", self.widget, self.on_page_down_accelerator)
        Accelerator("Page_Up", self.widget, self.on_page_up_accelerator)

        self.set_spell_check_enabled(enable_spell_check)

    def destroy(self):

        if self.spell_checker is not None:
            self.spell_checker.destroy()

        self.__dict__.clear()

    def clear_unsent_message(self, entity):
        self._drafts.discard(entity)

    def grab_focus(self):
        self.widget.grab_focus()

    def grab_focus_without_selecting(self):
        self.widget.grab_focus_without_selecting()

    def get_buffer(self):
        return self.widget.get_buffer()

    def get_position(self):
        return self.widget.get_position()

    def get_sensitive(self):
        return self.widget.get_sensitive()

    def get_text(self):
        return self.widget.get_text()

    def is_completion_enabled(self):
        return config.sections["words"]["tab"] or config.sections["words"]["dropdown"]

    def insert_text(self, new_text, position):
        self.widget.insert_text(new_text, position)

    def delete_text(self, start_pos, end_pos):
        self.widget.delete_text(start_pos, end_pos)

    def add_completion(self, item):

        if not self.is_completion_enabled():
            return

        if item in self.completions:
            return

        if config.sections["words"]["dropdown"]:
            iterator = self.model.insert_with_valuesv(-1, self.column_numbers, [item])
        else:
            iterator = None

        self.completions[item] = iterator

    def remove_completion(self, item):

        if not self.is_completion_enabled():
            return

        iterator = self.completions.pop(item, None)

        if iterator is not None:
            self.model.remove(iterator)

    def set_parent(self, entity=None, container=None, chat_view=None):

        self._drafts.save_from(self.entity, self.widget.get_text)
        self.entity = entity
        self.chat_view = chat_view

        parent = self.widget.get_parent()

        if parent is not None:
            parent.remove(self.widget)

        if container is None:
            return

        unsent_message = self._drafts.get(entity)

        if GTK_API_VERSION >= 4:
            container.append(self.widget)  # pylint: disable=no-member
        else:
            container.add(self.widget)     # pylint: disable=no-member

        self.widget.set_text(unsent_message)
        self.widget.set_position(-1)

    def set_completions(self, completions):

        if self.entry_completion is None:
            return

        config_words = config.sections["words"]

        self.entry_completion.set_popup_completion(config_words["dropdown"])
        self.entry_completion.set_minimum_key_length(config_words["characters"])

        self.model.clear()
        self.completions.clear()

        if not self.is_completion_enabled():
            return

        for word in sorted(completions):
            word = str(word)

            if config_words["dropdown"]:
                iterator = self.model.insert_with_valuesv(-1, self.column_numbers, [word])
            else:
                iterator = None

            self.completions[word] = iterator

    def set_spell_check_enabled(self, enabled):

        if self.spell_checker is not None:
            self.spell_checker.set_enabled(enabled)
            return

        if enabled and SpellChecker.is_available():
            self.spell_checker = SpellChecker(self.widget)

    def set_position(self, position):
        self.widget.set_position(position)

    def set_sensitive(self, sensitive):

        if (not sensitive and self.chat_view is not None
                and (self.widget.has_focus() or GTK_API_VERSION >= 4 and self.widget.get_focus_child())):
            self.chat_view.grab_focus()

        self.widget.set_sensitive(sensitive)

    def set_text(self, text):
        self.widget.set_text(text)

    def set_visible(self, visible):
        self.widget.set_visible(visible)

    def on_send_message(self, *_args):

        text = self.widget.get_text().strip()

        if not text:
            self.chat_view.scroll_bottom()
            return

        command = _parse_chat_command(text)
        if command is not None:
            name, args = command
            if self.command_callback(self.entity, name, args):
                self.widget.set_text("")
            return

        self.widget.set_text("")
        if text.startswith("//"):
            # A double slash escapes the command prefix.
            text = text[1:]
        self.send_message_callback(self.entity, text)

    def on_icon_pressed(self, _entry, icon_pos, *_args):
        if icon_pos == Gtk.EntryIconPosition.PRIMARY:
            self.on_send_message()

    def entry_completion_find_match(self, _completion, entry_text, iterator):

        if not entry_text:
            return False

        # Get word to the left of current position
        if " " in entry_text:
            i = self.widget.get_position()
            split_key = entry_text[:i].split(" ")[-1]
        else:
            split_key = entry_text

        if not split_key or len(split_key) < config.sections["words"]["characters"]:
            return False

        # Case-insensitive matching
        item_text = self.model.get_value(iterator, 0).lower()

        if item_text.startswith(split_key) and item_text != split_key:
            self.selecting_completion = True
            return True

        return False

    def entry_completion_found_match(self, _completion, model, iterator):

        current_text = self.widget.get_text()
        completion_value = model.get_value(iterator, 0)

        # if more than a word has been typed, we throw away the
        # one to the left of our current position because we want
        # to replace it with the matching word

        if " " in current_text:
            i = self.widget.get_position()
            prefix = " ".join(current_text[:i].split(" ")[:-1])
            suffix = " ".join(current_text[i:].split(" "))

            # add the matching word
            new_text = f"{prefix} {completion_value}{suffix}"
            # set back the whole text
            self.widget.set_text(new_text)
            # move the cursor at the end
            self.widget.set_position(len(prefix) + len(completion_value) + 1)
        else:
            self.widget.set_text(completion_value)
            self.widget.set_position(-1)

        # stop the event propagation
        return True

    def on_changed(self, *_args):

        if not self._tab_completion.inserting:
            self._tab_completion.reset()
            self.selecting_completion = False

    def on_tab_complete_accelerator(self, _widget, _state, backwards=False):
        """Tab and Shift+Tab: tab complete chat."""

        if not config.sections["words"]["tab"]:
            return False

        text = self.widget.get_text()

        if not text:
            return False

        # "Hello there Miss<tab> how are you doing"
        # "0  3  6  9  12 15      18 21 24 27 30 33
        #   1  4  7  10 13      16 19 22 25 28 31
        #    2  5  8  11 14      17 20 23 26 29 32
        #
        # i = 16
        # last_word = Miss
        # prefix_start = 12

        i = self.widget.get_position()
        last_word = text[:i].split(" ")[-1]
        prefix_start = i - len(last_word)
        completion = self._tab_completion

        if completion.active:
            current_word = completion.current_match
        else:
            if not last_word:
                return False
            completion.start(last_word, self.completions)
            current_word = last_word

        if not completion.active:
            return True

        # The programmatic edits emit "changed" without ending the Tab cycle.
        completion.inserting = True
        try:
            self.widget.delete_text(i - len(current_word), i)
            new_word = completion.advance(backwards)
            self.widget.insert_text(new_word, prefix_start)
            self.widget.set_position(prefix_start + len(new_word))
        finally:
            completion.inserting = False

        return True

    def on_page_down_accelerator(self, *_args):
        """Page_Down, Down - Scroll chat view to bottom, and keep input focus in
        entry widget."""

        if self.selecting_completion:
            return False

        self.chat_view.scroll_bottom()
        return True

    def on_page_up_accelerator(self, *_args):
        """Page_Up - Move up into view to begin scrolling message history."""

        if self.selecting_completion:
            return False

        self.chat_view.grab_focus()
        return True


class CompletionEntry:

    def __init__(self, widget, model=None, column=0):

        self.model = model
        self.column = column
        self.completions = {}

        if model is None:
            self.model = model = Gtk.ListStore(str)
            self.column_numbers = list(range(self.model.get_n_columns()))

        completion = Gtk.EntryCompletion(inline_completion=True, inline_selection=True,
                                         popup_single_match=False, model=model)
        completion.set_text_column(column)
        completion.set_match_func(self.entry_completion_find_match)

        widget.set_completion(completion)
        self.patch_popover_hide_broadway(widget)

    def destroy(self):
        self.__dict__.clear()

    def add_completion(self, item):
        if item not in self.completions:
            self.completions[item] = self.model.insert_with_valuesv(-1, self.column_numbers, [item])

    def remove_completion(self, item):

        iterator = self.completions.pop(item, None)

        if iterator is not None:
            self.model.remove(iterator)

    def clear(self):
        self.model.clear()

    def entry_completion_find_match(self, _completion, entry_text, iterator):

        if not entry_text:
            return False

        item_text = self.model.get_value(iterator, self.column)

        if not item_text:
            return False

        if item_text.lower().startswith(entry_text.lower()):
            return True

        return False

    @classmethod
    def patch_popover_hide_broadway(cls, entry):

        # Workaround for GTK 4 bug where broadwayd uses a lot of CPU after hiding popover
        if GTK_API_VERSION >= 4 and os.environ.get("GDK_BACKEND") == "broadway":
            completion_popover = list(entry)[-1]
            completion_popover.connect("hide", cls.on_popover_hide_broadway)

    @staticmethod
    def on_popover_hide_broadway(popover):
        popover.unrealize()


class SpellChecker:

    checker = None
    module = None

    def __init__(self, entry):

        self.buffer = None
        self.entry = None

        self._set_entry(entry)

    @classmethod
    def _load_module(cls):

        if GTK_API_VERSION >= 4:
            # No spell checkers available in GTK 4 yet
            return

        if SpellChecker.module is not None:
            return

        try:
            gi.require_version("Gspell", "1")
            from gi.repository import Gspell
            SpellChecker.module = Gspell

        except (ImportError, ValueError):
            pass

    def _set_entry(self, entry):

        if self.entry is not None:
            return

        # Attempt to load spell check module in case it was recently installed
        self._load_module()

        if SpellChecker.module is None:
            return

        if SpellChecker.checker is None:
            SpellChecker.checker = SpellChecker.module.Checker()

        self.buffer = SpellChecker.module.EntryBuffer.get_from_gtk_entry_buffer(entry.get_buffer())
        self.buffer.set_spell_checker(SpellChecker.checker)

        self.entry = SpellChecker.module.Entry.get_from_gtk_entry(entry)
        self.entry.set_inline_spell_checking(True)

    @classmethod
    def is_available(cls):
        cls._load_module()
        return bool(SpellChecker.module)

    def set_enabled(self, enabled):
        self.entry.set_inline_spell_checking(enabled)

    def destroy(self):
        self.__dict__.clear()


class _SearchMode(str, Enum):
    TYPING = "typing"
    PREVIOUS = "previous"
    NEXT = "next"


class TextSearchBar:

    def __init__(self, textview, search_bar, controller_widget=None, focus_widget=None,
                 placeholder_text=None):

        self.textview = textview
        self.search_bar = search_bar
        self.focus_widget = focus_widget

        container = Gtk.Box(spacing=6, visible=True)
        self.entry = Gtk.SearchEntry(
            max_width_chars=75, placeholder_text=placeholder_text, width_chars=24, visible=True
        )
        self.previous_button = Gtk.Button(tooltip_text=_("Find Previous Match"), visible=True)
        self.next_button = Gtk.Button(tooltip_text=_("Find Next Match"), visible=True)

        if GTK_API_VERSION >= 4:
            self.previous_button.set_icon_name("go-up-symbolic")                   # pylint: disable=no-member
            self.next_button.set_icon_name("go-down-symbolic")                     # pylint: disable=no-member

            container.append(self.entry)                                           # pylint: disable=no-member
            container.append(self.previous_button)                                 # pylint: disable=no-member
            container.append(self.next_button)                                     # pylint: disable=no-member
            self.search_bar.set_child(container)                                   # pylint: disable=no-member
        else:
            self.previous_button.set_image(Gtk.Image(icon_name="go-up-symbolic"))  # pylint: disable=no-member
            self.next_button.set_image(Gtk.Image(icon_name="go-down-symbolic"))    # pylint: disable=no-member

            container.add(self.entry)                                              # pylint: disable=no-member
            container.add(self.previous_button)                                    # pylint: disable=no-member
            container.add(self.next_button)                                        # pylint: disable=no-member
            self.search_bar.add(container)                                         # pylint: disable=no-member

        if not controller_widget:
            controller_widget = textview

        for button in (self.previous_button, self.next_button):
            add_css_class(button, "flat")

        self.search_bar.connect_entry(self.entry)

        self.entry.connect("activate", self.on_search_next_match)
        self.entry.connect("search-changed", self.on_search_changed)
        self.entry.connect("stop-search", self.on_hide_search_accelerator)

        self.entry.connect("previous-match", self.on_search_previous_match)
        self.entry.connect("next-match", self.on_search_next_match)
        self.previous_button.connect("clicked", self.on_search_previous_match)
        self.next_button.connect("clicked", self.on_search_next_match)

        Accelerator("Up", self.entry, self.on_search_previous_match)
        Accelerator("Down", self.entry, self.on_search_next_match)
        Accelerator("<Primary>f", controller_widget, self.on_show_search_accelerator)
        Accelerator("Escape", controller_widget, self.on_hide_search_accelerator)

        for accelerator in ("<Primary>g", "F3"):
            Accelerator(accelerator, controller_widget, self.on_search_next_match)

        for accelerator in ("<Shift><Primary>g", "<Shift>F3"):
            Accelerator(accelerator, controller_widget, self.on_search_previous_match)

    def destroy(self):
        self.__dict__.clear()

    def on_search_match(self, search_type, restarted=False):

        if not self.search_bar.get_search_mode():
            return

        text_buffer = self.textview.get_buffer()
        query = self.entry.get_text()
        is_typing = search_type == _SearchMode.TYPING
        is_previous = search_type == _SearchMode.PREVIOUS

        self.textview.emit("select-all", False)

        if is_typing:
            start, _end = text_buffer.get_bounds()
            iterator = start
        else:
            current = text_buffer.get_mark("insert")
            iterator = text_buffer.get_iter_at_mark(current)

        if is_previous:
            match = iterator.backward_search(
                query, Gtk.TextSearchFlags.TEXT_ONLY | Gtk.TextSearchFlags.CASE_INSENSITIVE, limit=None)
        else:
            match = iterator.forward_search(
                query, Gtk.TextSearchFlags.TEXT_ONLY | Gtk.TextSearchFlags.CASE_INSENSITIVE, limit=None)

        if match is not None and len(match) == 2:
            match_start, match_end = match

            if is_previous:
                text_buffer.place_cursor(match_start)
                text_buffer.select_range(match_start, match_end)
            else:
                text_buffer.place_cursor(match_end)
                text_buffer.select_range(match_end, match_start)

            self.textview.scroll_to_iter(match_start, 0, False, 0.5, 0.5)

        elif not restarted and not is_typing:
            start, end = text_buffer.get_bounds()

            if is_previous:
                text_buffer.place_cursor(end)
            elif search_type == _SearchMode.NEXT:
                text_buffer.place_cursor(start)

            self.on_search_match(search_type, restarted=True)

    def on_search_changed(self, *_args):
        self.on_search_match(_SearchMode.TYPING)

    def on_search_previous_match(self, *_args):
        self.on_search_match(_SearchMode.PREVIOUS)
        return True

    def on_search_next_match(self, *_args):
        self.on_search_match(_SearchMode.NEXT)
        return True

    def on_hide_search_accelerator(self, *_args):
        """Escape - hide search bar."""

        self.set_visible(False)
        return True

    def on_show_search_accelerator(self, *_args):
        """Ctrl+F - show search bar."""

        self.set_visible(True)
        return True

    def set_visible(self, visible):

        self.search_bar.set_search_mode(visible)

        if visible:
            text_buffer = self.textview.get_buffer()
            selection_bounds = text_buffer.get_selection_bounds()

            if selection_bounds:
                selection_start, selection_end = selection_bounds
                selection_content = text_buffer.get_text(
                    selection_start, selection_end, include_hidden_chars=True)

                if self.entry.get_text().lower() != selection_content.lower():
                    self.entry.set_text(selection_content)

            self.entry.grab_focus()
            self.entry.set_position(-1)
            return

        if self.focus_widget is not None and self.focus_widget.get_sensitive():
            self.focus_widget.grab_focus()
            return

        self.textview.grab_focus()
