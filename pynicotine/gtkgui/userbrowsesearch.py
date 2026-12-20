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


class FolderBrowseSearch:
    """Track the results and cursor for the current search in a user browse tab."""

    __slots__ = ("query", "_folder_paths", "_position")

    def __init__(self):
        self.query = None
        self._folder_paths = []
        self._position = 0

    def update_query(self, query):
        query = query.lower() or None

        if self.query == query:
            return False

        self.query = query
        self.clear_matches()
        return True

    def clear_matches(self):
        self._folder_paths.clear()
        self._position = 0

    def add_match(self, folder_path):
        self._folder_paths.append(folder_path)

    def reverse_matches(self):
        self._folder_paths.reverse()

    def current_folder(self):
        if self._folder_paths:
            return self._folder_paths[self._position]

        return None

    def advance(self, reverse=False):
        if self._folder_paths:
            offset = -1 if reverse else 1
            self._position = (self._position + offset) % len(self._folder_paths)
