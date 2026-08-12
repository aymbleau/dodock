"""Check that every relative import inside ui/src resolves to a real export.

Run from the repo root; exits non-zero and prints every problem it found.

@framework/ui is the one package in this repo whose source is never compiled
here. It ships raw .vue/.ts and is symlinked into the consuming app, which
compiles it in place (see ui/vite/index.js); ui/package.json has no scripts, so
no build and no typecheck in this pipeline ever parses these files. The first
thing that does is a downstream app's `vite build`, inside the press docker
build, nine minutes in.

That is how the ft-pr-41651 port (94148dea9e) shipped. It correctly renamed the
frappe-ui `internals` subpath to `experimental` in ImageField.vue, and in the
same hunk rewrote its two sibling imports from "./types" to "../types" — the
upstream path, from before dodock moved the field components into Fields/. The
symbols were still in Fields/types.ts, so deploy candidate build ma8msskbuo died
on

    [@vue/compiler-sfc] Unresolvable type reference or unsupported built-in
    utility type
    ui/src/components/Fields/ImageField.vue
    50 |  const props = defineProps<FieldComponentProps>();

blocking every release group carrying a @framework/ui consumer. A type import
that resolves to nothing is invisible to esbuild, which erases it; it only
surfaces when something actually resolves the type, or — for a value import,
which the same commit also broke — at rollup link time.

So: resolve every relative specifier under ui/src and confirm the named bindings
exist. Cheap, no node_modules, and it fails in the Lint stage instead of in a
deploy. The companion check_package_exports.py guards the same package's
exports map, for the same reason.

Deliberately conservative — a target this cannot read exports from (a .vue file,
or a barrel re-exporting from a bare package) is treated as opaque rather than
guessed at, so a finding here is a real one.
"""

import os
import re
import sys
from pathlib import Path

PACKAGE = "ui/src"
CODE_SUFFIXES = (".ts", ".js", ".vue", ".mts", ".mjs")
# Tried in order against a bare specifier, the way vite resolves one.
RESOLVE_SUFFIXES = (".ts", ".vue", ".js", ".mts", ".mjs", "/index.ts", "/index.js")

BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
SCRIPT_BLOCK = re.compile(r"<script\b[^>]*>(.*?)</script>", re.DOTALL | re.IGNORECASE)
# `import ... from "./x"` and `export ... from "./x"` — a broken re-export fails
# exactly like a broken import. Named bindings are captured when braced.
RELATIVE_SPECIFIER = re.compile(
	r"""(?:import|export)\s+
	    (?:type\s+)?
	    (?:(?P<named>\{[^}]*\})|[^;'"]*?)?
	    \s*from\s*["'](?P<spec>\.[^"']*)["']""",
	re.VERBOSE | re.DOTALL,
)
BARE_IMPORT = re.compile(r"""import\s+["'](?P<spec>\.[^"']*)["']""")
DECLARATION = re.compile(
	r"export\s+(?:declare\s+)?(?:default\s+)?(?:async\s+)?"
	r"(?:const|let|var|function|class|interface|type|enum)\s+(\w+)"
)
EXPORT_LIST = re.compile(r"export\s+(?:type\s+)?\{([^}]*)\}(?!\s*from\s*[\"']\.)")
EXPORT_LIST_FROM = re.compile(r"export\s+(?:type\s+)?\{([^}]*)\}\s*from\s*[\"'](\.[^\"']*)[\"']")
EXPORT_STAR = re.compile(r"export\s+\*\s+from\s*[\"'](\.[^\"']*)[\"']")
EXPORT_STAR_BARE = re.compile(r"export\s+\*\s+from\s*[\"'][^.\"']")

OPAQUE = object()


def strip_comments(text: str) -> str:
	"""Drop comments so a commented-out import is not read as a real one."""
	text = BLOCK_COMMENT.sub("", text)
	return "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("//"))


