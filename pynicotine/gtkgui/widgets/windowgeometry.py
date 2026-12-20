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


class WindowGeometry:
    """Translate main window geometry to and from the existing UI settings."""

    __slots__ = ("_settings",)

    def __init__(self, settings):
        self._settings = settings

    def restore_size(self, widget, isolated_mode):

        widget.set_default_size(
            width=0 if isolated_mode else self._settings["width"],
            height=0 if isolated_mode else self._settings["height"]
        )

    def restore_position(self, widget, center_position):

        x_pos = self._settings["xposition"]
        y_pos = self._settings["yposition"]

        if x_pos == -1 and y_pos == -1:
            widget.set_position(center_position)
        else:
            widget.move(x_pos, y_pos)

    def restore_maximized(self, widget, isolated_mode):

        if self._settings["maximized"] or isolated_mode:
            widget.maximize()

    def save(self, window):

        settings = self._settings
        settings["maximized"] = window.is_maximized()
        if settings["maximized"]:
            return

        width = window.get_width()
        height = window.get_height()
        if width <= 0 or height <= 0:
            return

        settings["width"] = width
        settings["height"] = height

        position = window.get_position()
        if position is not None:
            settings["xposition"], settings["yposition"] = position
