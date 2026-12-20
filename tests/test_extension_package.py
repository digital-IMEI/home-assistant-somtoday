"""Check that the small browser download matches its reviewed source files."""

import json
from pathlib import Path
from zipfile import ZipFile


def test_rewriter_zip_matches_source():
    root = Path(__file__).resolve().parents[1]
    src = root / "oauth_rewriter"
    version = json.loads((src / "manifest.json").read_text())["version"]
    expected = sorted(p.name for p in src.iterdir() if p.suffix in {".js", ".json", ".css", ".html"})
    with ZipFile(root / "downloads" / f"Somtoday-inloghulp-{version}.zip") as archive:
        assert sorted(archive.namelist()) == expected
        for name in expected:
            assert archive.read(name) == (src / name).read_bytes()
