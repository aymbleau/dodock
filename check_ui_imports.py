"""Check that every import inside ui/src resolves to something real.

Run from the repo root; exits non-zero and prints every problem it found.
`--self-test` instead runs the parser over the shapes below, so the guard can
prove it still detects the incidents it was written for.

@framework/ui is the one package in this repo whose source is never compiled
here. It ships raw .vue/.ts and is symlinked into the consuming app, which
compiles it in place (see ui/vite/index.js); ui/package.json has no scripts, and
there is no vitest config at the repo root or under ui/, so no build, no test and
no typecheck in this pipeline ever parses these files. The first thing that does
is a downstream app's `vite build`, inside the press docker build, nine minutes
in.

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

So, two passes over every specifier under ui/src:

- Relative ones are resolved on disk and their named bindings confirmed to exist.
- Bare ones name a package the host app installs, which is not on disk here. The
  package must at least be declared in ui/package.json — an import that resolves
  only because some other dependency happens to hoist it is one `yarn upgrade`
  away from the same nine-minute failure — and for packages listed in
  KNOWN_SUBPATHS the subpath must be one we know exists. That second half is the
  other half of the same broken hunk: `frappe-ui/internals` → `frappe-ui/…` is a
  bare subpath rename, and so was `Missing "./vite" specifier in "@framework/ui"`
  a week earlier. Nothing checked either.

Cheap, no node_modules, and it fails in the Lint stage instead of in a deploy.
The companion check_package_exports.py guards this package's own exports map,
for the same reason.

Deliberately conservative — a target this cannot read exports from (a .vue file,
or a barrel re-exporting from a bare package) is treated as opaque rather than
guessed at, so a finding here is a real one.
"""

import json
import os
import re
import sys
from pathlib import Path

PACKAGE = "ui/src"
PACKAGE_MANIFEST = "ui/package.json"
CODE_SUFFIXES = (".ts", ".js", ".vue", ".mts", ".mjs")
# Tried in order against a bare specifier, the way vite resolves one.
RESOLVE_SUFFIXES = (".ts", ".vue", ".js", ".mts", ".mjs", "/index.ts", "/index.js")
MANIFEST_FIELDS = ("dependencies", "peerDependencies", "devDependencies")

# Not packages: the host app's bundler synthesises these. `~icons/*` is
# unplugin-icons' virtual prefix, `virtual:` is vite's own, `node:` is the
# runtime's.
VIRTUAL_PREFIXES = ("~icons/", "virtual:", "node:")

# Subpaths ui/src may import off a package that curates its exports map. Only
# packages listed here are subpath-checked; for anything else a subpath is none
# of this guard's business. Adding an entry means confirming it exists in the
# version ui/package.json depends on — that is the point of the list.
KNOWN_SUBPATHS = {
	"frappe-ui": {"code-editor", "editor", "editor-style.css", "experimental", "icons", "list"},
}

BLOCK_COMMENT = re.compile(r"/\*.*?\*/", re.DOTALL)
SCRIPT_BLOCK = re.compile(r"<script\b[^>]*>(.*?)</script>", re.DOTALL | re.IGNORECASE)
# `import ... from "x"` and `export ... from "x"` — a broken re-export fails
# exactly like a broken import. The clause is everything between the keyword and
# `from`; it is matched as a whole and its braces picked out afterwards, so a
# default import standing in front of them ("import Foo, { Bar } from") does not
# hide them. Restricted to characters an import clause can hold, so it can never
# run backwards over a preceding statement.
SPECIFIER = re.compile(
	r"""(?:^|[\s;}])(?:import|export)\s+
	    (?P<clause>[\w$*,{}\s]*?)
	    \s*from\s*["'](?P<spec>[^"']+)["']""",
	re.VERBOSE | re.DOTALL | re.MULTILINE,
)
SIDE_EFFECT_IMPORT = re.compile(r"""import\s+["'](?P<spec>[^"']+)["']""")
# `defineAsyncComponent(() => import("./FileUploadDialog.vue"))` — a lazy route or
# component breaks the host's build just as loudly as a static one. Only literals:
# `import(/* @vite-ignore */ url)` has no path to check.
DYNAMIC_IMPORT = re.compile(r"""import\s*\(\s*["'](?P<spec>[^"']+)["']""")
NAMED_CLAUSE = re.compile(r"\{([^}]*)\}")
DECLARATION = re.compile(
	r"export\s+(?:declare\s+)?(?:default\s+)?(?:async\s+)?"
	r"(?:const|let|var|function|class|interface|type|enum)\s+(\w+)"
)
# A list with no `from` declares local names; one with a `from` — relative or
# bare — re-exports, and there the *exported* name is what lands on this module.
EXPORT_LIST = re.compile(r"export\s+(?:type\s+)?\{([^}]*)\}(?!\s*from\s*[\"'])")
EXPORT_LIST_FROM = re.compile(r"export\s+(?:type\s+)?\{([^}]*)\}\s*from\s*[\"'][^\"']+[\"']")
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


