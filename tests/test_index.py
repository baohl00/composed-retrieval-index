import json, pathlib, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import bibtex, classify, update  # noqa: E402


class Index(unittest.TestCase):
    def test_labels(self):
        f = lambda t, a="": (lambda x: (x["training"], x["method"]))(classify.labels(t, a))
        self.assertEqual(f("A survey on composed image retrieval"), ("resource", "survey"))
        self.assertEqual(f("X: Zero-shot CIR", "We learn a textual inversion network that maps an image to a pseudo-word."), ("zeroshot", "inversion"))
        self.assertEqual(f("X: Training-free CIR", "An LLM edits the caption of the reference image."), ("trainingfree", "caption"))
        self.assertEqual(classify.labels("Composed video retrieval with X", "")["task"], "video")
        self.assertEqual(classify.labels("Momentum for composed image retrieval", "")["task"], "image")

    def test_relevance(self):
        self.assertTrue(classify.relevant("Composed Image Retrieval with X", ""))
        self.assertFalse(classify.relevant("Informal Data Transformation Considered Harmful", "We study queries."))

    def test_bibtex(self):
        b = bibtex.entry({"title": "The Big & Small of CIR", "authors": ["Gül Varol", "Anton van den Hengel"], "year": 2024, "arxiv": "2401.00001"})
        self.assertTrue(b.startswith("@article{varol2024big,"))
        self.assertIn(r"Big \& Small", b)
        self.assertIn("Varol, Gül and van den Hengel, Anton", b)
        self.assertIn("arXiv preprint arXiv:2401.00001", b)

    def test_merge_preprint_with_published(self):
        a = {"id": "2401.1", "arxiv": "2401.1", "title": "Foo: Composed Image Retrieval", "authors": ["A Bee", "C Dee"], "date": "2024-01-01"}
        c = {"id": "10.1/x", "doi": "10.1/x", "title": "Foo: composed image retrieval", "authors": ["A. Bee", "C. Dee"], "date": "2024-06-01",
             "pub": {"name": "V", "short": "V", "kind": "proceedings"}}
        m = update.merge({"a": a, "c": c})
        self.assertEqual((len(m), m[0]["doi"], m[0]["date"]), (1, "10.1/x", "2024-01-01"))

    def test_venue_from_comment(self):
        v = lambda c: update.comment_venue({"comment": c, "date": "2025-03-01"})
        self.assertEqual(v("Accepted to CVPR 2025")["short"], "CVPR")
        self.assertIsNone(v("Submitted to CVPR 2026"))
        self.assertIsNone(v("12 pages"))

    def test_data(self):
        P = json.loads((ROOT / "data/papers.json").read_text())["papers"]
        self.assertEqual(len({p["id"] for p in P}), len(P))
        keys = [p["bibtex"].split("{", 1)[1].split(",")[0] for p in P]
        self.assertEqual(len(set(keys)), len(keys))
        for p in P:
            self.assertIn(p["method"], classify.ALLOWED[p["training"]])
            self.assertTrue(p["authors"], p["id"])
            self.assertTrue(all(u.startswith("https://") for u in p["links"].values()), p["id"])


if __name__ == "__main__":
    unittest.main()
