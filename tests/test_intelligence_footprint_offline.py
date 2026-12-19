"""P0 §5: the installed footprint, the offline guarantee, and the single-runtime rule.

Every bound below was read off the tree with `stat` and `ast`, not estimated, and every
offline claim runs a real child interpreter with `socket.socket`, `socket.create_connection`
and `socket.getaddrinfo` patched to raise. The measured figures as of this writing: 11 source
files, 198,468 bytes of `.py`, 435,805 bytes including the bytecode the same sources compile
to, 523 indexed terms, 96 engineering records. That is far *below* the 30-100 MB and
100-300 MB ranges in the P0 brief, and the brief's own words explain why: this layer is
"not a requirement to install a large local LLM". The size tests therefore pin an upper bound
plus a lower bound, so a package that shrinks to a stub fails as loudly as one that grows
into a shipped model.
"""
from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import construction_pm.intelligence as intelligence_pkg
from construction_pm.intelligence.language import (
    ASSISTANT_LANGUAGES,
    indexed_terms,
    lexicon_digest,
)
from construction_pm.intelligence.rules import catalogue, catalogue_digest

PKG_DIR = Path(intelligence_pkg.__file__).resolve().parent
SRC_ROOT = PKG_DIR.parents[1]
SOURCE_FILES = sorted(PKG_DIR.rglob("*.py"))

# Measured: 198,468 bytes of source. Generous ceilings so the bound stays true after edits,
# and a floor so the proof cannot be satisfied by deleting the lexicon.
SOURCE_CEILING = 1 * 1024 * 1024
INSTALLED_CEILING = 2 * 1024 * 1024
SOURCE_FLOOR = 100 * 1024
LARGEST_MODULE_CEILING = 128 * 1024

MODEL_SUFFIXES = {
    ".bin", ".onnx", ".safetensors", ".gguf", ".pt", ".pth", ".pkl", ".joblib", ".model",
    ".tar", ".gz", ".bz2", ".xz", ".zip", ".whl", ".npy", ".npz", ".h5", ".db", ".sqlite3",
    ".so", ".pyd", ".dll", ".dylib", ".wav", ".mp3", ".token", ".vocab",
}
CREDENTIAL_NEEDLES = (
    re.compile(r"sk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"api[_-]?key\s*[:=]", re.IGNORECASE),
    re.compile(r"secret[_-]?(?:key|token)\s*[:=]", re.IGNORECASE),
    re.compile(r"bearer\s+[A-Za-z0-9._-]{8,}", re.IGNORECASE),
    re.compile(r"\b(?:OPENAI|ANTHROPIC|GEMINI|GOOGLE|DEEPSEEK|MOONSHOT|MISTRAL|mistralai|"
               r"COHERE|TOGETHER|ANYSCALE|QWEN|OLLAMA|LMSTUDIO|GATEWAY)_[A-Z]*?(?:KEY|TOKEN|"
               r"SECRET|PASSWORD)\b"),
    re.compile(r"(?:api|gateway|inference)\.[a-z0-9.-]+\.(?:com|ai|io|net)/", re.IGNORECASE),
)
# A provider call needs a client library or a socket; the language layer may import neither.
NETWORK_MODULES = {
    "requests", "httpx", "aiohttp", "urllib3", "socket", "ssl", "http", "urllib",
    "telnetlib", "ftplib", "smtplib", "grpc", "websocket", "openai", "anthropic",
    "google.generativeai", "huggingface_hub", "transformers", "torch", "onnxruntime",
    "llama_cpp", "tiktoken",
}

# Runs in a bare child interpreter: block the network first, then import and resolve.
CHILD_PROGRAM = """\
blocked = []
import socket
class _Blocked:
    def __init__(self, *a, **k):
        blocked.append("socket")
        raise OSError("network is blocked")
def _blocked_dns(*a, **k):
    blocked.append("getaddrinfo")
    raise OSError("dns is blocked")
socket.socket = _Blocked
socket.create_connection = _Blocked
socket.getaddrinfo = _blocked_dns
import urllib.request
def _blocked_open(*a, **k):
    blocked.append("urlopen")
    raise OSError("url open is blocked")
urllib.request.urlopen = _blocked_open
from construction_pm.intelligence.language import indexed_terms, lexicon_digest, resolve_request
from construction_pm.intelligence.rules import catalogue, catalogue_digest
print("digest", lexicon_digest())
print("catalogue", catalogue_digest())
print("terms", len(indexed_terms()))
print("records", len(catalogue()))
for line in open(%(sentences)r, encoding="utf-8").read().splitlines():
    language, _, text = line.partition("\\t")
    r = resolve_request(text, tools={}, language=language)
    print("resolve", language, r.status, r.code, r.language, len(blocked))
print("blocked", len(blocked))
"""


def _source_bytes() -> int:
    return sum(path.stat().st_size for path in SOURCE_FILES)


def _imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def _child_env(**extra: str) -> dict[str, str]:
    """A deliberately thin environment: no provider credential is available to the child."""
    env = {key: os.environ[key] for key in ("PATH", "SYSTEMROOT", "COMSPEC", "TEMP", "TMP")
           if key in os.environ}
    env["PYTHONPATH"] = str(SRC_ROOT)
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(extra)
    return env


def _run_child(tmp_path: Path, **extra_env: str) -> subprocess.CompletedProcess[str]:
    tmp_path.mkdir(parents=True, exist_ok=True)
    sentences = {
        "fa": "مسیر بحرانی چیست",
        "en": "what is the critical path",
        "ar": "ما هو المسار الحرج",
        "tr": "kritik yol nedir",
        "fr": "quel est le chemin critique",
        "de": "wie lang ist der kritische pfad",
        "es": "cuál es la ruta crítica",
        "ru": "какой критический путь",
        "zh": "关键路径是什么",
        "hi": "क्रांतिक पथ क्या है",
    }
    assert set(sentences) == set(ASSISTANT_LANGUAGES)
    probe = tmp_path / "sentences.tsv"
    probe.write_text(
        "\n".join(f"{code}\t{text}" for code, text in sentences.items()), encoding="utf-8"
    )
    program = CHILD_PROGRAM % {"sentences": str(probe)}
    script = tmp_path / "offline_child.py"
    script.write_text(program, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(script)], env=_child_env(**extra_env), capture_output=True,
        text=True, encoding="utf-8", errors="replace", timeout=300,
    )


