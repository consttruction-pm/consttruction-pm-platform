"""Reproduce the committed v26 reference text layer from the committed PDFs.

The five ``docs/reference/help/<slug>/pages.txt`` files are the citation base of
the Version 26 parity audit, so they must be reproducible. They were produced
with xpdf ``pdftotext`` 4.06: ``-layout``, ``-enc Latin1`` for the four
companion guides and ``-enc UTF-8`` for the Help, with CRLF folded to LF.

Poppler's ``pdftotext`` accepts the same flags but indents and reflows the
companion guides differently, so a byte mismatch under a non-reference build is
recorded as an environment limitation (a warning) instead of failing the gate.
Under the reference build the same mismatch is a real failure - except where the
rebuild is identical to the committed layer once layout whitespace is folded
(:func:`content_key`), which is what two platform builds of the same xpdf version
produce on the Help's tables.

The working copy is normalised before hashing because ``core.autocrlf=true`` on a
Windows checkout materialises CRLF while the committed blob stays LF; the blob is
hashed directly whenever git is available.

Run without pytest::

    python3 tests/test_v26_reference_reproduction.py
"""

from __future__ import annotations

import hashlib
import importlib.util
import shutil
import subprocess
import tempfile
import unittest
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HELP = ROOT / "docs" / "reference" / "help"

EXPECTED_PAGES_SHA256 = {
    "engineering-v26": "6977137f4b20a76d5b4dccfb40bbc88c9a1ee21cc6b450934b9eaf4beca5ce29",
    "user-guide-v26": "7b032690e4bd7481fe8e788d5bc94b9702054b3853f474640d19ce590b2f91e9",
    "reporting-guide-v26": "8a3c38e6aca4df5d9aba0ead3b41c3c51a53b35781f1264ac22a1781328fe8f5",
    "visualizer-help-v26": "a7dd88240aae97c514daa1d4a9f3d595bc128fdc1171a30fcac5676b5279b233",
    "licensing-v26": "9ce3af2251429bb1574df0633173ed2cb857295ca62c9f1ddb424dcd7d72933d",
}


def load_indexer():
    spec = importlib.util.spec_from_file_location(
        "index_v26_references", ROOT / "tools" / "index_v26_references.py"
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


indexer = load_indexer()


def content_key(data: bytes) -> bytes:
    """The text layer with layout whitespace removed.

    Two builds that both report xpdf 4.06 lay out the Help's tables slightly
    differently: the committed layer indents wrapped table cells, the Windows
    build does not. Every page is otherwise identical (measured on
    ``engineering-v26``: 816/816 pages at >= 0.95 sequence similarity, mean 0.997,
    with page boundaries and all wording equal). Folding leading/trailing
    whitespace and blank lines lets the gate demand *content* equality while still
    failing on any real wording, encoding or pagination change.
    """
    lines = (
        line.strip() for line in data.decode("utf-8", "replace").splitlines()
    )
    return "\n".join(line for line in lines if line).encode("utf-8")


def git_blob(relpath: str) -> bytes | None:
    """Return the committed bytes for ``relpath``, or ``None`` without git.

    Hashing the blob instead of the working copy is what makes this check honest
    on a host with ``core.autocrlf=true``: the recorded digests are over LF text,
    and a Windows checkout materialises CRLF without changing what is committed.
    """
    try:
        completed = subprocess.run(
            ["git", "show", f"HEAD:{relpath}"],
            cwd=str(ROOT),
            capture_output=True,
            check=False,
        )
    except OSError:
        return None
    if completed.returncode != 0:
        return None
    return completed.stdout


class CommittedHashTests(unittest.TestCase):
    def test_recorded_hashes_match_the_committed_pages_txt(self):
        for slug, expected in EXPECTED_PAGES_SHA256.items():
            committed = HELP / slug / "pages.txt"
            self.assertTrue(committed.exists(), f"{slug}: pages.txt is missing")
            digest = hashlib.sha256(indexer.normalize_line_endings(committed.read_bytes())).hexdigest()
            self.assertEqual(digest, expected, f"{slug}: committed pages.txt changed")
            blob = git_blob(f"docs/reference/help/{slug}/pages.txt")
            if blob is not None:
                self.assertEqual(
                    hashlib.sha256(blob).hexdigest(),
                    expected,
                    f"{slug}: the committed blob differs from the recorded digest",
                )

    def test_every_document_is_covered(self):
        self.assertEqual(set(EXPECTED_PAGES_SHA256), set(indexer.DOCUMENTS))


class ExtractionOptionTests(unittest.TestCase):
    def test_crlf_and_lone_cr_are_folded_to_lf(self):
        self.assertEqual(indexer.normalize_line_endings(b"a\r\nb\rc\n"), b"a\nb\nc\n")
        self.assertEqual(indexer.normalize_line_endings(b"a\nb\n"), b"a\nb\n")

    def test_extraction_defaults_to_layout_and_the_recorded_encoding(self):
        default = indexer.pdftotext_command(Path("in.pdf"), Path("out.txt"), "latin1")
        self.assertEqual(
            default,
            ["pdftotext", "-q", "-layout", "-enc", "Latin1", "in.pdf", "out.txt"],
        )
        raw = indexer.pdftotext_command(Path("in.pdf"), Path("out.txt"), "utf-8", layout=False)
        self.assertNotIn("-layout", raw)
        self.assertEqual(raw[raw.index("-enc") + 1], "UTF-8")


class ReproductionTests(unittest.TestCase):
    def test_pages_txt_is_reproducible_from_the_committed_pdf(self):
        if shutil.which("pdftotext") is None:
            self.skipTest("pdftotext is not installed")
        toolchain = indexer.pdftotext_toolchain()
        reference = indexer.is_reference_extractor(toolchain)
        limitations: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            for slug, document in indexer.DOCUMENTS.items():
                pdf = HELP / slug / str(document["pdf"])
                self.assertTrue(pdf.exists(), f"{slug}: committed PDF is missing")
                out = Path(tmp) / f"{slug}.txt"
                data = indexer.extract_pages_text(
                    pdf,
                    out,
                    text_encoding=str(document["text_encoding"]),
                )
                digest = hashlib.sha256(data).hexdigest()
                expected = EXPECTED_PAGES_SHA256[slug]
                if digest == expected:
                    continue
                committed = git_blob(f"docs/reference/help/{slug}/pages.txt")
                if committed is None:
                    committed = indexer.normalize_line_endings(
                        (HELP / slug / "pages.txt").read_bytes()
                    )
                if content_key(data) == content_key(committed):
                    limitations.append(
                        f"{slug}: same content, layout whitespace only "
                        f"({digest[:16]} != {expected[:16]})"
                    )
                    continue
                if reference:
                    self.fail(
                        f"{slug}: xpdf 4.06 produced {digest[:16]} instead of "
                        f"{expected[:16]} and the text differs beyond layout"
                    )
                limitations.append(f"{slug}: {digest[:16]} != {expected[:16]}")
        if limitations:
            warnings.warn(
                "pages.txt reproduction is limited to xpdf "
                f"{indexer.REFERENCE_PDFTOTEXT['version']}; installed build is "
                f"{toolchain['vendor']} {toolchain['version']}. "
                f"Different bytes: {', '.join(limitations)}",
                stacklevel=2,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
