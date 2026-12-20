import os
import runpy
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch


class DialogError(Exception):
    pass


class ChooserFixture(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        repository = ModuleType("gi.repository")
        repository.Gio = SimpleNamespace()
        repository.GLib = SimpleNamespace(GError=DialogError)
        repository.Gtk = SimpleNamespace(ResponseType=SimpleNamespace(ACCEPT=1))
        repository.Pango = SimpleNamespace()

        modules = {
            "gi": ModuleType("gi"),
            "gi.repository": repository,
            "pynicotine.gtkgui.application": SimpleNamespace(GTK_API_VERSION=4),
            "pynicotine.gtkgui.widgets.theme": SimpleNamespace(add_css_class=Mock())
        }
        source = Path(__file__).resolve().parents[2] / "gtkgui" / "widgets" / "filechooser.py"
        with patch.dict(sys.modules, modules):
            cls.module = runpy.run_path(str(source))
            cls.chooser_type = cls.module["FileChooser"]
            cls.gtk = repository.Gtk
            cls.gtk.FileChooserAction = SimpleNamespace(OPEN=1, SELECT_FOLDER=2, SAVE=3)


class FileChooserTest(ChooserFixture):

    def make_chooser(self, multiple=False):
        chooser = self.chooser_type.__new__(self.chooser_type)
        chooser.callback = Mock()
        chooser.callback_data = object()
        chooser.finish_method = Mock()
        chooser.file_chooser = Mock()
        chooser.select_multiple = multiple
        self.chooser_type.active_chooser = chooser
        return chooser

    def test_async_accepts_one_file(self):
        """Проверяет выбор одного файла в асинхронном диалоге."""
        chooser = self.make_chooser()
        callback, callback_data, finish = chooser.callback, chooser.callback_data, chooser.finish_method
        async_result = object()
        finish.return_value = SimpleNamespace(get_path=lambda: "folder/../selected.txt")

        chooser.on_finish(None, async_result)

        finish.assert_called_once_with(async_result)
        callback.assert_called_once_with([os.path.normpath("selected.txt")], callback_data)
        self.assertIsNone(self.chooser_type.active_chooser)
        self.assertEqual(chooser.__dict__, {})

    def test_async_cancel_does_not_notify(self):
        """Проверяет отмену без уведомления в асинхронном диалоге."""
        chooser = self.make_chooser()
        callback, finish = chooser.callback, chooser.finish_method
        finish.side_effect = DialogError

        chooser.on_finish(None, object())

        callback.assert_not_called()
        self.assertIsNone(self.chooser_type.active_chooser)
        self.assertEqual(chooser.__dict__, {})

    def test_native_accepts_multiple_files_and_skips_nonlocal_paths(self):
        """Проверяет пропуск нелокального файла при множественном выборе."""
        chooser = self.make_chooser(multiple=True)
        callback, callback_data, dialog = chooser.callback, chooser.callback_data, chooser.file_chooser

        def get_files():
            dialog.destroy.assert_called_once_with()
            return [SimpleNamespace(get_path=lambda: None), SimpleNamespace(get_path=lambda: "folder/selected.txt")]

        dialog.get_files.side_effect = get_files
        chooser.on_response(None, 1)

        dialog.get_files.assert_called_once_with()
        dialog.get_file.assert_not_called()
        callback.assert_called_once_with([os.path.normpath("folder/selected.txt")], callback_data)
        self.assertIsNone(self.chooser_type.active_chooser)
        self.assertEqual(chooser.__dict__, {})

    def test_native_cancel_destroys_without_reading_selection(self):
        """Проверяет закрытие при отмене без чтения выбранных путей."""
        chooser = self.make_chooser()
        callback, dialog = chooser.callback, chooser.file_chooser

        chooser.on_response(None, 0)

        dialog.destroy.assert_called_once_with()
        dialog.get_file.assert_not_called()
        dialog.get_files.assert_not_called()
        callback.assert_not_called()
        self.assertIsNone(self.chooser_type.active_chooser)
        self.assertEqual(chooser.__dict__, {})


class ChooserModeTest(ChooserFixture):

    def setUp(self):
        self.parent = SimpleNamespace(widget=object())
        self.gtk.FileDialog = Mock()
        self.gtk.FileChooserNative = Mock()
        self.addCleanup(setattr, self.module["FileChooser"], "active_chooser", None)

    def check_dialog(self, name, method, **kwargs):
        chooser = self.module[name](self.parent, Mock(), **kwargs)
        dialog = self.gtk.FileDialog.return_value
        chooser.present()
        getattr(dialog, method).assert_called_once_with(parent=self.parent.widget, callback=chooser.on_finish)
        self.assertIs(chooser.finish_method, getattr(dialog, method + "_finish"))
        self.gtk.FileChooserNative.assert_not_called()
        return dialog

    def check_native(self, name, expected_action, **kwargs):
        self.gtk.FileDialog.side_effect = AttributeError
        chooser = self.module[name](self.parent, Mock(), **kwargs)
        chooser.present()
        dialog = self.gtk.FileChooserNative.return_value
        self.gtk.FileChooserNative.assert_called_once()
        action = self.gtk.FileChooserNative.call_args.kwargs["action"]
        if dialog.set_action.called:
            action = dialog.set_action.call_args.args[0]
        self.assertEqual(action, expected_action)
        dialog.show.assert_called_once_with()
        return dialog

    def test_open_file(self):
        '''Один файл открывается обычным методом диалога.'''
        self.check_dialog("FileChooser", "open")

    def test_open_many_files(self):
        '''Групповой выбор файлов использует парные методы открытия и завершения.'''
        self.check_dialog("FileChooser", "open_multiple", select_multiple=True)

    def test_open_folder(self):
        '''Выбор папки не вызывает открытие файла.'''
        dialog = self.check_dialog("FolderChooser", "select_folder")
        dialog.open.assert_not_called()

    def test_open_many_folders(self):
        '''Несколько папок выбираются одним вызовом диалога.'''
        self.check_dialog("FolderChooser", "select_multiple_folders", select_multiple=True)

    def test_save_name(self):
        '''Диалог сохранения один раз получает предложенное имя.'''
        dialog = self.check_dialog("FileChooserSave", "save", initial_file="report.txt")
        dialog.set_initial_name.assert_called_once_with("report.txt")

    def test_native_open(self):
        '''Старый интерфейс открывает файл в режиме OPEN.'''
        self.check_native("FileChooser", self.gtk.FileChooserAction.OPEN)

    def test_native_folder(self):
        '''В старом интерфейсе итоговое действие выбирает папку.'''
        self.check_native("FolderChooser", self.gtk.FileChooserAction.SELECT_FOLDER)

    def test_native_save(self):
        '''В старом интерфейсе сохраняется имя и используется действие SAVE.'''
        dialog = self.check_native("FileChooserSave", self.gtk.FileChooserAction.SAVE, initial_file="report.txt")
        dialog.set_current_name.assert_called_once_with("report.txt")
