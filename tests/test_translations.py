"""Regression checks for the bundled setup translations."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "somtoday"

class TranslationTests(unittest.TestCase):
    def test_login_instructions_exist_in_each_supported_language(self):
        source = json.loads((ROOT / "strings.json").read_text())
        for language in ("en", "nl"):
            with self.subTest(language=language):
                data = json.loads((ROOT / "translations" / f"{language}.json").read_text())
                step = data["config"]["step"]["authorize"]
                self.assertIn("]({authorize_url})", step["description"])
                self.assertIn("code=", step["description"])
                self.assertIn("state=", step["description"])
                self.assertTrue(step["data"]["callback_url"])
                self.assertTrue(data["config"]["step"]["user"]["data"]["organization"])
        self.assertEqual(source, json.loads((ROOT / "translations/en.json").read_text()))

    def test_extension_download_and_guide_are_visible_before_sign_in(self):
        for language, guide in (("en", "README.en.md"), ("nl", "README.md")):
            data = json.loads((ROOT / "translations" / f"{language}.json").read_text())
            for name in ("user", "login", "auth"):
                with self.subTest(language=language, step=name):
                    description = data["config"]["step"][name]["description"]
                    self.assertRegex(
                        description,
                        r"https://raw\.githubusercontent\.com/digital-IMEI/"
                        r"home-assistant-somtoday/[0-9a-f]{40}/downloads/"
                        r"Somtoday-inloghulp-[0-9.]+\.zip\)",
                    )
                    self.assertIn(f"/oauth_rewriter/{guide})", description)
                    if name != "auth":
                        for term in ("edge://extensions", "chrome://extensions", "manifest.json"):
                            self.assertIn(term, description)


if __name__ == "__main__":
    unittest.main()
