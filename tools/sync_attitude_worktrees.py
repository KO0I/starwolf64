#!/usr/bin/env python3
"""Align existing attitude indicators across this repository's live worktrees."""
import argparse
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
EDITS = {
    "src/engine/fox_hud.c": (
        ("const s32 centerX = 160, centerY = 66, radius = 19;",
         "const s32 centerX = 160, centerY = 198, radius = 19;", 1),
    ),
    "tools/wasm/check-6dof-flight.mjs": (
        ("(66-25)*r.height/240", "(198-25)*r.height/240", 1),
    ),
    "tools/n64/flight.c": (
        ("((y + 67) << 2)", "((y + 199) << 2)", 1),
        ("((y + 66) << 2)", "((y + 198) << 2)", 1),
    ),
    "tools/check_6dof_rom.mjs": (
        ("green(x,66)", "green(x,198)", 2),
        ("green(x,68)", "green(x,200)", 1),
        ("green(x,69)", "green(x,201)", 1),
        ("for(let y=45;y<=87;y++)", "for(let y=177;y<=219;y++)", 1),
        ("(y-66)**2", "(y-198)**2", 1),
        ("[[160,86],[180,66],[160,46],[140,66]]",
         "[[160,218],[180,198],[160,178],[140,198]]", 1),
    ),
    "docs/n64-6dof.md": (
        ("attitude indicator appears above\nthe ship.",
         "attitude indicator appears below\nthe ship.", 1),
    ),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    raw = subprocess.check_output(
        ["git", "-C", str(ROOT), "worktree", "list", "--porcelain"], text=True)
    roots = [Path(line[9:]) for line in raw.splitlines()
             if line.startswith("worktree ") and Path(line[9:]).is_dir()]
    pending = []
    implemented = 0
    for root in roots:
        found = False
        for name, edits in EDITS.items():
            path = root / name
            if not path.is_file():
                continue
            before = path.read_text()
            if not any(old in before or new in before for old, new, count in edits):
                continue
            found = True
            after = before
            for old, new, count in edits:
                old_count, new_count = after.count(old), after.count(new)
                if old_count == count and new_count == 0:
                    after = after.replace(old, new)
                elif old_count != 0 or new_count != count:
                    raise ValueError(f"Unexpected placement in {path}: {old!r}")
            if after != before:
                pending.append((path, before, after))
        implemented += found
    if args.apply:
        from datetime import datetime, timezone
        backup = ROOT / "build/attitude-placement" / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        for path, before, after in pending:
            root = next(root for root in roots if path.is_relative_to(root))
            saved = backup / root.name / path.relative_to(root)
            saved.parent.mkdir(parents=True, exist_ok=True)
            saved.write_text(before)
            path.write_text(after)
    for path, _, _ in pending:
        print(("Updated " if args.apply else "Stale ") + str(path))
    changed_roots = {next(root for root in roots if path.is_relative_to(root))
                     for path, _, _ in pending}
    print(f"{len(roots)} live worktrees, {implemented} with existing indicators; "
          f"{len(pending)} {'updated' if args.apply else 'stale'} files in {len(changed_roots)} worktrees")
    return int(bool(pending) and not args.apply)


if __name__ == "__main__":
    raise SystemExit(main())