def named_of(clause: str) -> str | None:
	"""The braced part of an import clause, if it has one.

	`import * as ns from "./x"` has none: what is read off a namespace binding is
	beyond a regex, so it stays unchecked rather than guessed at.
	"""
	match = NAMED_CLAUSE.search(clause or "")
	return match.group(1) if match else None


def specifiers_in(text: str) -> list[tuple[str, str | None]]:
	"""Every specifier the code imports from, with its named clause if braced."""
	found = [(m.group("spec"), named_of(m.group("clause"))) for m in SPECIFIER.finditer(text)]
	found += [(m.group("spec"), None) for m in SIDE_EFFECT_IMPORT.finditer(text)]
	found += [(m.group("spec"), None) for m in DYNAMIC_IMPORT.finditer(text)]
	return found


def names_in(clause: str) -> list[str]:
	"""The bindings an `{ a, type b, c as d }` clause introduces, as written."""
	names = []
	for part in clause.strip("{} \n\t").split(","):
		part = part.strip().removeprefix("type ").strip()
		if part:
			names.append(part.split(" as ")[0].strip())
	return names


def exported_as(clause: str) -> list[str]:
	"""The names an `export { a, type b, c as d } from …` clause puts on a module."""
	names = []
	for part in clause.strip("{} \n\t").split(","):
		part = part.strip().removeprefix("type ").strip()
		if part:
			names.append(part.split(" as ")[-1].strip())
	return names


def package_of(specifier: str) -> str:
	"""The package a bare specifier addresses: @scope/name, or name."""
	parts = specifier.split("/")
	return "/".join(parts[:2]) if specifier.startswith("@") else parts[0]


def declared_packages(root: Path) -> set[str]:
	"""Every package ui/package.json declares, in any dependency field, plus itself.

	The package's own name counts: a self-reference ("@framework/ui" in a story's
	usage snippet, or a real self-import) resolves in every host app, since that
	app installs this package under that name.
	"""
	manifest = json.loads((root / PACKAGE_MANIFEST).read_text(encoding="utf8"))
	declared = {name for field in MANIFEST_FIELDS for name in (manifest.get(field) or {})}
	if manifest.get("name"):
		declared.add(manifest["name"])
	return declared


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
	for clause in EXPORT_LIST_FROM.findall(text):
		names.update(exported_as(clause))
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


def check_bare(rel: str, specifier: str, declared: set[str]) -> list[str]:
	"""Findings for a specifier naming a package rather than a file."""
	if specifier.startswith(VIRTUAL_PREFIXES):
		return []

	package = package_of(specifier)
	if package not in declared:
		return [
			f'{rel}: imports "{specifier}" but {PACKAGE_MANIFEST} declares no {package} — '
			f"it resolves only while something else hoists it"
		]

	known = KNOWN_SUBPATHS.get(package)
	# "leaflet/dist/images/marker-icon.png?url" — the query is vite's, not the path's.
	subpath = specifier[len(package) :].lstrip("/").split("?")[0]
	if subpath and known is not None and subpath not in known:
		return [f'{rel}: "{specifier}" is not a known {package} subpath ({", ".join(sorted(known))})']
	return []


def check(path: Path, root: Path, declared: set[str]) -> list[str]:
	rel = display(path, root)
	errors = []

	for specifier, named in specifiers_in(source_of(path)):
		if not specifier.startswith("."):
			errors += check_bare(rel, specifier, declared)
			continue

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


