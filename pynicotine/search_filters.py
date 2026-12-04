# COPYRIGHT (C) 2020-2026 Nicotine+ Contributors
#
# GNU GENERAL PUBLIC LICENSE
#    Version 3, 29 June 2007
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

import re

from pynicotine.shares import FileTypes


_GENERIC_FILE_TYPES = (
    ("audio", FileTypes.AUDIO),
    ("executable", FileTypes.EXECUTABLE),
    ("image", FileTypes.IMAGE),
    ("video", FileTypes.VIDEO),
    ("document", FileTypes.DOCUMENT),
    ("text", FileTypes.TEXT),
    ("archive", FileTypes.ARCHIVE)
)
_SPLIT_DIGIT_PATTERN = re.compile(r"(?:[|&\s])+(?<![<>!=]\s)")
_SPLIT_TEXT_PATTERN = re.compile(r"(?:[|&,;\s])+(?<!!\s)")


def _parse_file_types(text):
    if not text:
        return None

    file_types = _SPLIT_TEXT_PATTERN.split(text.lower())

    for filter_name, extensions in _GENERIC_FILE_TYPES:
        excluded_name = f"!{filter_name}"

        if filter_name in file_types:
            file_types.remove(filter_name)
            file_types.extend(extensions)
        elif excluded_name in file_types:
            file_types.remove(excluded_name)
            file_types.extend(f"!{extension}" for extension in extensions)

    return file_types


def parse_result_filters(text_fields, free_slot):
    """Return parsed filters in display order and the IDs of invalid regex fields."""

    filters = {}
    invalid_fields = set()

    for field in ("filterin", "filterout"):
        text = text_fields[field].strip()
        expression = None

        if text:
            try:
                expression = re.compile(text, flags=re.IGNORECASE)
            except re.error:
                invalid_fields.add(field)

        filters[field] = (expression, text)

    for field in ("filtersize", "filterbr", "filterslot", "filtercc", "filtertype", "filterlength"):
        if field == "filterslot":
            filters[field] = (free_slot, free_slot)
            continue

        text = text_fields[field].strip()
        value = None

        if field == "filtertype":
            value = _parse_file_types(text)
        elif text and field == "filtercc":
            value = _SPLIT_TEXT_PATTERN.split(text.upper())
        elif text:
            value = _SPLIT_DIGIT_PATTERN.split(text)

        filters[field] = (value, text)

    return filters, invalid_fields
