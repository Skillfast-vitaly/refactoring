# COPYRIGHT (C) 2021-2026 Nicotine+ Contributors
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

import re


def build_download_filter(filters, is_last_filter):
    """Return the composite pattern, per-filter errors, and a composite error if present."""

    failed = {}
    parts = ["(\\\\("]

    for item in filters:
        pattern, use_glob = item
        if use_glob:
            pattern = re.escape(pattern).replace("\\*", ".*")

        try:
            re.compile(f"({pattern})")
        except re.error as error:
            failed[pattern] = error
            continue

        parts.append(pattern)
        if not is_last_filter(item, pattern):
            parts.append("|")

    parts.append(")$)")
    composite = "".join(parts)

    try:
        re.compile(composite)
    except re.error as error:
        return composite, failed, error

    return composite, failed, None
