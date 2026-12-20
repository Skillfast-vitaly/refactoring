import re
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from pynicotine import downloads
from pynicotine.downloadfilter import build_download_filter
from pynicotine.downloads import Downloads


class DownloadFilterTest(TestCase):
    def test_wildcard_escapes_other_regex_characters(self):
        """Проверяет экранирование специальных символов шаблона."""
        rules = [("a+b*.flac", True)]
        pattern, errors, composite_error = build_download_filter(rules, lambda item, _pattern: item is rules[-1])

        self.assertEqual(pattern, r"(\\(a\+b.*\.flac)$)")
        self.assertEqual(errors, {})
        self.assertIsNone(composite_error)
        self.assertIsNotNone(re.search(pattern, r"album\a+b-track.flac"))
        self.assertIsNone(re.search(pattern, r"album\ab-track.flac"))

    def test_editor_preserves_its_comparison_with_the_last_raw_key(self):
        """Проверяет сравнение с последним ключом редактора."""
        raw_last_key = "*.flac"
        pattern, errors, composite_error = build_download_filter(
            ((raw_last_key, True),), lambda _item, expression: expression == raw_last_key
        )

        self.assertEqual(pattern, r"(\\(.*\.flac|)$)")
        self.assertEqual(errors, {})
        self.assertIsNone(composite_error)

    def test_invalid_last_filter_retains_the_existing_delimiter(self):
        """Проверяет разделитель после ошибочного последнего фильтра."""
        rules = [("valid", False), ("[", False)]
        pattern, errors, composite_error = build_download_filter(rules, lambda item, _pattern: item is rules[-1])

        self.assertEqual(pattern, r"(\\(valid|)$)")
        self.assertEqual(list(errors), ["["])
        self.assertIsInstance(errors["["], re.error)
        self.assertIsNone(composite_error)

    def test_shared_named_groups_fail_only_in_combination(self):
        """Проверяет конфликт именованных групп при объединении выражений."""
        rules = [("(?P<track>a)", False), ("(?P<track>b)", False)]
        _, errors, composite_error = build_download_filter(rules, lambda item, _pattern: item is rules[-1])

        self.assertEqual(errors, {})
        self.assertIsInstance(composite_error, re.error)

    def test_disabling_filters_clears_the_pattern_without_a_diagnostic(self):
        """Проверяет очистку отключённого фильтра без диагностики."""
        options = {"enablefilters": False, "downloadregexp": "stale", "downloadfilters": [("[", False)]}
        controller = SimpleNamespace(_download_filter_regex=re.compile("stale"))
        config = SimpleNamespace(sections={"transfers": options})

        with patch.object(downloads, "config", config), patch.object(downloads, "log") as log:
            Downloads.update_download_filters(controller)

        self.assertEqual(options["downloadregexp"], "")
        self.assertIsNone(controller._download_filter_regex)
        log.add.assert_not_called()

    def test_downloads_sorts_and_matches_filters_case_insensitively(self):
        """Проверяет порядок фильтров и сопоставление имени файла без учёта регистра."""
        options = {
            "enablefilters": True,
            "downloadregexp": "",
            "downloadfilters": [("z", False), ("*.flac", True)]
        }
        controller = SimpleNamespace(_download_filter_regex=None)
        config = SimpleNamespace(sections={"transfers": options})

        with patch.object(downloads, "config", config), patch.object(downloads, "log") as log:
            Downloads.update_download_filters(controller)

        self.assertEqual(options["downloadregexp"], r"(\\(.*\.flac|z)$)")
        self.assertIsNotNone(controller._download_filter_regex.search(r"album\TRACK.FLAC"))
        log.add.assert_not_called()

    def test_downloads_reports_a_bad_filter_but_keeps_valid_ones(self):
        """Проверяет сохранение исправных фильтров при ошибке одного."""
        options = {"enablefilters": True, "downloadregexp": "", "downloadfilters": [("[", False), ("a", False)]}
        controller = SimpleNamespace(_download_filter_regex=None)
        config = SimpleNamespace(sections={"transfers": options})

        with patch.object(downloads, "config", config), patch.object(downloads, "log") as log:
            Downloads.update_download_filters(controller)

        self.assertEqual(options["downloadregexp"], r"(\\(a)$)")
        self.assertIsNotNone(controller._download_filter_regex.search(r"album\a"))
        log.add.assert_called_once()
        template, diagnostic = log.add.call_args.args
        self.assertIn("Download filters failed", template)
        self.assertEqual(diagnostic["num"], 1)
        self.assertIn("Filter: [ Error:", diagnostic["error"])

    def test_composite_error_disables_the_filter(self):
        """Проверяет отключение фильтра после ошибки объединения."""
        options = {
            "enablefilters": True,
            "downloadregexp": "stale",
            "downloadfilters": [("(?P<track>a)", False), ("(?P<track>b)", False)]
        }
        controller = SimpleNamespace(_download_filter_regex=re.compile("stale"))
        config = SimpleNamespace(sections={"transfers": options})

        with patch.object(downloads, "config", config), patch.object(downloads, "log", Mock()) as log:
            Downloads.update_download_filters(controller)

        self.assertEqual(options["downloadregexp"], "")
        self.assertIsNone(controller._download_filter_regex)
        log.add.assert_called_once()
        template, error = log.add.call_args.args
        self.assertIn("Download Filter failed", template)
        self.assertIsInstance(error, re.error)
