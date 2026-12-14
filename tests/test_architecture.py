"""Architecture guardrails (CLAUDE.md rules 1 and 3, docs/DECISIONS.md D-006).

* The app dependency graph is a DAG and imports only go "down".
* No GenericForeignKey / ContentType, no ``document_type`` field.

``APP_DEPENDENCIES`` is the single table driving these checks; a test keeps it identical to
the table in CLAUDE.md. Apps that do not exist yet are skipped, so new apps need no change here.
"""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from graphlib import CycleError, TopologicalSorter
from pathlib import Path

import pytest
from django.apps import apps
from django.contrib.contenttypes.fields import GenericForeignKey, GenericRelation
from django.contrib.contenttypes.models import ContentType

REPO_ROOT = Path(__file__).resolve().parent.parent

# app -> apps it may import from. Keep in sync with the table in CLAUDE.md.
APP_DEPENDENCIES: dict[str, frozenset[str]] = {
    "theme": frozenset(),
    "accounts": frozenset(),
    "documents": frozenset({"accounts"}),
    "lore": frozenset({"accounts", "documents"}),
    "timeline": frozenset({"accounts", "documents", "lore"}),
    "cartography": frozenset({"accounts", "documents", "lore", "timeline"}),
    "conlang": frozenset({"accounts", "documents", "lore"}),
}

# Directories inside an app that never contain project Python code.
SKIPPED_DIRS = frozenset({"node_modules", "static_src", "__pycache__"})

# Calls whose string argument names a module or a model: lazy dependencies count too.
MODULE_STRING_CALLS = frozenset({"import_module", "__import__"})
MODEL_STRING_CALLS = frozenset({"get_model", "ForeignKey", "OneToOneField", "ManyToManyField"})


# --------------------------------------------------------------------------------------------
# Analyzer
# --------------------------------------------------------------------------------------------


def _call_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _string_args(node: ast.Call) -> list[str]:
    values = [*node.args, *(kw.value for kw in node.keywords if kw.arg in {"to", "name"})]
    return [v.value for v in values if isinstance(v, ast.Constant) and isinstance(v.value, str)]


def _resolve_relative(package: tuple[str, ...], level: int, module: str | None) -> list[str]:
    """Absolute dotted parts of ``from <level dots><module> import ...``."""
    base = list(package[: max(len(package) - (level - 1), 0)])
    return base + (module.split(".") if module else [])


def iter_references(path: Path, root: Path) -> Iterator[tuple[int, str]]:
    """Yield ``(lineno, dotted name)`` for every module or model a file depends on.

    Covers imports at any depth (functions, ``TYPE_CHECKING``, ``try``), relative imports,
    ``import_module`` / ``__import__`` strings and ``"app_label.Model"`` strings given to
    ``get_model`` and relation fields.
    """
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    package = path.relative_to(root).with_suffix("").parts[:-1]

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                parts = _resolve_relative(package, node.level, node.module)
            else:
                parts = (node.module or "").split(".")
            for alias in node.names:
                yield node.lineno, ".".join(p for p in [*parts, alias.name] if p)
        elif isinstance(node, ast.Call):
            name = _call_name(node)
            strings = _string_args(node)
            if name in MODULE_STRING_CALLS and strings:
                yield node.lineno, strings[0]
            elif name in MODEL_STRING_CALLS and strings:
                # get_model("lore", "Entity") or get_model / ForeignKey("lore.Entity").
                yield node.lineno, strings[0]


def iter_app_files(root: Path, app: str) -> Iterator[Path]:
    for path in sorted((root / app).rglob("*.py")):
        if not SKIPPED_DIRS.intersection(path.relative_to(root).parts):
            yield path


def existing_apps(root: Path, graph: dict[str, frozenset[str]]) -> list[str]:
    return [app for app in graph if (root / app).is_dir()]


