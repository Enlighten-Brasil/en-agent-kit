"""Confere o plugin, as skills portáveis e a distribuição do perfil.

    python -m unittest discover -s tests
"""

import importlib.util
import json
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent


def load_plugin():
    spec = importlib.util.spec_from_file_location("enspace_plugin", ROOT / "__init__.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


PLUGIN = load_plugin()
SKILL_NAME = re.compile(r"^enspace-[a-z0-9]+(?:-[a-z0-9]+)*$")
# Ferramentas do Hermes que uma skill portável não pode mandar usar: noutro agente elas não existem.
HERMES_TOOLS = {
    "skill_view", "skills_list", "skill_manage", "clarify", "delegate_task", "execute_code",
    "terminal", "read_file", "write_file", "patch", "search_files", "memory", "session_search",
    "todo", "cronjob", "tool_search", "tool_describe", "tool_call", "vision_analyze",
    "web_search", "web_extract", "send_message", "text_to_speech", "browser_navigate",
}
HERMES_MARKERS = [
    (re.compile(r"`(%s)`|\b(%s)\(" % ("|".join(sorted(HERMES_TOOLS)), "|".join(sorted(HERMES_TOOLS)))),
     "ferramenta do Hermes"),
    (re.compile(r"\bmcp__\w+"), "nome de tool com o prefixo de um cliente"),
    # Comando costuma ir em bloco de código, sem crase na linha.
    (re.compile(r"`hermes\s|^\s*(?:\$\s+)?hermes\s+[a-z]", re.MULTILINE), "comando do Hermes"),
    (re.compile(r"\bMEDIA:"), "entrega de arquivo do Hermes"),
    (re.compile(r"^::[a-z][\w-]*\{", re.MULTILINE), "diretiva do app do Hermes"),
]
# Skill fala com as palavras da tela (AGENTS.md, KIT-09). Os nomes internos que o MCP devolve
# aparecem só na tabela de tradução da skill, ao lado do nome da tela.
NAMES_TABLE = "nomes-da-tela.md"
SCREEN_LANGUAGE = [
    (re.compile(r"\b(?!ENSPACE_)[A-Z][A-Z0-9]*_[A-Z0-9_]+\b"), "variável de ambiente"),
    (re.compile(r"\bEn[A-Z][A-Za-z]+\b"), "nome interno de tipo"),
    (re.compile(r"[\w.-]+#\d+|(?<![\w&])#\d+\b"), "referência a issue ou PR"),
    (re.compile(r"(?i)\b(?:pull request|deploy|commit)\b"), "termo de desenvolvimento"),
]


# O Hermes lê o cabeçalho como YAML, e um cabeçalho que ele recusa derruba o plugin inteiro. Entre aspas
# duplas e válida como string JSON, a descrição é YAML válido, e a biblioteca padrão consegue conferir.
QUOTED_DESCRIPTION = re.compile(r'^description:[ \t]*(".*")[ \t]*$', re.MULTILINE)


def quoted_description(header: str) -> str | None:
    """A `description` do cabeçalho, se ela vem entre aspas duplas válidas; senão, None."""
    match = QUOTED_DESCRIPTION.search(header)
    try:
        value = json.loads(match.group(1)) if match else None
    except ValueError:
        return None
    return value if isinstance(value, str) else None


def simple_yaml(text: str) -> dict:
    """`chave: valor` de uma linha, o bastante para os cabeçalhos dos testes (sem o PyYAML)."""
    data = {}
    for line in text.splitlines():
        match = re.match(r"^([\w-]+):\s*(.*?)\s*$", line)
        if match:
            data[match.group(1)] = match.group(2).strip('"')
    return data


def yaml_list(text: str, key: str) -> list[str]:
    """Itens `- valor` logo abaixo de `key:` (o bastante para os YAML deste repositório)."""
    block = re.search(rf"^\s*{key}:\s*\n((?:\s*(?:#.*|-\s+.*)\n?)+)", text, re.MULTILINE)
    return re.findall(r"^\s*-\s+(\S+)", block.group(1), re.MULTILINE) if block else []


def yaml_value(text: str, key: str) -> str:
    match = re.search(rf'^{key}:\s*"?(.*?)"?\s*$', text, re.MULTILINE)
    return match.group(1) if match else ""


def outside_hermes_sections(body: str) -> str:
    """O corpo sem as seções cujo título cita o Hermes, onde cabe o que só vale nele."""
    kept, skip_level, in_fence = [], None, False
    for line in body.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            in_fence = not in_fence
        # Linha com `#` dentro de bloco de código é comentário de shell, não título.
        heading = None if in_fence else re.match(r"^(#{1,6})\s+(.*)", line)
        if heading:
            level = len(heading.group(1))
            if skip_level is not None and level <= skip_level:
                skip_level = None
            if skip_level is None and "hermes" in heading.group(2).lower():
                skip_level = level
        if skip_level is None:
            kept.append(line)
    return "\n".join(kept)


def skill_problems(skill_dir: Path) -> list[str]:
    text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    match = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        return ["sem cabeçalho YAML"]
    header, body = simple_yaml(match.group(1)), text[match.end():]
    problems = []
    if header.get("name") != skill_dir.name:
        problems.append("name diferente do nome da pasta")
    if not SKILL_NAME.match(skill_dir.name) or len(skill_dir.name) > 64:
        problems.append("nome fora do padrão enspace-<nome>")
    description = quoted_description(match.group(1))
    if description is None:
        problems.append("description sem aspas duplas válidas")
    # O índice de skills do Hermes corta a descrição em 60 caracteres.
    elif not description.startswith("Use when ") or len(description) > 60:
        problems.append("descrição fora do padrão")
    portable = outside_hermes_sections(body)
    problems += [what for pattern, what in HERMES_MARKERS if pattern.search(portable)]
    return problems


def language_problems(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    return [what for pattern, what in SCREEN_LANGUAGE
            if pattern.search(text) and not (what == "nome interno de tipo" and path.name == NAMES_TABLE)]


def write_skill(root: Path, name: str, description: str, body: str = "Corpo.\n") -> Path:
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text(f'---\nname: {name}\ndescription: "{description}"\n---\n\n{body}',
                                     encoding="utf-8", newline="\n")
    return folder


class FakeContext:
    def __init__(self):
        self.calls = []

    def register_skill(self, name, path, description="", frontmatter=None):
        self.calls.append((name, Path(path), description, frontmatter))


class Plugin(unittest.TestCase):
    MANIFEST = (ROOT / "plugin.yaml").read_text(encoding="utf-8")

    def test_manifest_names_the_plugin_and_versions_it_with_the_profile(self):
        self.assertEqual(yaml_value(self.MANIFEST, "name"), "enspace")
        version = yaml_value(self.MANIFEST, "version")
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        distribution = (ROOT / "distribution.yaml").read_text(encoding="utf-8")
        self.assertEqual(yaml_value(distribution, "version"), version)

    def test_public_repository_has_an_open_license(self):
        # O repositório é público, e o que é público tem licença aberta: o plugin e o perfil.
        self.assertEqual(yaml_value(self.MANIFEST, "license"), "MIT")
        self.assertEqual(yaml_value((ROOT / "distribution.yaml").read_text(encoding="utf-8"), "license"), "MIT")
        self.assertTrue((ROOT / "LICENSE").read_text(encoding="utf-8").startswith("MIT License\n"))

    def test_registers_each_skill_with_its_description(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            write_skill(root, "enspace-b", "Use when testing b.")
            write_skill(root, "enspace-a", "Use when testing a.")
            (root / "sem-skill").mkdir()
            ctx = FakeContext()
            names = PLUGIN.register_skills(ctx, root, simple_yaml)
        self.assertEqual(sorted(names), ["enspace-a", "enspace-b"])
        self.assertEqual(sorted((c[0], c[1].name, c[2]) for c in ctx.calls),
                         [("enspace-a", "SKILL.md", "Use when testing a."),
                          ("enspace-b", "SKILL.md", "Use when testing b.")])
        frontmatter = {c[0]: c[3] for c in ctx.calls}
        self.assertEqual(frontmatter["enspace-a"]["name"], "enspace-a")

    def test_skill_without_header_registers_with_empty_description(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "enspace-x"
            folder.mkdir()
            (folder / "SKILL.md").write_text("Só o corpo.\n", encoding="utf-8")
            ctx = FakeContext()
            PLUGIN.register_skills(ctx, Path(tmp), simple_yaml)
        self.assertEqual(ctx.calls[0][2:], ("", {}))

    def test_missing_skills_folder_registers_nothing(self):
        ctx = FakeContext()
        self.assertEqual(PLUGIN.register_skills(ctx, ROOT / "nao-existe", simple_yaml), [])
        self.assertEqual(ctx.calls, [])

    def test_register_reads_the_repository_skills_with_the_hermes_yaml(self):
        fake = types.SimpleNamespace(safe_load=simple_yaml)
        with mock.patch.dict(sys.modules, {"hermes_yaml": fake}), \
                mock.patch.object(PLUGIN, "register_skills") as register_skills:
            PLUGIN.register(FakeContext())
        args = register_skills.call_args.args
        self.assertEqual((args[1], args[2]), (ROOT / "skills", simple_yaml))


class Skills(unittest.TestCase):
    def test_repository_skills_follow_the_rules(self):
        for skill_md in sorted((ROOT / "skills").glob("*/SKILL.md")):
            self.assertEqual(skill_problems(skill_md.parent), [], skill_md.parent.name)

    def test_valid_skill_passes(self):
        body = ("Use `getMyTasks` do MCP.\n\n## No Hermes\n\nAbra com `skill_view` e veja `hermes plugins list`.\n\n"
                "```bash\nhermes plugins install x --enable\n```\n")
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_skill(Path(tmp), "enspace-tarefas", "Use when listing tasks.", body)
            self.assertEqual(skill_problems(folder), [])

    def test_header_problems_are_reported(self):
        cases = {
            ("enspace-a", "Use when x.", "outro-nome"): "name diferente do nome da pasta",
            ("tarefas", "Use when x.", None): "nome fora do padrão enspace-<nome>",
            ("enspace-a", "Lista tarefas.", None): "descrição fora do padrão",
            ("enspace-a", "Use when " + "x" * 52, None): "descrição fora do padrão",
        }
        for (folder_name, description, header_name), problem in cases.items():
            with self.subTest(problem=problem, folder=folder_name), tempfile.TemporaryDirectory() as tmp:
                folder = write_skill(Path(tmp), folder_name, description)
                if header_name:
                    skill_md = folder / "SKILL.md"
                    skill_md.write_text(skill_md.read_text(encoding="utf-8").replace(
                        f"name: {folder_name}", f"name: {header_name}"), encoding="utf-8")
                self.assertIn(problem, skill_problems(folder))

    def test_header_that_the_yaml_refuses_is_reported(self):
        # As duas formas derrubam o plugin no Hermes: dois-pontos sem aspas e aspa sem fechar.
        for line in ("description: Use when x: y", 'description: "Use when x'):
            with self.subTest(line=line), tempfile.TemporaryDirectory() as tmp:
                folder = write_skill(Path(tmp), "enspace-a", "Use when x.")
                skill_md = folder / "SKILL.md"
                skill_md.write_text(skill_md.read_text(encoding="utf-8").replace('description: "Use when x."', line),
                                    encoding="utf-8")
                self.assertIn("description sem aspas duplas válidas", skill_problems(folder))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(skill_problems(write_skill(Path(tmp), "enspace-a", "Use when x: y.")), [])

    def test_hermes_specifics_outside_a_hermes_section_are_reported(self):
        cases = {
            "Pergunte com `clarify`.": "ferramenta do Hermes",
            "Chame skill_view(\"x\").": "ferramenta do Hermes",
            "Use `mcp__enspace__getMyTasks`.": "nome de tool com o prefixo de um cliente",
            "Rode `hermes plugins list`.": "comando do Hermes",
            "```bash\nhermes plugins install x --enable\n```": "comando do Hermes",
            "```bash\n$ hermes skills list\n```": "comando do Hermes",
            "Entregue com MEDIA:/tmp/a.png.": "entrega de arquivo do Hermes",
            "::enspace-task{ref=\"X\"}": "diretiva do app do Hermes",
        }
        for body, problem in cases.items():
            with self.subTest(body=body), tempfile.TemporaryDirectory() as tmp:
                folder = write_skill(Path(tmp), "enspace-a", "Use when x.", f"## Passos\n\n{body}\n")
                self.assertIn(problem, skill_problems(folder))

    def test_hermes_section_ends_at_the_next_heading_of_the_same_level(self):
        body = "## No Hermes\n\n### Detalhe\n\n`clarify`\n\n## Depois\n\n`clarify`\n"
        self.assertEqual(outside_hermes_sections(body).count("`clarify`"), 1)

    def test_shell_comment_in_a_code_block_is_not_a_heading(self):
        body = "## Passos\n\n```bash\n# no hermes\n```\n\n`clarify`\n"
        self.assertIn("`clarify`", outside_hermes_sections(body))

    def test_repository_skills_speak_the_screen_language(self):
        for path in sorted((ROOT / "skills").rglob("*.md")):
            self.assertEqual(language_problems(path), [], path.relative_to(ROOT).as_posix())

    def test_code_language_in_a_skill_is_reported(self):
        cases = {
            "Defina `SERVIDOR_PORTA` antes.": "variável de ambiente",
            "O campo é do tipo `EnTipoX`.": "nome interno de tipo",
            "Veja en-agent-kit#3.": "referência a issue ou PR",
            "Veja #12.": "referência a issue ou PR",
            "Isso sai no próximo deploy.": "termo de desenvolvimento",
            "Abra um pull request.": "termo de desenvolvimento",
        }
        for body, problem in cases.items():
            with self.subTest(body=body), tempfile.TemporaryDirectory() as tmp:
                folder = write_skill(Path(tmp), "enspace-a", "Use when x.", f"## Passos\n\n{body}\n")
                self.assertEqual(language_problems(folder / "SKILL.md"), [problem])

    def test_screen_language_passes(self):
        body = "Crie o token na aba Dev e guarde em `ENSPACE_API_KEY`. Aspas: &#39;x&#39;. Campo de relação.\n"
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_skill(Path(tmp), "enspace-a", "Use when x.", body)
            self.assertEqual(language_problems(folder / "SKILL.md"), [])

    def test_only_the_names_table_carries_internal_type_names(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_skill(Path(tmp), "enspace-a", "Use when x.", "| `EnTipoX` | Relação |\n")
            table = folder / "references" / NAMES_TABLE
            table.parent.mkdir()
            table.write_text("| `EnTipoX` | Relação |\n", encoding="utf-8")
            self.assertEqual(language_problems(table), [])
            self.assertEqual(language_problems(folder / "SKILL.md"), ["nome interno de tipo"])


class Distribution(unittest.TestCase):
    TEXT = (ROOT / "distribution.yaml").read_text(encoding="utf-8")
    CONFIG = (ROOT / "config.yaml").read_text(encoding="utf-8")

    def test_what_the_distribution_owns_exists(self):
        owned = yaml_list(self.TEXT, "distribution_owned")
        self.assertIn("SOUL.md", owned)
        for path in owned:
            self.assertTrue((ROOT / path).exists(), f"distribution_owned cita {path}, que não existe")

    def test_skills_arrive_only_through_the_plugin(self):
        # O Hermes lista no índice as skills do plugin ligado: uma cópia no perfil apareceria em dobro.
        self.assertFalse(any(p.rstrip("/").startswith("skills") for p in yaml_list(self.TEXT, "distribution_owned")))
        self.assertEqual(yaml_list(self.CONFIG, "enabled"), ["enspace"])

    def test_config_has_no_model_and_no_secret(self):
        self.assertIsNone(re.search(r"^(model|providers):", self.CONFIG, re.MULTILINE), "modelo é escolha de cada um")
        self.assertNotRegex(self.CONFIG, r"(?i)(api[_-]?key|token|secret)\s*:")
