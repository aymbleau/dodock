"""Check that every package.json "exports" map is a usable subpath map.

Run from the repo root; exits non-zero and prints every problem it found.

`validate-json` in .gitlab-ci.yml already rejects package.json files that are not
valid JSON — ui/package.json has been corrupted by bad merges and bad ports more
than five times. But valid JSON is not enough. The ft-pr-41671 port (904dcaf9af)
dropped ten subpath exports from ui/package.json and pasted a peerDependencies
block *inside* "exports"; the file stayed valid JSON, so nothing complained until
the press deploy build failed with

    Missing "./vite" specifier in "@framework/ui" package

three days and several release groups later. These checks catch that shape:

- a key inside "exports" that is neither "." nor a "./" subpath (that is what a
  stray peerDependencies/dependencies block looks like),
- an export whose target file does not exist (a rename or a move that missed the
  map),
- ui/package.json losing "./vite", the one subpath every frappe-ui SPA imports
  from its vite.config.js and therefore the one that breaks every app's build.
"""

import json
import sys
from pathlib import Path

# Subpaths that must never disappear again, per package.
REQUIRED_EXPORTS = {
	"ui/package.json": ["./vite"],
}


def iter_package_jsons(root: Path):
	for path in sorted(root.rglob("package.json")):
		if "node_modules" not in path.parts:
			yield path


def target_paths(condition) -> list[str]:
	"""The file paths an exports entry points at, whatever its condition shape.

	"import" and "types" usually name the same file — report it once.
	"""
	if isinstance(condition, str):
		return [condition]
	if isinstance(condition, dict):
		return list(dict.fromkeys(t for value in condition.values() for t in target_paths(value)))
	return []


def check(path: Path, root: Path) -> list[str]:
	rel = path.relative_to(root).as_posix()
	exports = json.loads(path.read_text()).get("exports")
	if not isinstance(exports, dict):
		return []

	errors = []
	for key, condition in exports.items():
		if key != "." and not key.startswith("./"):
			errors.append(f'{rel}: "{key}" is not a subpath — a package.json key was pasted inside "exports"')
			continue
		for target in target_paths(condition):
			# "./*" and friends stand for a directory; there is no single file to stat.
			if "*" in target:
				continue
			if not (path.parent / target).exists():
				errors.append(f'{rel}: "{key}" points at {target}, which does not exist')

	for required in REQUIRED_EXPORTS.get(rel, []):
		if required not in exports:
			errors.append(f'{rel}: "{required}" is missing from "exports"')

	return errors


def main() -> int:
	root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
	errors = [e for path in iter_package_jsons(root) for e in check(path, root)]

	for error in errors:
		print(error)
	if errors:
		print(f"\n{len(errors)} broken export(s). See {Path(__file__).name} for what this guards.")
		return 1

	print("package.json exports maps OK")
	return 0


if __name__ == "__main__":
	sys.exit(main())
