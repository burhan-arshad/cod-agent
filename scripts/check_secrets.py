"""Finds secrets that should never be committed.

Run on everything tracked by git:  python scripts/check_secrets.py
Run on what you are about to commit: python scripts/check_secrets.py --staged
"""
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

RULES = [
    ("Groq API key", re.compile(r"gsk_[A-Za-z0-9]{20,}")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_\-]{35}")),
    ("Meta access token", re.compile(r"EAA[A-Za-z0-9]{40,}")),
    ("Agent key", re.compile(r"cvk_[A-Za-z0-9_\-]{30,}")),
    ("Private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Encryption key", re.compile(r"\b[A-Za-z0-9_\-]{43}=(?![A-Za-z0-9_\-])")),
    ("Hard-coded secret", re.compile(
        r"""(?i)\b(secret|token|api[_-]?key|password)\w*\s*[:=]\s*["'][^"'\s]{12,}["']""")),
]
NEVER_COMMIT = (".env", ".db", ".sqlite", ".sqlite3", ".pem")
SKIP_DIRS = ("tests/", ".venv/", "node_modules/", "docs/")
IGNORE_MARK = "# noqa: secrets"


@dataclass(frozen=True)
class Finding:
    path: str
    line: int
    rule: str


def scan_text(text: str, path: str = "") -> list[Finding]:
    findings = []
    for number, line in enumerate(text.splitlines(), start=1):
        if IGNORE_MARK in line:
            continue
        for name, pattern in RULES:
            if pattern.search(line):
                findings.append(Finding(path, number, name))
                break
    return findings


def check_paths(paths: list[str]) -> list[Finding]:
    findings = []
    for path in paths:
        name = Path(path).name
        if name == ".env" or name.endswith(NEVER_COMMIT[1:]):
            findings.append(Finding(path, 0, "File must never be committed"))
            continue
        if path.startswith(SKIP_DIRS) or name == ".env.example":
            continue
        file = Path(path)
        if not file.is_file() or file.stat().st_size > 1_000_000:
            continue
        findings.extend(scan_text(file.read_text(errors="ignore"), path))
    return findings


def git_files(staged: bool) -> list[str]:
    command = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"] if staged else ["git", "ls-files"]
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.split()


def main(argv: list[str]) -> int:
    findings = check_paths(git_files(staged="--staged" in argv))
    for f in findings:
        where = f"{f.path}:{f.line}" if f.line else f.path
        print(f"  {where}  {f.rule}")
    if findings:
        print(f"\n{len(findings)} problem(s). Remove the secret (and change it, it may already be exposed).")
        return 1
    print("No secrets found.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))