# COPYRIGHT (C) 2026 Nicotine+ Contributors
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

from collections import namedtuple


class DefaultSearchFilters(namedtuple("DefaultSearchFilters", (
        "include", "exclude", "file_size", "bitrate", "free_slot", "country", "file_type", "length"))):
    """Named view of the existing positional defilter setting."""
    __slots__ = ()

    @classmethod
    def from_config_values(cls, values):
        """Decode a stored list, leaving missing legacy fields unset."""
        filters = dict.fromkeys(cls._fields)

        for field, value in zip(cls._fields, values or ()):
            filters[field] = bool(value) if field == "free_slot" else str(value)

        return cls(**filters)

    def to_config_values(self):
        """Encode the setting in the existing configuration format."""
        values = list(self)

        while values and values[-1] is None:
            values.pop()

        return values

    def to_result_filters(self):
        return {
            "filterin": (None, self.include or ""),
            "filterout": (None, self.exclude or ""),
            "filtersize": (None, self.file_size or ""),
            "filterbr": (None, self.bitrate or ""),
            "filterslot": (False, bool(self.free_slot)),
            "filtercc": (None, self.country or ""),
            "filtertype": (None, self.file_type or ""),
            "filterlength": (None, self.length or "")
        }