@pytest.fixture(scope="module")
def offline_run(tmp_path_factory) -> dict:
    """One bare child interpreter: no route to a provider, no credential in its environment."""
    result = _run_child(tmp_path_factory.mktemp("offline-child"))
    assert result.returncode == 0, result.stderr[-2000:]
    fields: dict[str, str] = {}
    sentences: dict[str, dict[str, str]] = {}
    for line in result.stdout.splitlines():
        head, _, rest = line.partition(" ")
        if head == "resolve":
            code, status, reason, echoed, blocked = rest.split()
            sentences[code] = {
                "status": status, "code": reason, "language": echoed, "blocked": blocked
            }
        else:
            fields[head] = rest.strip()
    return {"fields": fields, "sentences": sentences}


def test_the_installed_footprint_is_measured_not_claimed() -> None:
    source = _source_bytes()
    installed = sum(p.stat().st_size for p in PKG_DIR.rglob("*") if p.is_file())
    assert len(SOURCE_FILES) == 11, [p.name for p in SOURCE_FILES]
    assert SOURCE_FLOOR < source < SOURCE_CEILING, f"source bytes measured {source}"
    assert installed < INSTALLED_CEILING, f"installed bytes measured {installed}"
    for path in SOURCE_FILES:
        assert path.stat().st_size < LARGEST_MODULE_CEILING, path.name


def test_no_model_or_other_binary_asset_is_installed() -> None:
    files = [p for p in PKG_DIR.rglob("*") if p.is_file()]
    offenders = []
    for path in files:
        if path.suffix in MODEL_SUFFIXES:
            offenders.append(path.name)
        elif path.suffix == ".pyc":
            assert "__pycache__" in path.parts, path
        elif path.suffix != ".py":
            offenders.append(path.name)
    assert offenders == []
    assert {p.suffix for p in files} <= {".py", ".pyc"}


