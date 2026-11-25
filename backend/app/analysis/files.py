"""File-level model for the Imports view (SPEC §9.4, §9.6): which Python, TypeScript and
JavaScript files exist, what kind each one is, and which files, databases, services and API
clients each one imports."""

import posixpath
import sys
from dataclasses import replace
from pathlib import Path

from app.analysis.containers import Detected
from app.analysis.externals import ExternalResult
from app.analysis.filekind import Evidence, classify, display_name
from app.analysis.graph import ALIAS_PREFIXES, FileGraph, _js_pkg
from app.analysis.parse import extract_imports, read_js_file
from app.analysis.scan import SUPPORTED, ScanResult
from app.models import FileImport, SourceFile
from app.render.escape import make_id

STDLIB = set(sys.stdlib_module_names)


def _py_evidence(root: Path, path: str, local: set[str], base: str) -> Evidence:
    """Python file: its text and the third-party top-level packages it imports."""
    text = (root / path).read_text(encoding="utf-8", errors="replace")
    pk = {
        i.module.split(".")[0]
        for i in extract_imports(root / path, path, "python")
        if i.module and not i.level
    }
    return Evidence(path, text, False, pk - local, base=base)


def _py_local_roots(detected: list[Detected]) -> set[str]:
    """Top-level names that are the repo's own modules, not packages (so not drawn as such)."""
    out: set[str] = set()
    for d in detected:
        base = d.container.path
        for f in d.files:
            if not f.endswith(".py"):
                continue
            rel = f if base == "." else f.removeprefix(base + "/")
            rel = rel.removeprefix("src/")
            out.add(posixpath.splitext(rel.split("/")[0])[0])
    return out


def build_file_model(
    root: Path,
    scan: ScanResult,
    detected: list[Detected],
    file_comp: dict[str, str],
    graph: FileGraph,
    ext: ExternalResult,
    used: set[str],
) -> tuple[list[SourceFile], list[FileImport]]:
    """Python, TypeScript and JavaScript files of every container (with a component), with ids."""
    owner = {p: d.container.id for d in detected for p in d.files}
    by_ext = {e.id: e for e in ext.externals}
    info: dict[str, tuple[Evidence, int]] = {}
    local = _py_local_roots(detected)
    base = {p: d.container.path for d in detected for p in d.files}
    for f in scan.files:
        if f.language not in SUPPORTED or f.path not in file_comp or f.path not in owner:
            continue
        try:
            if f.language == "python":
                info[f.path] = (_py_evidence(root, f.path, local, base[f.path]), f.loc)
                continue
            js = read_js_file(root / f.path, f.path, f.language)
        except Exception:  # noqa: BLE001 - counted as a parse failure by the graph stage
            continue
        pk: set[str] = set()
        for imp in js.imports:
            s = imp.module
            if s and not s.startswith(".") and not s.startswith(ALIAS_PREFIXES):
                pk.add(_js_pkg(s.removeprefix("node:")))
        info[f.path] = (Evidence(f.path, js.text, js.has_jsx, pk, base=base[f.path]), f.loc)

    ext_of: dict[str, set[str]] = {}
    for (src, eid), _n in graph.externals.items():
        ext_of.setdefault(src, set()).add(eid)

    files: list[SourceFile] = []
    ids: dict[str, str] = {}
    for path in sorted(info):
        ev, loc = info[path]
        kinds = {by_ext[e].kind for e in ext_of.get(path, set()) if e in by_ext}
        ev = replace(
            ev, db_external="database" in kinds, service_external=bool(kinds - {"database"})
        )
        ids[path] = make_id(f"f_{path}", used)
        files.append(
            SourceFile(
                id=ids[path],
                path=path,
                name=display_name(path),
                kind=classify(ev),
                container=owner[path],
                loc=loc,
                packages=sorted(ev.packages - STDLIB if path.endswith(".py") else ev.packages),
            )
        )

    edges: dict[tuple[str, str], int] = {}
    for (src, dst), n in graph.files.items():
        if src in ids and dst in ids:
            edges[(ids[src], ids[dst])] = n
    for (src, eid), n in graph.externals.items():
        if src in ids:
            edges[(ids[src], eid)] = n
    imports = [FileImport(source=s, target=t, count=n) for (s, t), n in sorted(edges.items())]
    return files, imports