def find_undeclared_apps(root: Path, graph: dict[str, frozenset[str]]) -> list[str]:
    """Top-level Django apps (directories with apps.py) missing from the dependency table."""
    return sorted(
        path.parent.name for path in root.glob("*/apps.py") if path.parent.name not in graph
    )


def find_violations(root: Path, graph: dict[str, frozenset[str]]) -> list[str]:
    """Every reference from an app to a project app it may not depend on."""
    violations = []
    for app in existing_apps(root, graph):
        allowed = graph[app] | {app}
        for path in iter_app_files(root, app):
            for lineno, reference in iter_references(path, root):
                target = reference.split(".")[0]
                if target in graph and target not in allowed:
                    rel = path.relative_to(root)
                    violations.append(f"{rel}:{lineno} {app} -> {target} ({reference})")
    violations += [f"undeclared app: {app}" for app in find_undeclared_apps(root, graph)]
    return violations


def find_contenttypes_references(root: Path, graph: dict[str, frozenset[str]]) -> list[str]:
    """References to django.contrib.contenttypes (GenericForeignKey, ContentType) in app code."""
    found = []
    for app in existing_apps(root, graph):
        for path in iter_app_files(root, app):
            for lineno, reference in iter_references(path, root):
                if reference.startswith("django.contrib.contenttypes") or reference.lower() in {
                    "contenttypes",
                    "contenttypes.contenttype",
                }:
                    found.append(f"{path.relative_to(root)}:{lineno} {reference}")
    return found


def parse_claude_md_table(text: str) -> dict[str, frozenset[str]]:
    """Read the ``| Level | App | May import from |`` table of CLAUDE.md."""
    graph = {}
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        if not line.lstrip().startswith("|") or len(cells) != 3:
            continue
        app_names = re.findall(r"`(\w+)`", cells[1])
        if app_names:
            graph[app_names[0]] = frozenset(re.findall(r"`(\w+)`", cells[2]))
    return graph


# --------------------------------------------------------------------------------------------
# Checks on the repository
# --------------------------------------------------------------------------------------------


def test_dependency_table_matches_claude_md():
    claude_md = (REPO_ROOT / "CLAUDE.md").read_text(encoding="utf-8")

    assert parse_claude_md_table(claude_md) == APP_DEPENDENCIES


def test_dependency_table_is_acyclic():
    list(TopologicalSorter(APP_DEPENDENCIES).static_order())  # raises CycleError on a cycle


def test_imports_follow_the_dependency_graph():
    assert find_violations(REPO_ROOT, APP_DEPENDENCIES) == []


def test_apps_do_not_use_contenttypes():
    assert find_contenttypes_references(REPO_ROOT, APP_DEPENDENCIES) == []


def _project_fields():
    for model in apps.get_models(include_auto_created=True):
        if model._meta.app_label in APP_DEPENDENCIES:
            for field in model._meta.get_fields(include_hidden=True):
                yield model, field


def test_no_generic_relations_in_project_models():
    offenders = [
        f"{model._meta.label}.{field.name}"
        for model, field in _project_fields()
        if isinstance(field, GenericForeignKey | GenericRelation)
        or (field.is_relation and field.related_model is ContentType)
    ]

    assert offenders == []


def test_no_document_type_field():
    offenders = [
        f"{model._meta.label}.{field.name}"
        for model, field in _project_fields()
        if field.name == "document_type"
    ]

    assert offenders == []


# --------------------------------------------------------------------------------------------
# Self-tests: the analyzer must catch every kind of upward dependency
# --------------------------------------------------------------------------------------------


@pytest.fixture
def fake_repo(tmp_path):
    """Write ``{relative path: source}`` files into a throwaway repository."""

    def write(files: dict[str, str]) -> Path:
        for relative, source in files.items():
            path = tmp_path / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(source, encoding="utf-8")
        return tmp_path

    return write


