# COPYRIGHT (C) 2026 Nicotine+ Contributors
#
# GNU GENERAL PUBLIC LICENSE
#    Version 3, 29 June 2007

from unittest import TestCase
from unittest.mock import patch

from pynicotine.search import ParsedSearchTerm
from pynicotine.search import Search
from pynicotine.search import SearchRequest


class ParsedSearchTermTest(TestCase):

    def test_phrase_partial_word_and_excluded_word_keep_their_roles(self):
        """Проверяет роли фразы, части слова и исключения."""
        parsed = Search.__new__(Search).sanitize_search_term('"live show" *mix -demo')

        self.assertEqual(parsed.sanitized, '"live show" *mix -demo')
        self.assertEqual(parsed.transmitted, 'live show *mix -demo')
        self.assertEqual(parsed.included_words, ["live show", "mix"])
        self.assertEqual(parsed.excluded_words, ["demo"])

    def test_parsed_term_can_still_be_unpacked(self):
        """Проверяет совместимость распаковки запроса."""
        parsed = Search.__new__(Search).sanitize_search_term("  artist! -demo  ")
        sanitized, transmitted, included, excluded = parsed

        self.assertEqual((sanitized, transmitted, included, excluded), ("artist -demo", "artist -demo",
                                                                          ["artist"], ["demo"]))

    def test_request_consumes_the_named_group(self):
        """Проверяет передачу именованных полей в запрос."""
        with patch("pynicotine.search.events") as events:
            search = Search()
            request = search.add_search('"live show" *mix -demo', mode="global", is_ignored=True)

        self.assertEqual(request.term, '"live show" *mix -demo')
        self.assertEqual(request.term_sanitized, '"live show" *mix -demo')
        self.assertEqual(request.term_transmitted, 'live show *mix -demo')
        self.assertEqual(request.included_words, ["live show", "mix"])
        self.assertEqual(request.excluded_words, ["demo"])
        self.assertIs(search.searches[search.token], request)
        events.emit.assert_not_called()

    def test_existing_request_arguments_still_work(self):
        """Проверяет совместимость прежних аргументов."""
        request = SearchRequest(7, "raw", "sanitized", "sent", ["include"], ["exclude"], "rooms")

        self.assertEqual(request.mode, "rooms")
        self.assertEqual(
            ParsedSearchTerm("sanitized", "sent", ["include"], ["exclude"]),
            (request.term_sanitized, request.term_transmitted, request.included_words, request.excluded_words),
        )
