"""Exercise local viewer routing without a browser or a Revit installation."""

from http.client import HTTPConnection
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from unittest.mock import patch
from revit_records.desktop.webapp import Viewer


class ViewerTests(TestCase):
    def test_open(self):
        with TemporaryDirectory() as folder, Viewer(folder) as server:
            thread = Thread(target=server.loop, daemon=True)
            thread.start()

            def request(path, body=None, **headers):
                with_connection = HTTPConnection(server.host, timeout=5)
                try:
                    with_connection.request(
                        "GET" if body is None else "POST",
                        server.prefix + path,
                        body,
                        headers,
                    )
                    response = with_connection.getresponse()
                    return response.status, response.read()
                finally:
                    with_connection.close()

            origin = {"Origin": "http://" + server.host}
            headers = dict(origin, **{"X-File-Name": "../test.rfa"})
            data = bytes.fromhex("d0cf11e0a1b11ae1")

            def decode(src, out, name):
                self.assertEqual(name, "test.rfa")
                self.assertEqual(src.read_bytes(), data)
                out.mkdir()
                for page in ("index.html", "webgl.html"):
                    (out / page).write_text(page)
                (out / "private.bin").write_bytes(data)

            try:
                self.assertEqual(request("open", data)[0], 403)
                self.assertEqual(request("open", b"bad file", **headers)[0], 400)
                with patch("revit_records.desktop.webapp.run", decode):
                    code, route = request("open", data, **headers)
                self.assertEqual(code, 200)
                page = route.decode()
                self.assertEqual(request(page), (200, b"webgl.html"))
                self.assertEqual(
                    request(page.replace("webgl.html", "private.bin"))[0], 404
                )
                self.assertEqual(len(list(Path(folder).rglob("*.*"))), 2)
            finally:
                request("stop", b"", **origin)
                thread.join(5)
                self.assertFalse(thread.is_alive())
