from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from fetch_article import APPROVED_ARTICLES, CHROME_HOST, LICENSE_URL, RSS_URL, SITES, extract_article, fetch_pages, inspect_rss, download


class ArticleTests(unittest.TestCase):
    url = next(iter(APPROVED_ARTICLES))

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(patch.stopall)
        patch("fetch_article.REQUEST_LOCK_PATH", Path(folder.name) / "fetch.lock").start()

    def sample_html(self):
        return (f'<h1 class="post__title">Title</h1><article class="post">'
                f'<p>{"Verified article fact. " * 8}</p><nav>menu</nav><aside>ad</aside><pre>code</pre>'
                f'<section class="about"><p>author bio</p></section></article>'
                f'<footer><a href="{LICENSE_URL}">CC BY-SA</a></footer>').encode()

    def test_extract_only_article_prose_and_require_license(self):
        article = extract_article(self.url, self.sample_html())
        self.assertEqual(article.title, "Title")
        self.assertIn("Verified article fact", article.text)
        for excluded in ("menu", "ad", "code", "author bio"):
            self.assertNotIn(excluded, article.text)
        with self.assertRaisesRegex(ValueError, "ライセンス"):
            extract_article(self.url, self.sample_html().replace(LICENSE_URL.encode(), b"https://example.com"))

    def test_unapproved_url_never_opens_network(self):
        with patch("fetch_article.requests.Session") as session:
            for urls in (["http://127.0.0.1/"], ["https://hacks.mozilla.org.evil.com/"], [self.url, self.url]):
                with self.assertRaises(ValueError):
                    fetch_pages(urls)
            session.assert_not_called()

    def test_chrome_article_uses_own_robots_license_and_body(self):
        url = f"{CHROME_HOST}/blog/gemini-nano-cpu-support"
        license_url = SITES[CHROME_HOST].license_url
        html = (f'<h1 class="devsite-page-title">Title<span data-nosnippet>Save</span></h1>'
                f'<p>Outside body</p><div class="devsite-article-body"><div class="dcc-authors"><p>Author links</p></div>'
                f'<p class="wd-pubdates">Metadata date</p><p>{"Verified fact. " * 10}</p>'
                f'<p>License notice <a href="{license_url}">CC BY</a></p></div>').encode()
        with patch("fetch_article.download", side_effect=[b"User-agent: *\nDisallow:\n", html]) as get, patch("fetch_article.sleep"):
            page, = fetch_pages([url])
            self.assertEqual(get.call_args_list[0].args[1], f"{CHROME_HOST}/robots.txt")
        article = extract_article(url, page)
        self.assertEqual((article.company, article.title, article.license_url), ("Google", "Title", license_url))
        self.assertNotIn("Outside body", article.text)
        self.assertNotIn("License notice", article.text)
        self.assertNotIn("Author links", article.text)
        self.assertNotIn("Metadata date", article.text)
        with self.assertRaisesRegex(ValueError, "利用制限"):
            extract_article(url, b'<meta name="robots" content="noai">' + page)

    def test_robots_disallows_and_crawl_delay(self):
        robots = b"User-agent: *\nDisallow: /2026/\n"
        with patch("fetch_article.download", return_value=robots) as get, self.assertRaises(ValueError):
            fetch_pages([self.url])
        get.assert_called_once()
        with patch("fetch_article.download", side_effect=[b"Crawl-delay: 12\nUser-agent: *\nDisallow:\n", self.sample_html()]), patch("fetch_article.sleep") as wait, patch("fetch_article.monotonic", return_value=1000):
            self.assertEqual(fetch_pages([self.url]), [self.sample_html()])
            self.assertEqual(wait.call_args.args[0], 12)

    def test_http_error_and_redirect_are_not_retried(self):
        session = MagicMock()
        response = session.get.return_value.__enter__.return_value
        for status in (302, 403, 429):
            response.status_code = status
            session.reset_mock()
            with self.subTest(status=status), self.assertRaisesRegex(ValueError, str(status)):
                download(session, self.url, {"text/html"})
            session.get.assert_called_once()
            self.assertFalse(session.get.call_args.kwargs["allow_redirects"])

    def test_rss_field_counts_only(self):
        payload = b'<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/"><channel><title>x</title><item><title>T</title><description>summary</description><content:encoded>body</content:encoded></item></channel></rss>'
        self.assertEqual(inspect_rss(payload), {"記事数": 1, "概要あり": 1, "本文用フィールドあり": 1})
        with self.assertRaises(ValueError):
            inspect_rss(b'<!DOCTYPE rss><rss/>')


if __name__ == "__main__":
    unittest.main()
