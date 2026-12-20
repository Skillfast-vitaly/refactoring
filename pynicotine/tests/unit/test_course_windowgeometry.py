import unittest
from unittest.mock import Mock, sentinel

from pynicotine.gtkgui.widgets.windowgeometry import WindowGeometry


class WindowGeometryTest(unittest.TestCase):

    def setUp(self):
        self.settings = {"width": 800, "height": 600, "xposition": -1, "yposition": -1, "maximized": False}
        self.geometry = WindowGeometry(self.settings)
        self.window = Mock(spec=("get_width", "get_height", "get_position", "is_maximized"))
        self.widget = Mock(spec=("set_default_size", "set_position", "move", "maximize"))

    def test_restores_saved_size(self):
        """Проверяет восстановление размера окна."""
        self.geometry.restore_size(self.widget, isolated_mode=False)
        self.widget.set_default_size.assert_called_once_with(width=800, height=600)

    def test_isolated_mode_restores_zero_size(self):
        """Проверяет нулевой размер в изолированном режиме."""
        self.geometry.restore_size(self.widget, isolated_mode=True)
        self.widget.set_default_size.assert_called_once_with(width=0, height=0)

    def test_unset_position_centers_the_window(self):
        """Проверяет центрирование при отсутствии позиции."""
        self.geometry.restore_position(self.widget, sentinel.center)
        self.widget.set_position.assert_called_once_with(sentinel.center)
        self.widget.move.assert_not_called()

    def test_restores_existing_position(self):
        """Проверяет восстановление сохранённой позиции."""
        self.settings.update(xposition=20, yposition=40)
        self.geometry.restore_position(self.widget, sentinel.center)
        self.widget.move.assert_called_once_with(20, 40)
        self.widget.set_position.assert_not_called()

    def test_restores_maximized_or_isolated_mode(self):
        """Проверяет развёрнутый и изолированный режимы."""
        for saved, isolated, expected in ((True, False, 1), (False, True, 1), (False, False, 0)):
            with self.subTest(saved=saved, isolated=isolated):
                self.settings["maximized"] = saved
                self.widget.reset_mock()
                self.geometry.restore_maximized(self.widget, isolated_mode=isolated)
                self.assertEqual(self.widget.maximize.call_count, expected)

    def test_saving_maximized_preserves_previous_geometry(self):
        """Проверяет сохранение прежней геометрии развёрнутого окна."""
        expected = {**self.settings, "maximized": True}
        self.window.is_maximized.return_value = True

        self.geometry.save(self.window)

        self.assertEqual(self.settings, expected)
        self.window.get_width.assert_not_called()
        self.window.get_height.assert_not_called()
        self.window.get_position.assert_not_called()

    def test_invalid_size_preserves_previous_geometry(self):
        """Проверяет сохранение прежней геометрии при недопустимом размере."""
        self.settings["maximized"] = True
        expected = {**self.settings, "maximized": False}
        self.window.is_maximized.return_value = False
        self.window.get_width.return_value = 0
        self.window.get_height.return_value = 480

        self.geometry.save(self.window)

        self.assertEqual(self.settings, expected)
        self.window.get_position.assert_not_called()

    def test_saves_size_when_position_is_unavailable(self):
        """Проверяет запись размера без доступной позиции."""
        self.window.is_maximized.return_value = False
        self.window.get_width.return_value = 640
        self.window.get_height.return_value = 480
        self.window.get_position.return_value = None

        self.geometry.save(self.window)

        self.assertEqual(self.settings, {
            "width": 640, "height": 480, "xposition": -1, "yposition": -1, "maximized": False
        })

    def test_saves_size_and_position_together(self):
        """Проверяет совместную запись размера и позиции."""
        self.window.is_maximized.return_value = False
        self.window.get_width.return_value = 640
        self.window.get_height.return_value = 480
        self.window.get_position.return_value = (10, 40)

        self.geometry.save(self.window)

        self.assertEqual(self.settings, {
            "width": 640, "height": 480, "xposition": 10, "yposition": 40, "maximized": False
        })
