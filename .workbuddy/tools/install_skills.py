"""Install or update all Zion skills from this checkout (Python 3.8+)."""

import argparse
from contextlib import ExitStack, contextmanager
import filecmp
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

from sync_skills import (SKILLS, TARGETS, USER_META, check_directory, target_paths,
                         validate_source_files, walk)

ROOT = Path(__file__).resolve().parents[2]


@contextmanager
def install_lock(root):
    # Keep the lock file so concurrent processes always lock the same file.
    path = root / ".zion-install.lock"
    with path.open("a+b") as handle:
        if handle.tell() == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise OSError(f"Another Zion installation is running in {root}") from error
        yield


def skill_files(directory):
    if directory.is_symlink() or not directory.is_dir():
        raise OSError(f"Expected a regular skill directory: {directory}")
    for path in directory.rglob("*"):
        if path.is_symlink() or not (path.is_dir() or path.is_file()):
            raise OSError(f"Unsupported entry in skill directory: {path}")
    return walk(str(directory))


def read_sources():
    sources = {}
    for name in SKILLS:
        directory = ROOT / name
        files = skill_files(directory)
        text = (directory / "SKILL.md").read_text(encoding="utf-8")
        header = re.match(r"^---\n(.*?)\n---(?:\n|$)", text, re.DOTALL)
        if not header or not re.search(rf"^name:\s*{name}\s*$", header[1], re.MULTILINE):
            raise ValueError(f"Invalid SKILL.md entry: {directory}")
        validate_source_files(str(directory), files)
        sources[name] = files
    return sources


def target_roots(target):
    home = Path.home()
    paths = target_paths(home)
    if target not in paths:
        raise ValueError(f"Unknown target: {target}")
    check_directory(paths[target])
    primary = Path(paths[target]).resolve()
    if target != "codex":
        return primary, []
    legacy = {(home / ".codex" / "skills").resolve()}
    if os.environ.get("CODEX_HOME"):
        legacy.add((Path(os.environ["CODEX_HOME"]).expanduser() / "skills").resolve())
    # A custom CODEX_HOME must never turn another host's skills into a migration source.
    reserved = {Path(path).resolve() for path in paths.values()}
    reserved.add((home / '.workbuddy' / 'skills').resolve())
    return primary, sorted(
        root for root in legacy - reserved
        if root.is_dir() and any(os.path.lexists(root / name) for name in SKILLS)
    )


def same_files(source, destination):
    current = skill_files(destination)
    return source.keys() == current.keys() and all(
        filecmp.cmp(source[name], current[name], shallow=False) for name in source
    )


def install(target):
    sources = read_sources()
    primary, legacy = target_roots(target)
    roots = sorted([primary, *legacy])
    for root in roots:
        for name in sources:
            if (root / name).resolve() == (ROOT / name).resolve():
                raise OSError(f"Installation would overwrite the source: {root / name}")
    primary.mkdir(parents=True, exist_ok=True)

    with ExitStack() as locks:
        for root in roots:
            locks.enter_context(install_lock(root))
        changes, old_copies = {}, []
        for name, files in sources.items():
            destination = primary / name
            installed = destination.exists() or destination.is_symlink()
            if not installed or not same_files(files, destination):
                changes[name] = "Updated" if installed else "Installed"
                if installed:
                    old_copies.append(destination)
            for root in legacy:
                old = root / name
                if old.exists() or old.is_symlink():
                    skill_files(old)
                    old_copies.append(old)
                    changes.setdefault(name, "Migrated")

        if not changes:
            print(f"All Zion skills are up to date in {primary}")
            return

        # Stage on the destination filesystem. Store backups outside skill discovery.
        with tempfile.TemporaryDirectory(prefix=".zion-stage-", dir=primary.parent) as temp:
            staged = Path(temp)
            replacements = [name for name in changes if changes[name] != "Migrated"]
            for name in replacements:
                for relative, source in sources[name].items():
                    output = staged / name / relative
                    output.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, output)
                # Local client metadata belongs to this machine. Prefer the current
                # installation over older copies when migrating to a new directory.
                for old in old_copies:
                    if old.name != name:
                        continue
                    for metadata in old.rglob(USER_META):
                        output = staged / name / metadata.relative_to(old)
                        if metadata.is_file() and not output.exists():
                            output.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copy2(metadata, output)
                if not same_files(sources[name], staged / name):
                    raise OSError(f"Staged copy did not verify: {name}")

            backups, moved, activated = {}, [], []
            try:
                for old in old_copies:
                    if old.parent not in backups:
                        backup_root = old.parent.parent / "zion-backups"
                        backup_root.mkdir(exist_ok=True)
                        prefix = time.strftime("%Y%m%d-%H%M%S-")
                        backups[old.parent] = Path(tempfile.mkdtemp(prefix=prefix, dir=backup_root))
                    backup = backups[old.parent] / old.name
                    old.rename(backup)
                    moved.append((backup, old))
                for name in replacements:
                    (staged / name).rename(primary / name)
                    activated.append(name)
            except (OSError, KeyboardInterrupt):
                for name in reversed(activated):
                    try:
                        (primary / name).rename(staged / name)
                    except OSError as error:
                        print(f"Could not roll back {primary / name}: {error}", file=sys.stderr)
                for backup, original in reversed(moved):
                    try:
                        if original.exists() or original.is_symlink():
                            raise FileExistsError(original)
                        backup.rename(original)
                    except OSError as error:
                        print(f"Restore {backup} to {original}: {error}", file=sys.stderr)
                raise

        for name in sources:
            print(f"{changes.get(name, 'Unchanged')}: {name}")
        print(f"Skills directory: {primary}")
        for backup in backups.values():
            print(f"Backup: {backup}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--target", choices=sorted(TARGETS), default="codex")
    args = parser.parse_args()
    try:
        install(args.target)
    except (OSError, ValueError, KeyboardInterrupt) as error:
        print(f"Zion installation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
