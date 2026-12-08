"""Confere que nada interno do Enspace entra neste repositório, que é público (AGENTS.md, KIT-10).

    python -m unittest discover -s tests

Os exemplos de vazamento são montados por partes: escritos inteiros, este arquivo
seria o próprio vazamento que o teste procura.
"""

import contextlib
import importlib.util
import io
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_checker():
    spec = importlib.util.spec_from_file_location("check_public", ROOT / "scripts" / "check_public.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # O @dataclass procura o módulo em sys.modules enquanto monta a classe.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


CHECK = load_checker()


def j(*parts: str) -> str:
    return "".join(parts)


INSTANCE = j("veja https://cliente", ".enspace", ".io/workspaces/x")
EMAIL = j("fale com fulano", "@", "empresa.com.br")
OTHER_REPO = j("como em ", CHECK.ORG, "/", "outro-repo", "#12")
CODE = j("em src/pasta/arquivo", ".vue")

LEAKS = [
    ("endereço de instância do Enspace", INSTANCE),
    ("endereço de instância do Enspace", j("https://ci", ".enspace", ".io")),
    ("outro repositório da organização", OTHER_REPO),
    ("nome de repositório interno", j("o plugin do ", "en", "-fulano")),
    ("código do Enspace", CODE),
    ("código do Enspace", j("services/x", ".ts", ":12")),
    ("código do Enspace", j("o ", "plugins/", "en", "-fulano/README.md")),
    ("identificador interno", j("exige ", "tipos", "::", "criar")),
    ("e-mail", EMAIL),
    ("endereço IP", j("servidor ", "10.0", ".0.5")),
    ("segredo", j("token ", "gh", "p_", "a" * 36)),
    ("segredo", j("-----BEGIN ", "RSA ", "PRIVATE KEY-----")),
]

PUBLIC = [
    "A documentação de usuário: https://en-docs.vercel.app/pt/docs",
    "O site https://www.enspace.io e o domínio enspace.io",
    f"https://github.com/{CHECK.ORG}/{CHECK.REPO}, issue {CHECK.REPO}#3 e {CHECK.ORG}/{CHECK.REPO}#4",
    "O `en-docs` e o `en-agent-kit`; o perfil `enspace-usuario`; ENSPACE_API_KEY",
    "`__init__.py`, `desktop/plugin.js` e `tests/test_repo.py`",
    "Commit de alguem@users.noreply.github.com, mesclado por noreply@github.com",
    "Retorno em http://127.0.0.1:8080/callback; versão 1.31.0",
    "> **REF:** USE056EB245616A458ABE58FC8CC796D",
]


class Patterns(unittest.TestCase):
    def test_each_leak_is_found(self):
        for rule, text in LEAKS:
            with self.subTest(rule=rule, text=text):
                self.assertIn(rule, [f.rule for f in CHECK.scan_text(text, "x")])

    def test_what_is_public_passes(self):
        for text in PUBLIC:
            with self.subTest(text=text):
                self.assertEqual(CHECK.scan_text(text, "x"), [])

    def test_finding_carries_where_and_line(self):
        [finding] = CHECK.scan_text(f"um\ndois\n{EMAIL}\n", "corpo.md")
        self.assertEqual((finding.where, finding.line, finding.rule), ("corpo.md", 3, "e-mail"))

    def test_one_span_is_reported_once(self):
        # O e-mail num endereço de instância casa com duas regras: basta um achado.
        text = j("bot", "@", "x", ".enspace", ".io")
        self.assertEqual(len(CHECK.scan_text(text, "x")), 1)

    def test_org_names_catch_a_bare_mention(self):
        names = frozenset({"outro-repo", "en-docs"})
        self.assertEqual([f.rule for f in CHECK.scan_text("veja o outro-repo hoje", "x", names)],
                         ["repositório privado da organização"])
        self.assertEqual(CHECK.scan_text("o en-docs e o outro-repositorio-novo", "x", names), [])


def edits(*revisions):
    return {"nodes": [{"diff": diff, "deletedAt": deleted} for diff, deleted in revisions]}


GITHUB = {"repository": {
    "description": "Skills para usar o Enspace com agentes de IA",
    "homepageUrl": None,
    "issues": {"totalCount": 1, "nodes": [{
        "number": 1, "title": "chore: estrutura", "body": "limpo",
        "userContentEdits": edits(("limpo", None), (INSTANCE, None), (CODE, "2026-12-04T12:00:00Z")),
        "comments": {"nodes": [{"body": EMAIL, "userContentEdits": edits()}]},
    }]},
    "pullRequests": {"totalCount": 1, "nodes": [{
        "number": 9, "title": "feat: x", "body": OTHER_REPO, "userContentEdits": edits(),
        "comments": {"nodes": []},
        "reviews": {"nodes": [{"body": "", "comments": {"nodes": [{"body": CODE}]}}]},
    }]},
    "defaultBranchRef": {"target": {"history": {"nodes": [{
        "oid": "abc1234def5678", "message": "feat: x",
        "author": {"email": j("bot", "@", "empresa.com.br")}, "committer": {"email": "noreply@github.com"},
    }]}}},
}}


class GitHub(unittest.TestCase):
    def test_everything_that_goes_public_is_checked(self):
        where = sorted({f.where for f in CHECK.scan_github(GITHUB)})
        self.assertEqual(where, ["PR #9", "PR #9, comentário de revisão", "commit abc1234, autoria",
                                 "issue #1, comentário", "issue #1, revisão antiga"])

    def test_cut_lists_are_reported(self):
        data = {"issues": {"totalCount": 1, "nodes": [{
                    "number": 3, "comments": {"totalCount": 60, "nodes": [{"body": ""}] * 50}}]},
                "defaultBranchRef": {"target": {"history": {"totalCount": 130, "nodes": [{}] * 100}}}}
        self.assertEqual(CHECK.truncated(data), ["#3, comments: 50 de 60", "repositório, history: 100 de 130"])
        self.assertEqual(CHECK.truncated(GITHUB["repository"]), [])

    def test_deleted_revision_is_not_reported(self):
        found = [f.excerpt for f in CHECK.scan_github(GITHUB) if f.where == "issue #1, revisão antiga"]
        self.assertEqual(found, [j("cliente", ".enspace", ".io")])


class CommandLine(unittest.TestCase):
    def run_main(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = CHECK.main(list(argv))
        return code, out.getvalue()

    def test_exit_code_says_whether_something_was_found(self):
        with tempfile.TemporaryDirectory() as tmp:
            leak, clean = Path(tmp) / "vaza.md", Path(tmp) / "limpo.md"
            leak.write_text(f"Texto\n{EMAIL}\n", encoding="utf-8")
            clean.write_text("Texto sem nada interno.\n", encoding="utf-8")
            code, out = self.run_main("--text", str(leak), str(clean))
            self.assertEqual(code, 1)
            self.assertIn("vaza.md:2: e-mail", out)
            self.assertEqual(self.run_main("--text", str(clean))[0], 0)


class Repository(unittest.TestCase):
    def test_no_file_carries_anything_internal(self):
        findings = CHECK.scan_files(ROOT)
        self.assertEqual(findings, [], "\n".join(map(str, findings)))


if __name__ == "__main__":
    unittest.main()
