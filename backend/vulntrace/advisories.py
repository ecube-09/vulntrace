"""Offline advisory matches against literal, stored package metadata."""
import ast
from pathlib import PurePosixPath

from packaging.specifiers import SpecifierSet
from packaging.version import Version


REQUESTS_TLS = {
    "id": "CVE-2024-35195",
    "package": "requests",
    "affected": "<2.32.0",
    "url": "https://github.com/advisories/GHSA-9wx4-h78v-vm56",
}


def match(path: str, source: str) -> dict | None:
    if PurePosixPath(path).parts[-2:] != ("requests", "__version__.py"):
        return None
    try:
        statements = ast.parse(source).body
    except (SyntaxError, ValueError, RecursionError):
        return None
    fields = {}
    for stmt in statements:
        if not isinstance(stmt, ast.Assign):
            continue
        for target in stmt.targets:
            if isinstance(target, ast.Name) and target.id in {"__title__", "__version__"}:
                fields[target.id] = stmt.value
    title = fields.get("__title__")
    value = fields.get("__version__")
    if not isinstance(title, ast.Constant) or title.value != "requests":
        return None
    if not isinstance(value, ast.Constant) or not isinstance(value.value, str):
        return None
    try:
        release = Version(value.value)
    except ValueError:
        return None
    if not SpecifierSet(REQUESTS_TLS["affected"]).contains(release, prereleases=True):
        return None
    return {"rule": REQUESTS_TLS["id"], "kind": "advisory_version_match",
            "package_version": value.value, "advisory": REQUESTS_TLS,
            "line": value.lineno, "column": value.col_offset + 1,
            "message": f"Requests {release} matches the affected range <2.32.0 for the session TLS verification advisory."}
