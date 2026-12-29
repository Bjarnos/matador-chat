#!/usr/bin/env python3
"""Make a release: update the version, commit it, tag it and push.

Pushing the tag makes GitHub publish to PyPI, update the docs and create the release.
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
PYPROJECT = ROOT / "pyproject.toml"
BRANCH = "main"


def git(*args):
    result = subprocess.run(["git", *args], cwd=ROOT, text=True, capture_output=True)
    if result.returncode:
        sys.exit(f"git {args[0]} failed:\n{result.stderr.strip()}")
    return result.stdout.strip()


def git_succeeds(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True).returncode == 0


def current_version():
    return tomllib.loads(PYPROJECT.read_text())["project"]["version"]


def as_numbers(version):
    return tuple(int(part) for part in version.split("."))


def check_version(version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        sys.exit("Write the version as three numbers, such as 1.0.0")
    if as_numbers(version) < as_numbers(current_version()):
        sys.exit(f"{version} is lower than the current version, {current_version()}")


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


def run_tests():
    tests = sorted(str(path.relative_to(ROOT)) for path in ROOT.glob("tests/test_*.py"))
    if subprocess.run([sys.executable, "-m", "unittest", *tests], cwd=ROOT).returncode:
        sys.exit("The tests failed, so nothing was released")


def changes_since_last_release():
    if git_succeeds("describe", "--tags", "--abbrev=0", "--match", "v*"):
        commits = git("describe", "--tags", "--abbrev=0", "--match", "v*") + "..HEAD"
    else:
        commits = "HEAD"
    return git("log", "--reverse", "--format=- %s", commits)


def write_notes():
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder, "release-notes.md")
        file.write_text(changes_since_last_release() + "\n")
        print("Write the release notes in your editor, then save and close it. Leave it empty to stop.")
        editor = shlex.split(git("var", "GIT_EDITOR"))
        if subprocess.run([*editor, str(file)]).returncode:
            sys.exit("The editor failed, so nothing was released")
        return file.read_text()


def set_version(version):
    text = PYPROJECT.read_text()
    PYPROJECT.write_text(re.sub(r'^version = ".*"$', f'version = "{version}"', text, count=1, flags=re.MULTILINE))
    if current_version() != version:
        PYPROJECT.write_text(text)
        sys.exit("Could not update the version in pyproject.toml")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("version", help=f"the new version, such as 1.0.0 (now {current_version()})")
    parser.add_argument("-m", "--message", help="the release notes (default: write them in your editor)")
    args = parser.parse_args()
    version, tag = args.version, f"v{args.version}"

    check_version(version)
    check_repository(tag)
    run_tests()
    notes = (args.message or write_notes()).strip()
    if not notes:
        sys.exit("There are no release notes, so nothing was released")

    print(f"\n{tag}\n\n{notes}\n")
    if input(f"Release {tag} to PyPI and GitHub? [y/N] ").strip().lower() != "y":
        sys.exit("Nothing was released")

    if version != current_version():
        set_version(version)
        git("commit", "-m", f"Release {tag}", "--", str(PYPROJECT))
    # Without this, git would drop Markdown headings, because they start with "#".
    git("tag", "-a", tag, "--cleanup=whitespace", "-m", notes)
    push = ["push", "--atomic", "origin", BRANCH, tag]
    if not git_succeeds(*push):
        sys.exit(f"The release is ready but could not be pushed. Try: git {' '.join(push)}")
    print(f"Pushed {tag}. GitHub does the rest; follow it under Actions.")


if __name__ == "__main__":
    main()
