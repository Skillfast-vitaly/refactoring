from unittest import TestCase

from pynicotine.userbrowse import BrowsedUser
from pynicotine.userbrowse import UserBrowse


class BrowseMatchingTest(TestCase):
    def setUp(self):
        self.browsed_user = BrowsedUser("alice")
        self.browsed_user.public_folders.update({
            "Music": ["public.mp3"],
            "Music\\Live": ["live.mp3"],
            "Musicology": ["other.mp3"],
        })
        self.browsed_user.private_folders.update({
            "Music": ["private.mp3"],
            "Music\\Studio": ["studio.mp3"],
        })

    def test_exact_match_uses_public_share_first(self):
        """Проверяет приоритет открытой папки при точном совпадении."""
        matches = self.browsed_user.iter_matching_folders("Music")
        self.assertEqual(list(matches), [("Music", ["public.mp3"])])

    def test_recursive_match_keeps_traversal_order_and_path_boundary(self):
        """Проверяет порядок обхода и границы путей."""
        matches = self.browsed_user.iter_matching_folders("Music", recurse=True)
        self.assertEqual(list(matches), [
            ("Music", ["public.mp3"]),
            ("Music\\Live", ["live.mp3"]),
            ("Music", ["private.mp3"]),
            ("Music\\Studio", ["studio.mp3"]),
        ])

    def test_legacy_entry_point_matches_private_folders(self):
        """Проверяет поиск закрытых папок через прежнюю точку входа."""
        service = UserBrowse.__new__(UserBrowse)
        matches = service.iter_matching_folders("Music\\Studio", self.browsed_user)
        self.assertEqual(list(matches), [("Music\\Studio", ["studio.mp3"])])
