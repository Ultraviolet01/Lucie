import unittest

import httpx

from luice.research.fetch import SafeFetcher
from luice.research.pages import Researcher, parse_page, short_url

HOME = """<html><head><title> Acme  Robotics </title><meta name="description" content="Robots for small farms in Africa"></head>
<body><nav><a href="/pricing">Pricing</a><p>Menu text that should be skipped entirely here</p></nav>
<h1>We build farm robots that save water</h1><p>Our robots help smallholder farmers plant and weed more cheaply.</p>
<a href="/about-us">About</a><a href="/products/weeder">Weeder</a><a href="https://twitter.com/acme">Twitter</a>
<a href="/careers">Jobs</a><script>var secret = "do not read this";</script><footer><p>Footer text that is also skipped from reading</p></footer></body></html>"""

ABOUT = "<html><body><p>Acme was founded in 2021 by two agronomists in Kano.</p></body></html>"


def researcher(pages):
    def handler(req):
        path = req.url.path
        body = pages.get(req.headers["host"] + path)
        return httpx.Response(200, text=body, headers={"content-type": "text/html"}) if body else httpx.Response(404)
    return Researcher(SafeFetcher(resolve=lambda h: ["93.184.216.34"], transport=httpx.MockTransport(handler)))


class PagesTest(unittest.TestCase):
    def test_parse_keeps_only_readable_text(self):
        page = parse_page("https://acme.example/", HOME)
        self.assertEqual(page.title, "Acme Robotics")
        self.assertIn("Robots for small farms in Africa", page.text)
        self.assertIn("farm robots that save water", page.text)
        for gone in ("Menu text", "do not read", "Footer text"):
            self.assertNotIn(gone, page.text)
        self.assertEqual(page.outside, [("https://twitter.com/acme", "Twitter")])
        self.assertIn("https://acme.example/about-us", page.links)

    def test_page_without_text_is_none(self):
        self.assertIsNone(parse_page("https://a.example/", "<html><body><div>short</div></body></html>"))

    def test_short_url(self):
        self.assertEqual(short_url("https://www.acme.example/about/"), "acme.example/about")


class ResearchTest(unittest.IsolatedAsyncioTestCase):
    async def test_reads_home_and_the_sections_it_links_to(self):
        r = researcher({"acme.example/": HOME, "acme.example/about-us": ABOUT})
        found = await r.read("https://acme.example/", None)
        self.assertEqual([p.section for p in found.pages], ["home", "about"])  # /products/weeder and /careers 404
        self.assertIn("founded in 2021", found.text)
        self.assertEqual(found.read_list(), "acme.example, acme.example/about-us")

    async def test_unreadable_site_is_reported_not_invented(self):
        found = await researcher({}).read("https://nope.example/", None)
        self.assertEqual((found.pages, found.failed), ([], ["https://nope.example/"]))

    async def test_listing_page_is_kept_apart_from_site_pages(self):
        r = researcher({"acme.example/": HOME, "jobs.example/1": "<html><body><p>Junior agronomist wanted for field trials.</p></body></html>"})
        found = await r.read("https://acme.example/", "https://jobs.example/1")
        self.assertEqual([p.section for p in found.pages][-1], "listing")
        self.assertEqual(len(found.site_pages), 1)

    async def test_find_site_by_company_name(self):
        r = researcher({"jobs.example/1": "<html><body><p>We are hiring a product designer to join the team.</p><a href='https://www.acmerobotics.example/'>Our site</a>"
                                          "<a href='https://linkedin.com/company/acme'>LinkedIn</a></body></html>"})
        self.assertEqual(await r.find_site("Acme Robotics Inc", "see acmerobotics.com for more"), "https://acmerobotics.com")
        self.assertEqual(await r.find_site("Acme Robotics", "", "https://jobs.example/1"), "https://acmerobotics.example")
        self.assertIsNone(await r.find_site("Acme Robotics", "apply at https://linkedin.com/jobs/1"))
        self.assertIsNone(await r.find_site("AB", "ab.example"))  # name too short to match safely


if __name__ == "__main__":
    unittest.main()


PRODUCT = """<html><body><p>Our products help farms of every size.</p>
<a href="/products/weeder/field-trials">Field trials</a><a href="/products/weeder/pricing-plans">Pricing</a>
<a href="https://other.example/products/x">Elsewhere</a><a href="/products/logo.png">Logo</a></body></html>"""
TRIALS = "<html><body><p>The Weeder cut weeding time by 40 percent across 120 farms in Kano.</p></body></html>"


class DeepResearchTest(unittest.IsolatedAsyncioTestCase):
    async def test_follows_links_one_step_into_specific_pages_on_the_same_site(self):
        home = HOME.replace('<a href="/products/weeder">Weeder</a>', '<a href="/products">Products</a>')
        r = researcher({"acme.example/": home, "acme.example/about-us": ABOUT, "acme.example/products": PRODUCT,
                        "acme.example/products/weeder/field-trials": TRIALS})
        found = await r.read("https://acme.example/", None)
        sections = [p.section for p in found.pages]
        self.assertEqual(sections, ["home", "about", "product", "product detail"])
        self.assertIn("40 percent across 120 farms", found.text)
        urls = [p.url for p in found.pages]
        self.assertFalse(any("other.example" in u or u.endswith(".png") for u in urls))
        self.assertEqual(len(urls), len(set(urls)))   # no page is read twice
