"""Every user-facing text in app/ has its English: no Portuguese string literal outside t(pt, en).

A literal with Portuguese accents that is not inside t() fails the test, except the ones that must stay
as they are (names on the pedal's display, the diagnostics, which are read by whoever gives support)."""
import ast
import re
import unittest
from pathlib import Path

APP = Path(__file__).resolve().parent.parent / "app"
ACCENTS = re.compile(r"[áéíóúãõâêôçÁÉÍÓÚÃÕÂÊÔÇ]")
ALLOWED = {
    "Português (Brasil)",            # the language's own name
}


def untranslated(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    skip = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "t":
            skip.update(id(s) for s in ast.walk(n))
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body and isinstance(n.body[0], ast.Expr) \
                and isinstance(n.body[0].value, ast.Constant):
            skip.add(id(n.body[0].value))
        if isinstance(n, ast.FunctionDef) and n.name == "diagnostics":
            skip.update(id(s) for s in ast.walk(n))
    return [(n.lineno, n.value) for n in ast.walk(tree)
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in skip
            and ACCENTS.search(n.value) and n.value not in ALLOWED]


class AppTranslations(unittest.TestCase):
    def test_no_portuguese_outside_t(self):
        found = [f"{p.name}:{ln}: {s[:60]!r}" for p in sorted(APP.glob("*.py")) for ln, s in untranslated(p)]
        self.assertEqual(found, [], "texts without English (wrap them in t(pt, en)):\n" + "\n".join(found))


if __name__ == "__main__":
    unittest.main()