def source_of(path: Path) -> str:
	"""The code of a file: for an SFC, only its <script> blocks."""
	text = path.read_text(encoding="utf8", errors="replace")
	if path.suffix == ".vue":
		text = "\n".join(SCRIPT_BLOCK.findall(text))
	return strip_comments(text)


def resolve(importer: Path, specifier: str) -> Path | None:
	# normpath, not Path.resolve: a bench checks this repo out through symlinked
	# app directories, and resolving them would make paths incomparable to root.
	base = Path(os.path.normpath(importer.parent / specifier))
	if base.suffix and base.suffix not in CODE_SUFFIXES:
		# ./style.css, ./logo.svg — nothing to check beyond existence.
		return base if base.is_file() else None
	for suffix in ("", *RESOLVE_SUFFIXES):
		candidate = Path(f"{base}{suffix}")
		if candidate.is_file():
			return candidate
	return None


def names_in(clause: str) -> list[str]:
	"""The bindings an `{ a, type b, c as d }` clause introduces, as written."""
	names = []
	for part in clause.strip("{} \n\t").split(","):
		part = part.strip().removeprefix("type ").strip()
		if part:
			names.append(part.split(" as ")[0].strip())
	return names


def exported_names(path: Path, seen: frozenset[Path] = frozenset()):
	"""What `path` exports, or OPAQUE when that cannot be established."""
	if path.suffix not in (".ts", ".mts", ".js", ".mjs") or path in seen:
		# A .vue module's export is its component; named imports off one are not
		# something this check can speak to.
		return OPAQUE

	text = source_of(path)
	if EXPORT_STAR_BARE.search(text):
		return OPAQUE

	names = set(DECLARATION.findall(text))
	for clause in EXPORT_LIST.findall(text):
		names.update(names_in(clause))
	for clause, _ in EXPORT_LIST_FROM.findall(text):
		# `export { a as b } from "./x"` — the *local* name is what lands here.
		names.update(
			name.split(" as ")[-1].strip() for name in clause.strip("{} \n\t").split(",") if name.strip()
		)
	for specifier in EXPORT_STAR.findall(text):
		target = resolve(path, specifier)
		if target is None:
			continue
		inherited = exported_names(target, seen | {path})
		if inherited is OPAQUE:
			return OPAQUE
		names.update(inherited)
	return names


def display(path: Path, root: Path) -> str:
	"""Repo-relative when it can be — an import may point outside the tree."""
	try:
		return path.relative_to(root).as_posix()
	except ValueError:
		return path.as_posix()


def check(path: Path, root: Path) -> list[str]:
	rel = display(path, root)
	text = source_of(path)
	errors = []

	specifiers = [(m.group("spec"), m.group("named")) for m in RELATIVE_SPECIFIER.finditer(text)]
	specifiers += [(m.group("spec"), None) for m in BARE_IMPORT.finditer(text)]

	for specifier, named in specifiers:
		target = resolve(path, specifier)
		if target is None:
			errors.append(f'{rel}: "{specifier}" resolves to no file')
			continue
		if not named:
			continue
		available = exported_names(target)
		if available is OPAQUE:
			continue
		for name in names_in(named):
			if name not in available:
				errors.append(
					f'{rel}: "{specifier}" does not export {name} (resolved to {display(target, root)})'
				)
	return errors


def main() -> int:
	root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
	package = root / PACKAGE
	if not package.is_dir():
		print(f"{PACKAGE} not found under {root} — run this from the repo root")
		return 1

	files = sorted(
		p for p in package.rglob("*") if p.suffix in CODE_SUFFIXES and "node_modules" not in p.parts
	)
	errors = [e for path in files for e in check(path, root)]

	for error in errors:
		print(error)
	if errors:
		print(f"\n{len(errors)} broken import(s). See {Path(__file__).name} for what this guards.")
		return 1

	print(f"{PACKAGE} imports OK ({len(files)} files)")
	return 0


if __name__ == "__main__":
	sys.exit(main())
