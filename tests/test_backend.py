import importlib.util
import pathlib
import unittest

p = pathlib.Path(__file__).resolve().parents[1] / "backend/service.py"
spec = importlib.util.spec_from_file_location("backend", p)
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)

class BackendTests(unittest.TestCase):
    def test_operations_allowlisted(self):
        self.assertEqual(b.operation({"kind":"vaults"}), ["vault","list","--output","json"])
        for req in ({"kind":"export"}, {"kind":"items","share":"--help"},
                    {"kind":"vaults","args":["logout"]}, {"kind":"login"}):
            with self.assertRaises(ValueError): b.operation(req)

    def test_detail_only_needed(self):
        root = {"item":{"id":"dummy","share_id":"dummy","content":{
            "title":"test","note":"DUMMY_NOTE","content":{"Login":{
                "username":"demo","email":"demo@example.invalid","urls":[],
                "password":"DUMMY_PASSWORD","totp_uri":"DUMMY_TOTP","passkeys":["DUMMY"]}},
            "extra_fields":["DUMMY_EXTRA"]}}}
        detail = b.sanitize("detail",root)
        self.assertNotIn("DUMMY_",repr(detail))
        self.assertIn("demo",repr(detail))
        reveal=b.sanitize("reveal",root)
        self.assertIn("DUMMY_PASSWORD", repr(reveal))
        self.assertNotIn("DUMMY_TOTP", repr(reveal))
        self.assertNotIn("demo@example.invalid",repr(reveal))

    def test_metadata(self):
        vaults=b.sanitize("vaults",{"vaults":[{"name":"demo","share_id":"id","secret":"DUMMY"}]})
        self.assertEqual(vaults,{"vaults":[{"name":"demo","share_id":"id"}]})

if __name__ == "__main__":
    unittest.main()