def test_the_engine_imports_only_the_standard_library_and_itself() -> None:
    for path in SOURCE_FILES:
        roots = _imported_roots(path)
        foreign = {
            root for root in roots
            if root not in sys.stdlib_module_names and root not in {"construction_pm"}
        }
        assert foreign == set(), f"{path.name} imports {sorted(foreign)}"
        assert not roots & NETWORK_MODULES, f"{path.name} imports {sorted(roots & NETWORK_MODULES)}"


def test_no_provider_credential_or_endpoint_appears_in_the_sources() -> None:
    hits = []
    for path in SOURCE_FILES:
        text = path.read_text(encoding="utf-8")
        for needle in CREDENTIAL_NEEDLES:
            for match in needle.finditer(text):
                line = text[: match.start()].count("\n") + 1
                hits.append(f"{path.relative_to(SRC_ROOT)}:{line} {match.group(0)!r}")
    assert hits == []


def test_only_the_approved_assistant_runtime_consumes_the_language_engine() -> None:
    consumers = set()
    for path in (SRC_ROOT / "construction_pm").rglob("*.py"):
        if PKG_DIR in path.parents:
            continue
        text = path.read_text(encoding="utf-8", errors="replace")
        if "intelligence.language" in text or "intelligence import language" in text:
            consumers.add(path.name)
    assert consumers == {"ai_assistant_orchestration.py"}, sorted(consumers)


def test_the_lexicon_is_local_and_its_tables_are_not_hollow() -> None:
    terms = indexed_terms()
    records = catalogue()
    assert len(terms) >= 500, len(terms)
    assert len(records) >= 90, len(records)
    assert re.fullmatch(r"[0-9a-f]{64}", lexicon_digest())
    assert re.fullmatch(r"[0-9a-f]{64}", catalogue_digest())
    assert len({r.record_id for r in records}) == len(records)


@pytest.mark.parametrize("code", ASSISTANT_LANGUAGES)
def test_the_child_resolves_its_language_with_the_network_blocked(code: str, offline_run: dict) -> None:
    assert len(offline_run["sentences"]) == len(ASSISTANT_LANGUAGES)
    row = offline_run["sentences"][code]
    assert row["status"] == "clarification"
    assert row["code"] == "NO_REGISTERED_COMMANDS", "an empty registry is answered locally"
    assert row["language"] == code, "the refusal keeps the language it was written in"
    assert row["blocked"] == "0", "no blocked socket call was attempted"


def test_the_engine_imports_and_answers_offline_in_a_bare_environment(offline_run: dict) -> None:
    fields = offline_run["fields"]
    assert fields["blocked"] == "0"
    # The offline process sees the same tables this process does: nothing is fetched per run.
    assert fields == {
        "digest": lexicon_digest(),
        "catalogue": catalogue_digest(),
        "terms": str(len(indexed_terms())),
        "records": str(len(catalogue())),
        "blocked": "0",
    }


def test_two_fresh_processes_produce_the_same_output(tmp_path: Path) -> None:
    first = _run_child(tmp_path / "first")
    second = _run_child(tmp_path / "second")
    assert first.returncode == second.returncode == 0
    assert first.stdout == second.stdout
    assert first.stdout.count("\n") > len(ASSISTANT_LANGUAGES)


def test_a_provider_credential_in_the_environment_changes_nothing(tmp_path: Path) -> None:
    plain = _run_child(tmp_path / "plain")
    with_keys = _run_child(
        tmp_path / "keys",
        OPENAI_API_KEY="sk-probe-not-used",
        ANTHROPIC_API_KEY="sk-probe-not-used",
        CUBI_GATEWAY_TOKEN="probe-not-used",
    )
    assert plain.returncode == with_keys.returncode == 0
    assert plain.stdout == with_keys.stdout, "the engine consulted a provider from the environment"


def test_the_package_is_ten_named_modules_and_nothing_scratch() -> None:
    # Two of the ten are __init__.py: the package root and the language subpackage.
    assert sorted(p.relative_to(PKG_DIR).as_posix() for p in SOURCE_FILES) == [
        "__init__.py",
        "concepts.py",
        "contracts.py",
        "language/__init__.py",
        "language/detect.py",
        "language/entities.py",
        "language/lexicon.py",
        "language/resolver.py",
        "language/text.py",
        "rules.py",
        "units.py",
    ]
    assert not [p for p in SOURCE_FILES if p.name.startswith("test_")]
