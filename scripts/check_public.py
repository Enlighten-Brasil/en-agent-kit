"""Confere se um texto pode ir para este repositório, que é público (AGENTS.md, KIT-10).

Nada interno do Enspace entra aqui: nem em arquivo, nem em issue, PR, comentário,
revisão antiga de um texto editado ou commit. Os padrões são genéricos de propósito,
porque uma lista de nomes internos escrita aqui já seria o vazamento. Nome de cliente
ou de pessoa e plano interno nenhum padrão pega: ficam com a leitura de quem publica.

    python scripts/check_public.py                      # arquivos do repositório
    python scripts/check_public.py --text corpo.md      # texto, antes de publicar
    python scripts/check_public.py --github             # o que já está no GitHub

Com --org-names (já incluído no --github), o texto também é conferido contra os nomes
dos repositórios privados da organização, lidos com o `gh` na hora.
"""

from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ORG = "Enlighten-Brasil"
REPO = "en-agent-kit"
ROOT = Path(__file__).resolve().parent.parent
# Públicos: este repositório e a documentação de usuário, que tem site aberto.
PUBLIC_NAMES = frozenset({REPO, "en-docs"})
PUBLIC_EMAIL = re.compile(
    r"(?:@users\.noreply\.github\.com|^noreply@github\.com|@example\.(?:com|org|net)|@exemplo\.com(?:\.br)?)$",
    re.IGNORECASE)
LOOPBACK = frozenset({"127.0.0.1", "0.0.0.0"})

RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("endereço de instância do Enspace",
     re.compile(r"\b(?!www\.)[a-z0-9-]+(?:\.[a-z0-9-]+)*\.enspace\.io\b", re.IGNORECASE)),
    ("outro repositório da organização", re.compile(rf"\b{ORG}/(?!{REPO}\b)[\w.-]+")),
    ("nome de repositório interno", re.compile(r"(?<![\w./-])(?:en|enlighten)-[a-z][\w-]*")),
    ("código do Enspace", re.compile(r"\b[\w./-]+\.(?:ts|tsx|vue)\b(?::\d+)?|\bplugins/en-[\w-]+")),
    ("identificador interno", re.compile(r"\b[a-z_]+::[a-z_*]+")),
    ("e-mail", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("endereço IP", re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("segredo", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}|\bsk-[\w-]{20,}"
                           r"|\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{5,}|-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)

# Uma consulta só, dentro do limite de nós do GraphQL do GitHub. Revisão apagada do
# histórico de edição volta com `deletedAt` e sem `diff`. Cada lista traz o `totalCount`:
# a que passou do limite sai num aviso, porque o resto dela não foi conferido.
QUERY = """
query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    description homepageUrl
    issues(first: 100) { totalCount nodes { number title body
      userContentEdits(first: 10) { totalCount nodes { diff deletedAt } }
      comments(first: 50) { totalCount nodes { body
        userContentEdits(first: 10) { totalCount nodes { diff deletedAt } } } } } }
    pullRequests(first: 100) { totalCount nodes { number title body
      userContentEdits(first: 10) { totalCount nodes { diff deletedAt } }
      comments(first: 50) { totalCount nodes { body
        userContentEdits(first: 10) { totalCount nodes { diff deletedAt } } } }
      reviews(first: 20) { totalCount nodes { body comments(first: 50) { totalCount nodes { body } } } } } }
    defaultBranchRef { target { ... on Commit { history(first: 100) { totalCount nodes {
      oid message author { email } committer { email } } } } } }
  }
}
"""


@dataclass(frozen=True)
class Finding:
    where: str
    line: int
    rule: str
    excerpt: str

    def __str__(self) -> str:
        return f"{self.where}:{self.line}: {self.rule}: {self.excerpt}"


def _allowed(rule: str, text: str) -> bool:
    if rule == "nome de repositório interno":
        return text in PUBLIC_NAMES
    if rule == "e-mail":
        return bool(PUBLIC_EMAIL.search(text))
    if rule == "endereço IP":
        return text in LOOPBACK or any(int(part) > 255 for part in text.split("."))
    return False


def scan_text(text: str, where: str, org_names: frozenset[str] = frozenset()) -> list[Finding]:
    """Cada trecho do texto que não pode ir para o repositório público."""
    rules = list(RULES)
    private = sorted(org_names - PUBLIC_NAMES)
    if private:
        names = "|".join(map(re.escape, private))
        rules.append(("repositório privado da organização", re.compile(rf"(?<![\w./-])(?:{names})(?![\w-])")))
    findings = []
    for number, line in enumerate(text.splitlines(), start=1):
        spans: list[tuple[int, int]] = []
        for rule, pattern in rules:
            for match in pattern.finditer(line):
                start, end = match.span()
                # O mesmo trecho pode casar com duas regras (um e-mail num endereço de instância).
                if _allowed(rule, match.group(0)) or any(start < e and s < end for s, e in spans):
                    continue
                spans.append((start, end))
                findings.append(Finding(where, number, rule, match.group(0)))
    return findings


def _repository_files(root: Path) -> list[Path]:
    try:
        out = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z"], cwd=root,
                             capture_output=True, check=True).stdout
        return [root / name for name in out.decode("utf-8").split("\0") if name]
    except (OSError, subprocess.CalledProcessError):
        return [p for p in root.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts]


def scan_files(root: Path = ROOT, org_names: frozenset[str] = frozenset()) -> list[Finding]:
    findings = []
    for path in _repository_files(root):
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue  # binário, ou apagado e ainda não commitado
        findings += scan_text(text, path.relative_to(root).as_posix(), org_names)
    return findings


def _old_revisions(node: dict) -> list[str]:
    """O texto das revisões que o histórico de edição ainda mostra."""
    edits = (node.get("userContentEdits") or {}).get("nodes") or []
    return [edit["diff"] for edit in edits if edit.get("diff") and not edit.get("deletedAt")]


def scan_github(data: dict, org_names: frozenset[str] = frozenset()) -> list[Finding]:
    repo = data["repository"]
    texts = [("descrição do repositório", repo.get("description") or ""),
             ("site do repositório", repo.get("homepageUrl") or "")]
    for kind, key in (("issue", "issues"), ("PR", "pullRequests")):
        for item in repo[key]["nodes"]:
            where = f"{kind} #{item['number']}"
            texts += [(f"{where}, título", item.get("title") or ""), (where, item.get("body") or "")]
            texts += [(f"{where}, revisão antiga", diff) for diff in _old_revisions(item)]
            for comment in (item.get("comments") or {}).get("nodes") or []:
                texts.append((f"{where}, comentário", comment.get("body") or ""))
                texts += [(f"{where}, revisão antiga de comentário", diff) for diff in _old_revisions(comment)]
            for review in (item.get("reviews") or {}).get("nodes") or []:
                texts.append((f"{where}, revisão", review.get("body") or ""))
                texts += [(f"{where}, comentário de revisão", comment.get("body") or "")
                          for comment in (review.get("comments") or {}).get("nodes") or []]
    branch = (repo.get("defaultBranchRef") or {}).get("target") or {}
    for commit in (branch.get("history") or {}).get("nodes") or []:
        where = f"commit {commit['oid'][:7]}"
        people = [(commit.get(role) or {}).get("email") or "" for role in ("author", "committer")]
        texts += [(where, commit.get("message") or ""), (f"{where}, autoria", "\n".join(people))]
    findings = []
    for where, text in texts:
        findings += scan_text(text, where, org_names)
    return findings


def _gh(*args: str) -> str:
    out = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    # O gh de algumas máquinas escreve linhas `hint:` na saída, antes do JSON.
    return "\n".join(line for line in out.splitlines() if not line.startswith("hint:"))


def org_private_names() -> frozenset[str]:
    repos = json.loads(_gh("repo", "list", ORG, "--visibility", "private", "--limit", "1000", "--json", "name"))
    return frozenset(repo["name"] for repo in repos)


def truncated(node: object, where: str = "repositório") -> list[str]:
    """Cada lista que o GitHub cortou (`totalCount` maior que os itens que vieram)."""
    if isinstance(node, list):
        return [cut for item in node for cut in truncated(item, where)]
    if not isinstance(node, dict):
        return []
    where = f"#{node['number']}" if "number" in node else where
    cuts = []
    for key, value in node.items():
        items = value.get("nodes") if isinstance(value, dict) else None
        if isinstance(items, list) and (value.get("totalCount") or 0) > len(items):
            cuts.append(f"{where}, {key}: {len(items)} de {value['totalCount']}")
        cuts += truncated(value, where)
    return cuts


def fetch_github() -> dict:
    data = json.loads(_gh("api", "graphql", "-f", f"query={QUERY}", "-F", f"owner={ORG}", "-F", f"name={REPO}"))
    for cut in truncated(data["data"]["repository"]):
        print(f"aviso: lista cortada, o resto dela não foi conferido: {cut}", file=sys.stderr)
    return data["data"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Confere se nada interno do Enspace vai para este repositório público.")
    parser.add_argument("--text", type=Path, nargs="+", metavar="ARQUIVO", help="textos a conferir antes de publicar")
    parser.add_argument("--github", action="store_true",
                        help="issues, PRs, comentários, revisões antigas e commits do repositório no GitHub")
    parser.add_argument("--org-names", action="store_true",
                        help="confere também os nomes dos repositórios privados da organização (usa o gh)")
    args = parser.parse_args(argv)
    names = org_private_names() if args.org_names or args.github else frozenset()
    if args.github:
        findings = scan_github(fetch_github(), names)
    elif args.text:
        findings = [f for path in args.text for f in scan_text(path.read_text(encoding="utf-8"), str(path), names)]
    else:
        findings = scan_files(ROOT, names)
    for finding in findings:
        print(finding)
    print(f"{len(findings)} achado(s)", file=sys.stderr)
    return 1 if findings else 0


if __name__ == "__main__":
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
    sys.exit(main())
