#!/usr/bin/env python3
"""Make a release of one library: update its version, commit it, tag it and push.

Pushing the tag makes GitHub publish the library, update the docs and create the release.
"""
import argparse
import re
import shlex
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]
BRANCH = "main"


class Python:
    folder = "python"
    file = ROOT / "python" / "pyproject.toml"
    store = "PyPI"
    old_tags = "v*"  # from before each library had its own folder

    @staticmethod
    def read_version(text):
        return tomllib.loads(text)["project"]["version"]

    @staticmethod
    def write_version(text, version):
        return re.sub(r'^version = ".*"$', f'version = "{version}"', text, count=1, flags=re.MULTILINE)

    @staticmethod
    def test_commands():
        for folder, pattern in ((ROOT / "python", "tests/test_*.py"), (ROOT, "generator/tests/test_*.py")):
            tests = sorted(str(path.relative_to(folder)) for path in folder.glob(pattern))
            yield folder, [sys.executable, "-m", "unittest", *tests]


LIBRARIES = {"python": Python}


def git(*args):
    result = subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        sys.exit(f"git {args[0]} failed:\n{result.stderr.strip()}")
    return result.stdout.strip()


def git_succeeds(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True).returncode == 0


def current_version(library):
    return library.read_version(library.file.read_text())


def as_numbers(version):
    return tuple(int(part) for part in version.split("."))


def check_version(library, version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit("Write the version as three numbers, such as 1.0.0")
    if as_numbers(version) < as_numbers(current_version(library)):
        sys.exit(f"{version} is lower than the current version, {current_version(library)}")


def check_repository(tag):
    if not git_succeeds("rev-parse", "HEAD"):
        sys.exit("Make a first commit before you release")
    if git("branch", "--show-current") != BRANCH:
        sys.exit(f"Switch to {BRANCH} first")
    if git("status", "--porcelain"):
        sys.exit("Commit or stash your changes first")

    git("fetch", "--tags", "origin")
    if git_succeeds("rev-parse", "--verify", f"refs/tags/{tag}"):
        sys.exit(f"{tag} already exists")
    remote = f"refs/remotes/origin/{BRANCH}"
    if git_succeeds("rev-parse", "--verify", remote) and not git_succeeds("merge-base", "--is-ancestor", remote, "HEAD"):
        sys.exit(f"GitHub has commits that you do not have. Run: git pull origin {BRANCH}")


def run_tests(library):
    for folder, command in library.test_commands():
        if subprocess.run(command, cwd=folder).returncode:
            sys.exit("The tests failed, so nothing was released")


def changes_since_last_release(library):
    commits = "HEAD"
    for tags in (f"{library.folder}-v*", library.old_tags):
        describe = ["describe", "--tags", "--abbrev=0", "--match", tags]
        if git_succeeds(*describe):
            commits = f"{git(*describe)}..HEAD"
            break
    return git("log", "--reverse", "--format=- %s", commits, "--", library.folder)


def write_notes(library):
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder, "release-notes.md")
        file.write_text(changes_since_last_release(library) + "\n")
        print("Write the release notes in your editor, then save and close it. Leave it empty to stop.")
        editor = shlex.split(git("var", "GIT_EDITOR"))
        if subprocess.run([*editor, str(file)]).returncode:
            sys.exit("The editor failed, so nothing was released")
        return file.read_text()


def set_version(library, version):
    text = library.file.read_text()
    library.file.write_text(library.write_version(text, version))
    if current_version(library) != version:
        library.file.write_text(text)
        sys.exit(f"Could not update the version in {library.file.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    versions = ", ".join(f"{name} {current_version(library)}" for name, library in LIBRARIES.items())
    parser.add_argument("library", choices=LIBRARIES)
    parser.add_argument("version", help=f"the new version, such as 1.0.0 (now {versions})")
    parser.add_argument("-m", "--message", help="the release notes (default: write them in your editor)")
    args = parser.parse_args()
    library, version, tag = LIBRARIES[args.library], args.version, f"{args.library}-v{args.version}"

    check_version(library, version)
    check_repository(tag)
    run_tests(library)
    notes = (args.message or write_notes(library)).strip()
    if not notes:
        sys.exit("There are no release notes, so nothing was released")

    print(f"\n{tag}\n\n{notes}\n")
    if input(f"Release {tag} to {library.store} and GitHub? [y/N] ").strip().lower() != "y":
        sys.exit("Nothing was released")

    if version != current_version(library):
        set_version(library, version)
        git("commit", "-m", f"Release {tag}", "--", str(library.file))
    # Without this, git would drop Markdown headings, because they start with "#".
    git("tag", "-a", tag, "--cleanup=whitespace", "-m", notes)
    push = ["push", "--atomic", "origin", BRANCH, tag]
    if not git_succeeds(*push):
        sys.exit(f"The release is ready but could not be pushed. Try: git {' '.join(push)}")
    print(f"Pushed {tag}. GitHub does the rest; follow it under Actions.")


if __name__ == "__main__":
    main()
