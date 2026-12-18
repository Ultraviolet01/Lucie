import unittest

import httpx

from luice.research.fetch import SafeFetcher, is_public

PUBLIC = "93.184.216.34"


def fetcher(handler, table=None):
    resolve = lambda host: (table or {}).get(host, [PUBLIC])  # noqa: E731
    return SafeFetcher(resolve=resolve, transport=httpx.MockTransport(handler))


def page(text="<html><body><p>Hello world</p></body></html>"):
    return httpx.Response(200, text=text, headers={"content-type": "text/html; charset=utf-8"})


class AddressTest(unittest.TestCase):
    def test_public_and_private(self):
        for ok in ("93.184.216.34", "2606:2800:220:1:248:1893:25c8:1946"):
            self.assertTrue(is_public(ok), ok)
        for bad in ("127.0.0.1", "10.0.0.5", "192.168.1.1", "169.254.169.254", "::1", "fe80::1%eth0",
                    "::ffff:127.0.0.1", "0.0.0.0", "224.0.0.1", "100.64.0.1"):
            self.assertFalse(is_public(bad), bad)


class FetchTest(unittest.IsolatedAsyncioTestCase):
    async def test_connects_to_the_checked_address_with_the_real_host_name(self):
        seen = []

        def handler(req):
            seen.append((req.url.host, req.headers["host"], req.extensions.get("sni_hostname")))
            return page()

        got = await fetcher(handler).get("https://acme.example/about")
        self.assertEqual(got.url, "https://acme.example/about")
        self.assertIn("Hello world", got.html)
        self.assertEqual(seen, [(PUBLIC, "acme.example", "acme.example")])

    async def test_refuses_what_it_should(self):
        f = fetcher(lambda r: page(), {"internal.example": ["10.0.0.1"], "mixed.example": [PUBLIC, "127.0.0.1"], "gone.example": []})
        for url in ("ftp://a.example/x", "http://user:pw@a.example/", "http://a.example:8080/", "http://[::1]/",
                    "http://127.0.0.1/", "http://internal.example/", "http://mixed.example/", "http://gone.example/",
                    "http://a.example:99999/", "file:///etc/passwd", "not a url"):
            self.assertIsNone(await f.get(url), url)

    async def test_every_redirect_is_checked(self):
        def handler(req):
            return httpx.Response(302, headers={"location": "http://internal.example/secret"})

        self.assertIsNone(await fetcher(handler, {"internal.example": ["192.168.0.9"]}).get("http://a.example/"))

    async def test_redirects_are_followed_and_limited(self):
        def handler(req):
            if req.headers["host"] == "a.example":
                return httpx.Response(301, headers={"location": "https://b.example/home"})
            return page()

        self.assertEqual((await fetcher(handler).get("http://a.example/")).url, "https://b.example/home")
        loop = fetcher(lambda r: httpx.Response(302, headers={"location": "/again"}))
        self.assertIsNone(await loop.get("http://a.example/"))

    async def test_only_html_and_ok_status_and_size_cap(self):
        f = fetcher(lambda r: httpx.Response(200, content=b"%PDF", headers={"content-type": "application/pdf"}))
        self.assertIsNone(await f.get("http://a.example/"))
        self.assertIsNone(await fetcher(lambda r: httpx.Response(404)).get("http://a.example/"))
        big = await fetcher(lambda r: page("x" * 900_000)).get("http://a.example/")
        self.assertEqual(len(big.html), 400_000)

    async def test_network_errors_give_none(self):
        def handler(req):
            raise httpx.ConnectTimeout("slow")

        self.assertIsNone(await fetcher(handler).get("http://a.example/"))


if __name__ == "__main__":
    unittest.main()
