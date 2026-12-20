# COPYRIGHT (C) 2020-2026 Nicotine+ Contributors
#
# GNU GENERAL PUBLIC LICENSE
#    Version 3, 29 June 2007
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

import operator
import re

from pynicotine.shares import FileTypes
from pynicotine.utils import factorize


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
_NUMERIC_OPERATORS = {
    "<": operator.lt,
    "<=": operator.le,
    "==": operator.eq,
    "!=": operator.ne,
    ">=": operator.ge,
    ">": operator.gt
}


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


def _split_operator(condition):
    if condition.startswith(("<=", ">=", "==", "!=")):
        return _NUMERIC_OPERATORS[condition[:2]], condition[2:]
    if condition.startswith(("<", ">")):
        return _NUMERIC_OPERATORS[condition[:1]], condition[1:]
    if condition.startswith(("=", "!")):
        return _NUMERIC_OPERATORS[condition[:1] + "="], condition[1:]

    return operator.ge, condition


def _parse_quantity(text, file_size):
    if file_size:
        quantity, factor = factorize(text)

        if quantity is None:
            return None

        # Preserve the size tolerance for the unit and the 100 MiB boundary.
        tolerance = factor / 8 if factor > 1024 and quantity < 100 * 1024 ** 2 else factor
        return quantity, tolerance

    try:
        # Bitrate in Kb/s or duration in seconds.
        return int(text), 0
    except ValueError:
        if ":" not in text:
            return None

    try:
        # Duration in HH:MM:SS or MM:SS.
        return sum(unit * int(part) for unit, part in zip((1, 60, 3600), reversed(text.split(":")))), 0
    except ValueError:
        return None


def matches_numeric_filter(conditions, value, file_size=False):
    """Compare a result value against the size, bitrate or duration conditions."""

    allowed = blocked = False

    for condition in conditions:
        operation, text = _split_operator(condition)
        parsed = _parse_quantity(text, file_size)

        if parsed is None:
            continue

        quantity, tolerance = parsed

        if operation in (operator.eq, operator.ne) and quantity - tolerance <= value <= quantity + tolerance:
            return operation is operator.eq

        if value and operation(value, quantity):
            allowed = True
        else:
            blocked = True

    return allowed and not blocked