@pytest.mark.parametrize(
    ("relative", "source"),
    [
        pytest.param("lore/models.py", "import timeline\n", id="absolute-import"),
        pytest.param("lore/models.py", "from timeline.models import Era\n", id="from-import"),
        pytest.param(
            "lore/services/search.py", "from ...timeline import models\n", id="relative-escape"
        ),
        pytest.param("lore/views.py", "from .. import timeline\n", id="relative-root-name"),
        pytest.param(
            "lore/services/x.py",
            "def f():\n    from timeline.models import Era\n    return Era\n",
            id="function-level",
        ),
        pytest.param(
            "lore/x.py",
            "from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import timeline.models\n",
            id="type-checking",
        ),
        pytest.param(
            "lore/x.py",
            "import importlib\nm = importlib.import_module('timeline.models')\n",
            id="import-module",
        ),
        pytest.param("lore/x.py", "m = __import__('timeline')\n", id="dunder-import"),
        pytest.param(
            "lore/x.py",
            "from django.apps import apps\nEra = apps.get_model('timeline', 'Era')\n",
            id="get-model",
        ),
        pytest.param(
            "lore/models.py",
            "from django.db import models\nera = models.ForeignKey('timeline.Era', on_delete=1)\n",
            id="fk-string",
        ),
        pytest.param(
            "lore/migrations/0002_x.py",
            "from django.db import models\nf = models.ManyToManyField(to='timeline.era')\n",
            id="migration-m2m-string",
        ),
        pytest.param("accounts/tests/test_x.py", "from lore.tests import factories\n", id="tests"),
        pytest.param("theme/apps.py", "import accounts\n", id="theme-imports-nothing"),
    ],
)
def test_analyzer_flags_upward_dependencies(fake_repo, relative, source):
    root = fake_repo({relative: source})

    assert len(find_violations(root, APP_DEPENDENCIES)) == 1


def test_analyzer_accepts_downward_self_and_third_party_imports(fake_repo):
    root = fake_repo(
        {
            "cartography/models.py": (
                "from django.db import models\n"
                "from timeline.models import Era\n"
                "from lore.services import search\n"
                "from . import services\n"
                "from .services.tiling import generate\n"
                "parent = models.ForeignKey('cartography.WorldMap', on_delete=1)\n"
                "user = models.ForeignKey('accounts.User', on_delete=1)\n"
            ),
        }
    )

    assert find_violations(root, APP_DEPENDENCIES) == []


def test_analyzer_ignores_apps_not_created_yet(fake_repo):
    root = fake_repo({"accounts/models.py": "import os\n"})

    assert existing_apps(root, APP_DEPENDENCIES) == ["accounts"]
    assert find_violations(root, APP_DEPENDENCIES) == []


def test_analyzer_flags_undeclared_app(fake_repo):
    root = fake_repo({"rogue/apps.py": "", "rogue/models.py": "import lore\n"})

    assert find_violations(root, APP_DEPENDENCIES) == ["undeclared app: rogue"]


def test_analyzer_flags_contenttypes(fake_repo):
    root = fake_repo(
        {
            "lore/models.py": (
                "from django.contrib.contenttypes.fields import GenericForeignKey\n"
                "from django.db import models\n"
                "ct = models.ForeignKey('contenttypes.ContentType', on_delete=1)\n"
            ),
            "documents/models.py": "from django.contrib import contenttypes\n",
        }
    )

    assert len(find_contenttypes_references(root, APP_DEPENDENCIES)) == 3


def test_claude_md_parser_reads_backticked_cells():
    table = (
        "| Level | App | May import from |\n"
        "|---|---|---|\n"
        "| — | `theme` (presentation only) | nothing |\n"
        "| 2 | `lore` | `accounts`, `documents` |\n"
    )

    assert parse_claude_md_table(table) == {
        "theme": frozenset(),
        "lore": frozenset({"accounts", "documents"}),
    }


def test_cycle_detection_works():
    with pytest.raises(CycleError):
        list(TopologicalSorter({"a": {"b"}, "b": {"a"}}).static_order())
