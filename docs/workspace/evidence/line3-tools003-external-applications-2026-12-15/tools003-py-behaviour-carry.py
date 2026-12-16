"""Does the Python input set of the backend suite actually move between two heads?

The pytest leg was measured on c0674cb8b. Six commits later the four files this unit adds still differ by
blob (see tools003-8b0c1557f-leg-carry-proof.txt), because the Help citation repair edited comments and
docstrings there. "Comments cannot change behaviour" is a claim, so this instrument checks it per file:
parse both blobs and compare the dumps, once with docstrings kept and once with them stripped. Three
controls run in the same process, so a report of "all identical" cannot be a comparator that is blind.
"""
import ast
import subprocess
import sys

ROOT = r"C:\Users\SAAM FF\Documents\GitHub\cubi-line3-tools003"
BASE = sys.argv[1] if len(sys.argv) > 1 else "c0674cb8b"
HEAD = sys.argv[2] if len(sys.argv) > 2 else "HEAD"


def show(rev: str, path: str) -> str:
    out = subprocess.run(["git", "-C", ROOT, "show", f"{rev}:{path}"],
                         capture_output=True, check=True)
    return out.stdout.decode("utf-8")


class StripDocstrings(ast.NodeTransformer):
    def _strip(self, node):
        body = getattr(node, "body", None)
        if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) \
                and isinstance(body[0].value.value, str):
            node.body = body[1:] or [ast.Pass()]
        return self.generic_visit(node)

    def visit_Module(self, node):
        return self._strip(node)

    visit_ClassDef = visit_FunctionDef = visit_AsyncFunctionDef = visit_Module


def dump(src: str, path: str, strip_docs: bool) -> str:
    tree = ast.parse(src, filename=path)
    if strip_docs:
        tree = StripDocstrings().visit(tree)
    ast.fix_missing_locations(tree)
    return ast.dump(tree)


changed = subprocess.run(
    ["git", "-C", ROOT, "diff", "--name-only", BASE, HEAD, "--", "src", "tests", "pyproject.toml"],
    capture_output=True, check=True).stdout.decode("utf-8").split()
py = [p for p in changed if p.endswith(".py")]
other = [p for p in changed if not p.endswith(".py")]
print(f"PY_CARRY base={BASE} head={HEAD} paths_in_input_set={len(changed)} python={len(py)} non_python={other}")
identical = differs = 0
for p in py:
    old, new = show(BASE, p), show(HEAD, p)
    raw_same = dump(old, p, False) == dump(new, p, False)
    code_same = dump(old, p, True) == dump(new, p, True)
    print(f"  {p:62s} ast_identical={raw_same} behaviour_identical_docs_stripped={code_same}")
    if code_same:
        identical += 1
    else:
        differs += 1

sample = py[0] if py else "src/construction_pm/external_application_api.py"
src = show(HEAD, sample)
# (1) a planted statement must change the shape; (2) a planted trailing comment must not; (3) a planted
# docstring sentence must be invisible to the stripped comparison and visible to the raw one.
c1 = dump(src, sample, True) != dump(src + "\nPLANTED_TOOLS003_SENTINEL = 1\n", sample, True)
c2 = dump(src, sample, True) == dump(src + "\n# planted comment for the negative control\n", sample, True)
tree = ast.parse(src)
doc = (tree.body[0].value.value if tree.body and isinstance(tree.body[0], ast.Expr)
       and isinstance(tree.body[0].value, ast.Constant) and isinstance(tree.body[0].value.value, str)
       else None)
if doc is None:
    c3 = False
else:
    patched = src.replace(doc, doc + " PLANTED DOCSTRING SENTINEL", 1)
    c3 = (dump(src, sample, True) == dump(patched, sample, True)
          and dump(src, sample, False) != dump(patched, sample, False))
print(f"controls planted_statement_caught={c1} comment_shift_ignored={c2} "
      f"docstring_invisible_when_stripped_and_visible_when_kept={c3}")
print(f"PY_CARRY files={len(py)} behaviour_identical={identical} differs={differs} "
      f"controls_fired={sum([c1, c2, c3])}/3 controls_ok={c1 and c2 and c3}")
sys.exit(0 if (differs == 0 and c1 and c2 and c3) else 1)