# Every case is a shape that reached develop, or the shape of a hole that let one
# through. `expected` is the named bindings the parser must see — None where the
# import binds nothing this guard can follow.
PARSE_CASES = (
	# ImageField.vue, ported from a shallower upstream path onto symbols that live
	# one directory down. The outage this guard exists for.
	("relative named", 'import { DocKey } from "../types";', "../types", ["DocKey"]),
	# A default import in front of the braces used to hide them: the specifier was
	# checked for existence, its bindings never. Exactly what this guard is for.
	("default and named", 'import Foo, { Missing } from "./types";', "./types", ["Missing"]),
	("type-only named", 'import type { FieldComponentProps } from "./t";', "./t", ["FieldComponentProps"]),
	(
		"mixed type in clause",
		'import { DocKey, type FieldMeta } from "./types";',
		"./types",
		["DocKey", "FieldMeta"],
	),
	("multiline named", 'import {\n\tA,\n\tB,\n} from "./types";', "./types", ["A", "B"]),
	("aliased named", 'import { A as B } from "./types";', "./types", ["A"]),
	# A namespace binding is one name; what is read off it is beyond a regex.
	("namespace", 'import * as ns from "./types";', "./types", None),
	("default only", 'import Field from "./ImageField.vue";', "./ImageField.vue", None),
	("re-export", 'export { A } from "./types";', "./types", ["A"]),
	(
		"bare subpath",
		'import { InputLabel } from "frappe-ui/experimental";',
		"frappe-ui/experimental",
		["InputLabel"],
	),
	("side-effect", 'import "./styles.css";', "./styles.css", None),
	# A lazily loaded component is still a path a port can break.
	("dynamic", 'defineAsyncComponent(() => import("./ImageCropper.vue"));', "./ImageCropper.vue", None),
)

# What a module puts on itself when it re-exports. `export { a as b } from "pkg"`
# exports b, not a — reading the near side made a barrel look like it exported
# names it does not, and hid the ones it does.
EXPORT_CASES = (
	("plain", "{ A, B }", ["A", "B"]),
	("aliased", "{ A as B }", ["B"]),
	("type-prefixed", "{ type A }", ["A"]),
)

# Bare specifiers, against a manifest declaring only frappe-ui.
BARE_CASES = (
	# The rename that broke ImageField's other import line. `internals` is gone
	# from frappe-ui; nothing here noticed.
	("unknown subpath", "frappe-ui/internals", True),
	("known subpath", "frappe-ui/experimental", False),
	("package root", "frappe-ui", False),
	# reka-ui was imported for months while declared nowhere, resolving only
	# because frappe-ui hoisted it.
	("undeclared package", "reka-ui", True),
	("undeclared scoped package", "@vueuse/core", True),
	("virtual module", "~icons/lucide/check-check", False),
)


def self_test() -> int:
	"""Run the parser over the shapes above; print each and fail on any mismatch."""
	failures = 0

	for label, source, specifier, expected in PARSE_CASES:
		found = specifiers_in(source)
		got_spec, named = found[0] if found else (None, None)
		got = names_in(named) if named else None
		ok = got_spec == specifier and got == expected
		failures += not ok
		print(f"  [{'ok' if ok else 'FAIL'}] parse {label}: {got_spec!r} {got}")

	for label, clause, expected in EXPORT_CASES:
		got = exported_as(clause)
		ok = got == expected
		failures += not ok
		print(f"  [{'ok' if ok else 'FAIL'}] re-export {label}: {got}")

	for label, specifier, should_report in BARE_CASES:
		reported = bool(check_bare("fixture", specifier, {"frappe-ui"}))
		ok = reported == should_report
		failures += not ok
		print(f"  [{'ok' if ok else 'FAIL'}] bare {label}: {'reported' if reported else 'accepted'}")

	total = len(PARSE_CASES) + len(EXPORT_CASES) + len(BARE_CASES)
	if failures:
		print(
			f"\n{failures}/{total} self-test case(s) failed — the guard no longer catches what it claims to"
		)
		return 1
	print(f"\nself-test OK ({total} cases)")
	return 0


def main() -> int:
	argv = [a for a in sys.argv[1:] if a != "--self-test"]
	if len(argv) != len(sys.argv[1:]):
		return self_test()

	root = Path(argv[0] if argv else ".").resolve()
	package = root / PACKAGE
	if not package.is_dir():
		print(f"{PACKAGE} not found under {root} — run this from the repo root")
		return 1

	declared = declared_packages(root)
	files = sorted(
		p for p in package.rglob("*") if p.suffix in CODE_SUFFIXES and "node_modules" not in p.parts
	)
	errors = [e for path in files for e in check(path, root, declared)]

	for error in errors:
		print(error)
	if errors:
		print(f"\n{len(errors)} broken import(s). See {Path(__file__).name} for what this guards.")
		return 1

	print(f"{PACKAGE} imports OK ({len(files)} files)")
	return 0


if __name__ == "__main__":
	sys.exit(main())
