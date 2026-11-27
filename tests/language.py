import unittest

from edge_profile_picker import i18n


def use_language(test_case: unittest.TestCase, language: str) -> None:
    previous = i18n.current_language()
    i18n.set_language(language)
    test_case.addCleanup(i18n.set_language, previous)
