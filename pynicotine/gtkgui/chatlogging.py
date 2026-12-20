# SPDX-License-Identifier: GPL-3.0-or-later


def set_chat_logging(logged_chats, chat, enabled):
    """Update an ordered list of chats with logging enabled."""

    if enabled:
        if chat not in logged_chats:
            logged_chats.append(chat)
    elif chat in logged_chats:
        logged_chats.remove(chat)
