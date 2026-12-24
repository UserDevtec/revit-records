"""Exercise the actual sample catalog under a GitHub Pages project subpath."""

import json
from pathlib import Path
from runpy import run_path
from shutil import copyfile
import tempfile
import unittest
from urllib.parse import urljoin

ROOT = Path(__file__).resolve().parents[1]
routes = run_path(str(ROOT / "site/routes.py"))


class SiteRoutes(unittest.TestCase):
    def test_direct_links(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            copyfile(ROOT / "site/index.html", out / "index.html")
            copyfile(ROOT / "site/app.js", out / "app.js")
            for demo in routes["DEMOS"]:
                if demo in ("Plate", "Pivot", "Support", "Reach"):
                    module = "pivot" if demo == "Reach" else demo.lower()
                    build = run_path(str(ROOT / "site" / (module + ".py")))["build_" + module]
                    kwargs = {"reach": True} if demo == "Reach" else {}
                    template = ROOT / "revit_records/reports/templates/webgl.html"
                    (out / (demo + ".html")).write_text(
                        build(template.read_text(encoding="utf8"), **kwargs), encoding="utf8"
                    )
                    continue
                path = next(
                    p / (demo + ".html")
                    for p in [ROOT / "site", *(ROOT / "examples").iterdir()]
                    if (p / (demo + ".html")).is_file()
                )
                copyfile(path, out / path.name)
            routes["build_routes"](out)
            data = json.loads(
                (out / "routes.js")
                .read_text(encoding="utf8")
                .split("=", 1)[1]
                .strip()[:-1]
            )
            self.assertEqual(
                data["atlas/networks/pump-set-3"], ["Atlas", "Networks", "Pump Set 3"]
            )
            self.assertEqual(data["steel-joints/twelve-bolts"][2], "Twelve bolts")
            self.assertIn("view-filters/clash-review", data)
            self.assertEqual(data["parametric-plate"][0], "Plate")
            self.assertEqual(data["rotating-reference-line"][0], "Pivot")
            self.assertEqual(data["multiple-solutions"][0], "Reach")
            self.assertEqual(data["reference-dimensions"][0], "Rail")
            self.assertEqual(data["adjustable-support"][0], "Support")
            self.assertEqual(
                data["drawing-set/schedules/wall-lengths"],
                ["DrawingSet", "Schedules", "Wall lengths"],
            )
            from xml.etree import ElementTree as ET

            sitemap = ET.parse(out / "sitemap.xml")
            urls = [node.text for node in sitemap.findall(".//{*}loc")]
            self.assertEqual(len(urls), len(data) + 2)
            self.assertEqual(len(set(urls)), len(urls))
            self.assertFalse(any(url.endswith("/local/") for url in urls))
            self.assertIn(
                "noindex", (out / "local/index.html").read_text(encoding="utf8")
            )
            directory = (out / "examples/index.html").read_text(encoding="utf8")
            self.assertGreater((out / "preview.png").stat().st_size, 1000)
            titles = set()
            for path in data:
                html = (out / path / "index.html").read_text(encoding="utf8")
                self.assertIn(f'href="{path}/"', directory)
                self.assertIn(
                    f'rel="canonical" href="https://userdevtec.github.io/revit-records/{path}/"',
                    html,
                )
                self.assertIn('name="description"', html)
                self.assertEqual(html.count("<h1 "), 1)
                titles.add(html.split("<title>")[1].split("</title>")[0])
                json.loads(
                    html.split('type="application/ld+json">')[1].split("</script>")[0]
                )
            self.assertEqual(len(titles), len(data))
            menu = (out / "index.html").read_text(encoding="utf8")
            self.assertEqual(menu.count("<a data-detail "), 6)
            for slug in (
                "d01-facade-base",
                "d02-window-sill",
                "d03-roof-parapet",
                "d04-window-head",
                "d05-floor-edge",
                "d06-terrace-threshold",
            ):
                key = "construction-details/" + slug
                self.assertIn(f'<a data-detail href="{key}/">{data[key][2]}</a>', menu)
            self.assertEqual(len(data), len(set(map(tuple, data.values()))))
            for key in [*data, "local"]:
                self.assertRegex(key, r"^[a-z0-9-]+(?:/[a-z0-9-]+)*$")
                page = (out / key / "index.html").read_text(encoding="utf8")
                base = page.split('<base href="', 1)[1].split('"', 1)[0]
                self.assertEqual(
                    urljoin("/revit-records/" + key + "/", base), "/revit-records/"
                )
                self.assertIn("app.js?v=", page)
                self.assertIn("routes.js?v=", page)
                self.assertEqual(page.count("<a data-demo="), len(routes["DEMOS"]))

    def test_empty_slug(self):
        with self.assertRaises(ValueError):
            routes["slug"]("...")
