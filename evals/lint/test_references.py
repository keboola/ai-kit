"""Tier 0 — no dangling references in skill/command/agent markdown.

Two classes of reference are checked:

1. Backticked skill-internal paths (`references/...`, `scripts/...`,
   `template/...`, `assets/...`, `examples/...`) mentioned in a SKILL.md must
   exist relative to the skill directory. These directory prefixes are the
   ai-kit conventions for skill-owned files, so user-project paths
   (src/component.py, data/config.json, ...) never false-positive.
2. Relative markdown links in any plugin markdown must resolve on disk.

Also enforces the repo convention that skill scripts are executable and
locate themselves via BASH_SOURCE (see CLAUDE.md).
"""

from __future__ import annotations

import os
import re

import pytest

from common import (
    discover_markdown,
    discover_plugins,
    qualified_md_name,
    INTERNAL_REF_RE,
    MARKDOWN_LINK_RE,
    PLUGINS_DIR,
    discover_skills,
)

SKILLS = discover_skills()
SKILL_IDS = [s.qualified for s in SKILLS]

ALL_PLUGIN_MD = sorted(PLUGINS_DIR.glob("**/*.md"))
KEBOOLA_DOCS_DIR = PLUGINS_DIR / "keboola-docs"


@pytest.mark.parametrize("skill", SKILLS, ids=SKILL_IDS)
def test_internal_paths_exist(skill):
    text = skill.path.read_text(encoding="utf-8")
    missing = []
    for ref in sorted(set(INTERNAL_REF_RE.findall(text))):
        candidate = skill.skill_dir / ref
        if not candidate.exists():
            missing.append(ref)
    assert not missing, (
        f"{skill.path} references skill-internal files that do not exist: {missing}"
    )


@pytest.mark.parametrize(
    "path",
    ALL_PLUGIN_MD,
    ids=lambda p: str(p.relative_to(PLUGINS_DIR)),
)
def test_relative_markdown_links_resolve(path):
    text = path.read_text(encoding="utf-8")
    broken = []
    for target in MARKDOWN_LINK_RE.findall(text):
        if target.startswith(("http://", "https://", "mailto:", "#", "<")):
            continue
        # Site-absolute paths (/section/page/) are routes on a docs site, not files next to
        # this markdown: keboola-docs templates and its check.mjs fixtures are docs pages.
        # Only that plugin is exempt; everywhere else an absolute link is still checked.
        if target.startswith("/") and path.is_relative_to(KEBOOLA_DOCS_DIR):
            continue
        # strip anchors and querystrings
        clean = target.split("#", 1)[0].split("?", 1)[0]
        if not clean:
            continue
        # Template-variable paths can't be checked statically
        if "{" in clean or "$" in clean or "*" in clean:
            continue
        resolved = (path.parent / clean).resolve()
        if not resolved.exists():
            broken.append(target)
    assert not broken, f"{path}: broken relative links: {broken}"


@pytest.mark.parametrize("skill", SKILLS, ids=SKILL_IDS)
def test_skill_scripts_are_executable(skill):
    scripts_dir = skill.skill_dir / "scripts"
    if not scripts_dir.is_dir():
        pytest.skip("skill has no scripts/")
    not_executable = [
        p.name
        for p in sorted(scripts_dir.glob("*.sh"))
        if not os.access(p, os.X_OK)
    ]
    assert not not_executable, (
        f"{skill.qualified}: scripts are not executable (chmod +x): {not_executable}"
    )


# Standalone scripts that never touch skill-relative files are exempt from
# the BASH_SOURCE self-location convention. Keep this list short and justified.
SELF_LOCATE_EXEMPT = {
    # environment installer (configures Playwright MCP); reads no skill files
    "component-developer:build-component-ui/install.sh",
}


@pytest.mark.parametrize("skill", SKILLS, ids=SKILL_IDS)
def test_skill_scripts_self_locate(skill):
    """CLAUDE.md convention: scripts detect their own location via BASH_SOURCE
    because they run from the user's project root, never the skill dir."""
    scripts_dir = skill.skill_dir / "scripts"
    if not scripts_dir.is_dir():
        pytest.skip("skill has no scripts/")
    offenders = []
    for p in sorted(scripts_dir.glob("*.sh")):
        if f"{skill.qualified.split(':')[0]}:{skill.dir_name}/{p.name}" in SELF_LOCATE_EXEMPT:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if "BASH_SOURCE" not in text:
            offenders.append(p.name)
    assert not offenders, (
        f"{skill.qualified}: scripts missing BASH_SOURCE self-location "
        f"(see CLAUDE.md conventions): {offenders}"
    )


# --- Cross-plugin references and retired tool names -------------------------

PLUGIN_NAMES = discover_plugins()

# `plugin:name` for any plugin in this repo, e.g. `component-developer:review`.
QUALIFIED_REF_RE = re.compile(
    r"(?<![\w/.-])(" + "|".join(map(re.escape, PLUGIN_NAMES)) + r"):([a-z0-9]+(?:-[a-z0-9]+)*)\b"
)
# subagent_type: "name" / `subagent_type`: "name"
SUBAGENT_TYPE_RE = re.compile(r"subagent_type`?\s*[:=]\s*[\"'`]([A-Za-z0-9:_-]+)[\"'`]")
BUILTIN_AGENTS = {"general-purpose", "Explore", "Plan", "fork"}

# Everything a `plugin:name` reference can point at.
QUALIFIED_TARGETS = {s.qualified for s in SKILLS} | {
    qualified_md_name(p) for kind in ("agents", "commands") for p in discover_markdown(kind)
}
QUALIFIED_AGENTS = {qualified_md_name(p) for p in discover_markdown("agents")}
AGENT_NAMES = {name.split(":", 1)[1] for name in QUALIFIED_AGENTS}

# "the `review` skill" / "the `kbc-x` agent" in prose.
PROSE_REF_RE = re.compile(r"`([a-z0-9:-]+)` (?:skill|agent)\b")
# Skills shipped outside this repo that plugin text may point at.
EXTERNAL_SKILLS = {"kbagent", "kbagent:kbagent", "kai-streamlit", "kai-client:kai-streamlit"}
PROSE_TARGETS = (
    QUALIFIED_TARGETS
    | {name.split(":", 1)[1] for name in QUALIFIED_TARGETS}
    | EXTERNAL_SKILLS
)


@pytest.mark.parametrize(
    "path",
    ALL_PLUGIN_MD,
    ids=lambda p: str(p.relative_to(PLUGINS_DIR)),
)
def test_referenced_skills_and_agents_exist(path):
    text = path.read_text(encoding="utf-8")
    dangling = sorted(
        f"{plugin}:{name}"
        for plugin, name in set(QUALIFIED_REF_RE.findall(text))
        if f"{plugin}:{name}" not in QUALIFIED_TARGETS
    )
    dangling += sorted(
        f"subagent_type {target}"
        for target in set(SUBAGENT_TYPE_RE.findall(text))
        if target not in BUILTIN_AGENTS | QUALIFIED_AGENTS | AGENT_NAMES
    )
    if path.name != "README.md":
        dangling += sorted(
            f"`{target}`"
            for target in set(PROSE_REF_RE.findall(text))
            if target not in PROSE_TARGETS
        )
    assert not dangling, f"{path}: references that do not exist: {dangling}"

