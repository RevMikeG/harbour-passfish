"""Regression guard for Sailfish pull-down and push-up menu size."""
import pathlib
import re
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]
LEX=re.compile(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',re.S)

def menu_counts(source):
    code=LEX.sub(" ",source)
    for match in re.finditer(r'\b(PullDownMenu|PushUpMenu)\s*\{',code):
        depth=1
        end=match.end()
        while depth and end<len(code):
            if code[end]=="{": depth+=1
            elif code[end]=="}": depth-=1
            end+=1
        if depth:
            raise AssertionError("Unclosed menu")
        yield match.group(1),len(re.findall(r'\bMenuItem\s*\{',code[match.end():end]))

class UIContract(unittest.TestCase):
    def test_maximum_four_menu_items(self):
        seen=0
        for folder in ("qml","keyboard"):
            for path in (ROOT/folder).rglob("*.qml"):
                for kind,count in menu_counts(path.read_text()):
                    seen+=1
                    self.assertLessEqual(count,4,f"{path.name}: {kind} has {count} items")
        self.assertGreater(seen,0)

    def test_version_matches_package(self):
        version=re.search(r'^Version:\s*(\S+)',(ROOT/"rpm/harbour-passfish.spec").read_text(),re.M)[1]
        release=re.search(r"^Release:\s*(\S+)",(ROOT/"rpm/harbour-passfish.spec").read_text(),re.M)[1]
        self.assertIn('"'+version+"-"+release+'"',(ROOT/"src/version.h").read_text())

    def test_installed_backend_includes_quick_access(self):
        project = (ROOT / "harbour-passfish.pro").read_text()
        installed = re.search(r"^backendfiles\.files\s*=\s*(.+)$", project, re.M)
        self.assertIsNotNone(installed)
        self.assertIn("backend/quick_access.py", installed.group(1).split())
