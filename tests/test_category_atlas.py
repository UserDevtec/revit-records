"""Check the published atlas without Revit or private fixture directories."""

import unittest
from tools.gallery.build_atlas import DEST, read


class CategoryAtlasTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        page = DEST / "Atlas.html"
        scene = read(page)
        cls.cards = read(page, "info")["catalog"]
        cls.rows = {r["id"]: r for r in scene["candidates"]}
        cls.drawn = set(map(int, scene["meshes"]))

    def test_pumps_and_review(self):
        pumps = [
            c
            for c in self.cards
            if c["section"] == "Networks" and c["title"].startswith("Pump Set ")
        ]
        self.assertEqual(len(pumps), 5)
        self.assertEqual(len({i for c in pumps for i in c["ids"]}), 10)
        review = [c for c in self.cards if c["section"] == "Review"]
        self.assertEqual(len(review), 5)
        for card in review:
            self.assertIn("mm", card["note"])
            self.assertIn("%", card["note"])
            for i in card["ids"]:
                self.assertEqual(self.rows[i]["comparison"], "different")
                self.assertIn(i, self.drawn)

    def test_gallery_reaches_every_object(self):
        self.assertEqual(
            {i for c in self.cards for i in c["ids"]}
            | {c["owner"] for c in self.cards if "owner" in c},
            set(self.rows),
        )
        for card in self.cards:
            ids = set(card["ids"])
            self.assertTrue(ids and set(card["preview"]) <= ids)
            if card["records"]:
                self.assertTrue(ids.isdisjoint(self.drawn))
            else:
                self.assertTrue(ids <= self.drawn)

    def test_placements(self):
        pairs = [
            c for c in self.cards if c["section"] == "Components" and len(c["ids"]) == 2
        ]
        self.assertGreaterEqual(len(pairs), 64)
        for card in pairs:
            a, b = [self.rows[i] for i in card["ids"]]
            self.assertEqual(a["category_id"], b["category_id"])
            self.assertNotEqual(a["source_element_id"], b["source_element_id"])
            self.assertEqual({a["comparison"], b["comparison"]}, {"matched"})

    def test_categories(self):
        categories = {r.get("category_id") for r in self.rows.values()} - {None}
        drawn = {self.rows[i].get("category_id") for i in self.drawn} - {None}
        self.assertGreaterEqual(len(categories), 129)
        self.assertGreaterEqual(len(drawn), 116)
        self.assertIn(-2009030, drawn)

    def test_networks_and_library(self):
        members = set()
        diagrams = set()
        library = set()
        for c in self.cards:
            if "owner" in c:
                group = self.rows[c["owner"]]
                self.assertEqual(group["member_ids"], c["ids"])
                members.add(group["category_id"])
            if c.get("diagram"):
                diagrams.update(self.rows[i]["category_id"] for i in c["ids"])
                self.assertTrue(c["records"])
            if c["section"] == "Library" or "owner" in c:
                for i in c["ids"]:
                    self.assertEqual(self.rows[i]["comparison"], "matched")
                    if c["section"] == "Library":
                        library.add(self.rows[i]["category_id"])
        self.assertGreaterEqual(len(library), 31)
        self.assertEqual(len(members), 4)
        self.assertEqual(len(diagrams), 9)
        all_ids = {r.get("category_id") for r in self.rows.values()}
        direct = {self.rows[i].get("category_id") for i in self.drawn}
        self.assertEqual(all_ids - direct - members - diagrams, {-2010001})
