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

import os

from pynicotine.logfacility import log
from pynicotine.utils import execute_command


class DownloadCompletionActions:
    """Run user-configured actions after a download is complete."""

    __slots__ = ("_config", "_core")

    def __init__(self, config, core):
        self._config = config
        self._core = core

    def file_downloaded(self, username, file_path):

        if self._config.sections["notifications"]["notification_popup_file"]:
            self._core.notifications.show_download_notification(
                _("%(file)s downloaded from %(user)s") % {
                    "user": username,
                    "file": os.path.basename(file_path)
                },
                title=_("File Downloaded")
            )

        self._run_command("afterfinish", file_path, _("Executed: %s"))

    def folder_downloaded(self, username, folder_path):

        if self._config.sections["notifications"]["notification_popup_folder"]:
            self._core.notifications.show_download_notification(
                _("%(folder)s downloaded from %(user)s") % {
                    "user": username,
                    "folder": folder_path
                },
                title=_("Folder Downloaded")
            )

        self._run_command("afterfolder", folder_path, _("Executed on folder: %s"))

    def _run_command(self, command_setting, path, success_message):

        command = self._config.sections["transfers"][command_setting]
        if not command:
            return

        try:
            execute_command(command, path, hidden=True)
            log.add(success_message, command)

        except Exception as error:
            log.add(_("Executing '%(command)s' failed: %(error)s"), {
                "command": command,
                "error": error
            })
