from unittest import TestCase

from pynicotine.gtkgui.userbrowsesearch import FolderBrowseSearch


class BrowseSearchTest(TestCase):
    def setUp(self):
        self.search = FolderBrowseSearch()
        self.search.update_query("Music")

    def test_advancing_wraps_in_both_directions(self):
        """Проверяет циклический переход в обе стороны."""
        self.search.add_match("Studio")
        self.search.add_match("Live")
        self.search.reverse_matches()
        self.assertEqual(self.search.current_folder(), "Live")

        self.search.advance(reverse=True)
        self.assertEqual(self.search.current_folder(), "Studio")

        self.search.advance()
        self.assertEqual(self.search.current_folder(), "Live")

    def test_case_only_changes_keep_the_current_cursor(self):
        """Проверяет сохранение позиции при смене регистра."""
        self.search.add_match("Live")
        self.search.add_match("Studio")
        self.search.advance()

        self.assertFalse(self.search.update_query("MUSIC"))
        self.assertEqual(self.search.current_folder(), "Studio")

    def test_changing_query_clears_previous_matches(self):
        """Проверяет очистку совпадений при новом запросе."""
        self.search.add_match("Live")
        self.search.advance()

        self.assertTrue(self.search.update_query("Studio"))
        self.assertIsNone(self.search.current_folder())
        self.search.advance(reverse=True)

        self.search.add_match("")
        self.assertEqual(self.search.current_folder(), "")

    def test_rebuilding_matches_keeps_the_query_and_resets_the_cursor(self):
        """Проверяет сброс позиции при повторном построении списка."""
        self.search.add_match("Live")
        self.search.add_match("Studio")
        self.search.advance()
        self.search.clear_matches()

        self.assertEqual(self.search.query, "music")
        self.assertIsNone(self.search.current_folder())
        self.search.add_match("Jazz")
        self.assertEqual(self.search.current_folder(), "Jazz")
