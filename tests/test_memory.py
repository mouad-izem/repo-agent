import tempfile
import unittest

from repo_agent.memory import SessionStore


class SessionStoreTest(unittest.TestCase):
    def setUp(self):
        self.store = SessionStore(tempfile.mkdtemp())

    def test_roundtrip_list_delete(self):
        self.store.save("s1", [{"role": "user", "content": "salut é"}], {"root": "/x"})
        self.assertEqual("salut é", self.store.load("s1")["messages"][0]["content"])
        self.assertEqual("s1", self.store.list()[0]["id"])
        self.assertTrue(self.store.delete("s1"))
        self.assertIsNone(self.store.load("s1"))

    def test_rejects_bad_ids(self):
        for bad in ("../x", "a/b", "", "x" * 65, "a b"):
            with self.assertRaises(ValueError):
                self.store.save(bad, [])

    def test_corrupted_file_ignored(self):
        (self.store.dir / "bad.json").write_text("{nope", encoding="utf-8")
        self.assertIsNone(self.store.load("bad"))


if __name__ == "__main__":
    unittest.main()
