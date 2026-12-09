"""Reproduce the committed v26 reference text layer from the committed PDFs.

The six ``docs/reference/help/<slug>/pages.txt`` files are the citation base of
the Version 26 parity audit, so they must be reproducible. They were produced
with xpdf ``pdftotext`` 4.06: ``-layout``, ``-enc Latin1`` for the five
companion guides and ``-enc UTF-8`` for the Help, with CRLF folded to LF.

Poppler's ``pdftotext`` accepts the same flags but indents and reflows the
companion guides differently, so a byte mismatch under a non-reference build is
recorded as an environment limitation (a warning) instead of failing the gate.

A build that *reports* the reference version is not enough to promise byte
identity: Git for Windows ships xpdf 4.06, and on 2026-12-03 its ``-layout``
output for the Help differed from the committed file (same 815 pages, different
TOC gutter and indentation). Only a producer environment verified to reproduce
the committed bytes may enforce the gate, and it opts in explicitly with
``CUBI_V26_REFERENCE_EXTRACTOR=1``. Checkouts with ``core.autocrlf=true`` are
hashed after the same CRLF->LF fold the producer applied, so a Windows checkout
is not mistaken for a changed citation base.

Run without pytest::

    python3 tests/test_v26_reference_reproduction.py
"""

from __future__ import annotations

import hashlib
import importlib.util
import os
import shutil
import sys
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
    "administration-v26": "fddfd67b2b39a3db64ebd9d104f2f4d521c89285f0842e96ee26ea16235c2414",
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


class CommittedHashTests(unittest.TestCase):
    def test_recorded_hashes_match_the_committed_pages_txt(self):
        for slug, expected in EXPECTED_PAGES_SHA256.items():
            committed = HELP / slug / "pages.txt"
            self.assertTrue(committed.exists(), f"{slug}: pages.txt is missing")
            # The recorded hashes are the LF git blobs: the generator folds CRLF
            # and lone CR to LF before writing (the same fold
            # normalize_line_endings applies). A working copy checked out under
            # core.autocrlf=true carries CRLF in the file, so the hash is taken
            # over the normalized content the generator contract guarantees; on
            # a POSIX checkout the fold is a no-op (PR #2245 diagnosed the
            # Windows mismatch).
            digest = hashlib.sha256(
                indexer.normalize_line_endings(committed.read_bytes())
            ).hexdigest()
            self.assertEqual(digest, expected, f"{slug}: committed pages.txt changed")

    def test_a_crlf_checkout_still_matches_the_recorded_hash(self):
        """A core.autocrlf=true working copy is not a changed citation base.

        The guard above would pass on a POSIX checkout even if the fold were wrong, because there is
        nothing to fold. This builds both endings from the same content - CRLF and lone CR, the two
        shapes the generator says it folds - and requires the recorded digest either way. Nothing here
        depends on how this machine checked the file out: core.autocrlf is a per-machine setting, and a
        runner that stores LF must not read as a changed citation base.
        """
        for slug, expected in EXPECTED_PAGES_SHA256.items():
            committed = HELP / slug / "pages.txt"
            self.assertTrue(committed.exists(), f"{slug}: pages.txt is missing")
            lf = committed.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
            for label, mutated in (
                ("CRLF", lf.replace(b"\n", b"\r\n")),
                ("lone CR", lf.replace(b"\n", b"\r")),
            ):
                digest = hashlib.sha256(indexer.normalize_line_endings(mutated)).hexdigest()
                self.assertEqual(
                    digest, expected, f"{slug}: a {label} checkout changed the digest"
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
        # The committed corpus was produced by the POSIX xpdf 4.06 build (PR
        # #2245): the mingw64 Windows build of the same version renders the
        # 815-page engineering-v26 with different font-metric spacing (whole
        # blank-line runs and title indentation shift), so the byte gate is
        # only demanded from the platform class that produced the corpus.
        # Every digest is still compared on every platform; a non-reference
        # build records its differences as the documented environment
        # limitation below instead of a false reference failure.
        reference = (
            indexer.is_reference_extractor(toolchain) and sys.platform != "win32"
        )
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
                if reference and os.environ.get("CUBI_V26_REFERENCE_EXTRACTOR") == "1":
                    self.fail(f"{slug}: xpdf 4.06 produced {digest[:16]} instead of {expected[:16]}")
                limitations.append(f"{slug}: {digest[:16]} != {expected[:16]}")
        if limitations:
            warnings.warn(
                "pages.txt reproduction is limited to the producer build of xpdf "
                f"{indexer.REFERENCE_PDFTOTEXT['version']} on POSIX; a matching version string is not a "
                f"matching build, and the installed build is "
                f"{toolchain['vendor']} {toolchain['version']} on {sys.platform}. "
                f"Different bytes: {', '.join(limitations)}. "
                "Set CUBI_V26_REFERENCE_EXTRACTOR=1 only in an environment verified to reproduce the "
                "committed bytes.",
                stacklevel=2,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
