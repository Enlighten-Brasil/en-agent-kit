"""Plugin `enspace` do Hermes: registra as skills de `skills/` (formato Agent Skills).

As mesmas pastas servem a qualquer agente; o Hermes as recebe por este plugin.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

SKILLS_DIR = Path(__file__).resolve().parent / "skills"
_FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.DOTALL)


def read_frontmatter(skill_md: Path, load_yaml: Callable[[str], Any]) -> dict:
    """Cabeçalho YAML do `SKILL.md`, ou `{}` quando não há um mapeamento."""
    match = _FRONTMATTER.match(skill_md.read_text(encoding="utf-8-sig"))
    data = load_yaml(match.group(1)) if match else None
    return data if isinstance(data, dict) else {}


def register_skills(ctx: Any, skills_dir: Path, load_yaml: Callable[[str], Any]) -> list[str]:
    """Registra cada `skills/<nome>/SKILL.md` e devolve os nomes registrados."""
    names = []
    for skill_md in skills_dir.glob("*/SKILL.md"):
        frontmatter = read_frontmatter(skill_md, load_yaml)
        # O Hermes monta o índice de skills só com o que recebe aqui, sem ler o SKILL.md:
        # sem a descrição, a linha da skill entra vazia.
        ctx.register_skill(
            skill_md.parent.name,
            skill_md,
            description=str(frontmatter.get("description") or ""),
            frontmatter=frontmatter,
        )
        names.append(skill_md.parent.name)
    return names


def register(ctx: Any) -> None:
    # O Hermes não traz o PyYAML, e os testes carregam este módulo fora do Hermes.
    from hermes_yaml import safe_load

    register_skills(ctx, SKILLS_DIR, safe_load)
