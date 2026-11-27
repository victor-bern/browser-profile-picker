import unittest

from edge_profile_picker.url_handler import InvalidUrlError, parse_target_url


class ParseTargetUrlTests(unittest.TestCase):
    def test_accepts_https_and_extracts_host(self):
        target = parse_target_url("https://www.example.com/path?q=1#frag")
        self.assertEqual(target.url, "https://www.example.com/path?q=1#frag")
        self.assertEqual(target.host, "www.example.com")
        self.assertEqual(target.display_host, "www.example.com")

    def test_accepts_http_with_port_and_uppercase_scheme(self):
        target = parse_target_url("HTTP://Example.com:8080/")
        self.assertEqual(target.host, "example.com")

    def test_strips_surrounding_whitespace(self):
        self.assertEqual(parse_target_url("  https://example.com  ").url, "https://example.com")

    def test_encodes_inner_spaces(self):
        self.assertEqual(parse_target_url("https://example.com/a b").url, "https://example.com/a%20b")

    def test_decodes_idna_host_for_display(self):
        target = parse_target_url("https://xn--bcher-kva.example/")
        self.assertEqual(target.host, "xn--bcher-kva.example")
        self.assertEqual(target.display_host, "bücher.example")

    def test_rejects_other_schemes(self):
        for url in (
            "file:///etc/passwd",
            "javascript:alert(1)",
            "ftp://example.com",
            "microsoft-edge:https://example.com",
            "data:text/html,hi",
        ):
            with self.subTest(url=url), self.assertRaises(InvalidUrlError):
                parse_target_url(url)

    def test_rejects_values_that_look_like_flags(self):
        for url in ("--user-data-dir=/tmp/x", "-incognito", "--disable-web-security https://a.com"):
            with self.subTest(url=url), self.assertRaises(InvalidUrlError):
                parse_target_url(url)

    def test_rejects_missing_host(self):
        for url in ("https://", "https:///path", "http:example.com"):
            with self.subTest(url=url), self.assertRaises(InvalidUrlError):
                parse_target_url(url)

    def test_rejects_control_characters(self):
        for url in ("https://example.com/\nfoo", "https://example.com/\x00", "https://exa\tmple.com"):
            with self.subTest(url=repr(url)), self.assertRaises(InvalidUrlError):
                parse_target_url(url)

    def test_rejects_invalid_port(self):
        with self.assertRaises(InvalidUrlError):
            parse_target_url("https://example.com:99999/")

    def test_rejects_empty(self):
        with self.assertRaises(InvalidUrlError):
            parse_target_url("   ")


if __name__ == "__main__":
    unittest.main()
