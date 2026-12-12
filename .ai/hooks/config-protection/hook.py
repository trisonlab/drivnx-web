"""config-protection: stop an agent from making checks pass by weakening them.

Looks only at lines this change ADDS (the git diff), so existing project configuration is never flagged:
- block: a quality gate weakened in configuration - type checking relaxed, a lint rule switched off, CI steps
  allowed to fail, `|| true` after a check, a coverage threshold lowered;
- block: a suppression in source with no reason - `@ts-nocheck`, `@ts-ignore`, `@ts-expect-error` with no
  description, `eslint-disable` without `-- reason`, bare `# noqa` / `# type: ignore` (name the rule or error code);
- warn: skipped tests (`.skip(`, `@pytest.mark.skip`, ...) and lines that look like commented-out code, which are
  sometimes legitimate.
A line containing `ai-skills: allow` is skipped, and so are files under .ai/ (managed by ai-skills) and, for the source
rules, files that are not code (docs may name a suppression). Outside a git repository nothing is checked.
"""
import re
import subprocess

TRIGGERS = ("pre-commit", "post-edit", "stop")
ALLOW = "ai-skills: allow"

CONFIG = re.compile(
    r"(^|/)(\.eslintrc(\.\w+)?|eslint\.config\.\w+|tsconfig[\w.-]*\.json|jsconfig\.json|pyproject\.toml|setup\.cfg|"
    r"tox\.ini|\.flake8|\.?mypy\.ini|\.?ruff\.toml|pytest\.ini|\.coveragerc|codecov\.ya?ml|(jest|vitest|karma)\.conf(ig)?\.\w+|"
    r"\.golangci\.ya?ml|phpstan\.neon(\.dist)?|\.rubocop\.yml|biome\.jsonc?|package\.json|Makefile|build\.gradle(\.kts)?|"
    r"pom\.xml|\.pre-commit-config\.yaml|\.gitlab-ci\.yml|Jenkinsfile|azure-pipelines\.yml|\.github/workflows/[^/]+\.ya?ml)$")
CHECK_WORDS = r"(test|lint|eslint|ruff|flake8|mypy|pyright|tsc|typecheck|type-check|check|vet|clippy|pytest|jest|vitest|audit)"

CONFIG_RULES = [
    (re.compile(r'"(strict|noImplicitAny|strictNullChecks|noUnusedLocals|noUnusedParameters)"\s*:\s*false'),
     "relaxes TypeScript type checking"),
    # value is exactly "off" or the number 0 (so versions such as "0.1.0" are not lint rules)
    (re.compile(r"""["'][@\w/-]+["']\s*:\s*\[?\s*(["']off["']|0(?![\w.]))"""), "switches a lint rule off"),
    (re.compile(r"\b(ignore_errors|ignore_missing_imports)\s*=\s*true|\b(disallow_untyped_defs|check_untyped_defs|strict)\s*=\s*false"),
     "relaxes Python type checking"),
    (re.compile(r"\bcontinue-on-error\s*:\s*true|\ballow_failure\s*:\s*true"), "lets a CI step fail without failing the build"),
    (re.compile(rf"\b{CHECK_WORDS}\b[^\n#]*\|\|\s*(true|exit\s+0|:)\s*(['\"]?,?)?\s*$"), "ignores the exit code of a check (`|| true`)"),
    (re.compile(r"--passWithNoTests|--no-verify\b|-p\s+no:\w+|--continue-on-collection-errors"), "makes a check pass without checking"),
    (re.compile(r"\b(testPathIgnorePatterns|--deselect|--ignore=)\b|-k\s+['\"]?not\b"), "excludes tests from the run"),
]
THRESHOLD = re.compile(r"\b(fail_under|fail-under|cov-fail-under|coverageThreshold|minimum_coverage|branches|lines|statements|functions)\b\D{0,20}(\d+(\.\d+)?)")

# (level, pattern, why): suppressions must say what they suppress and why (idea from pstack's comment-sicko)
SOURCE_RULES = [
    ("block", re.compile(r"@ts-nocheck\b"), "turns off type checking for the whole file"),
    ("block", re.compile(r"@ts-ignore\b"), "silences a type error (fix it, or `@ts-expect-error <reason>`)"),
    ("block", re.compile(r"@ts-expect-error\s*(\*/)?\s*$"), "`@ts-expect-error` with no reason after it"),
    ("block", re.compile(r"#\s*type:\s*ignore(?!\[)"), "blanket `# type: ignore` (name the error code, or fix it)"),
    ("block", re.compile(r"#\s*noqa(?!:)\s*$"), "blanket `# noqa` (name the rule, or fix it)"),
    ("block", re.compile(r"/\*\s*eslint-disable\s*\*/|//\s*eslint-disable\s*$"), "disables every lint rule in the file"),
    ("block", re.compile(r"eslint-disable(-next-line|-line)?\s+(?!.*\s--\s*\S)[@\w/-]+.*$"),
     "`eslint-disable` without a reason (add `-- <why>`)"),
    ("warn", re.compile(r"\b(it|test|describe)\.skip\(|\bx(it|describe|test)\(|@pytest\.mark\.skip\b|@unittest\.skip\b|@Disabled\b|\bt\.Skip\("),
     "skips a test"),
]

# A comment whose text is a statement: commented-out code (delete it; git keeps the history).
COMMENTED_OUT = [
    re.compile(r"^\s*//\s*(const|let|var|return|import|export|await|console\.\w+\(|if\s*\(|for\s*\(|while\s*\(|"
               r"function\s+\w+\s*\(|\w+(\.\w+)*\(.*\)\s*;|[\w.]+\s*=\s*[^=].*;)\s*.*$"),
    re.compile(r"^\s*#\s*(def\s+\w+\(|class\s+\w+[:(]|import\s+\w|from\s+[\w.]+\s+import\s|return\b|print\(|"
               r"(if|elif|for|while|with|try)\b.*:\s*$|[\w.]+\s*=\s*[\w\[{(\"'].*$|\w+(\.\w+)*\(.*\)\s*$)"),
]
CODE_FILE = re.compile(r"\.(py|js|jsx|ts|tsx|mjs|cjs|java|kt|go|rs|cs|swift|scala|dart|c|h|cpp|hpp|php|rb)$")


def _diff(ctx):
    args = ["git", "diff", "-U0", "--no-color", "--no-ext-diff"] + (["--cached"] if ctx.staged else ["HEAD"])
    try:
        r = subprocess.run(args + ["--"] + list(ctx.files), cwd=str(ctx.root), capture_output=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    if r.returncode != 0:
        return None
    return r.stdout.decode("utf-8", errors="replace")


def _changes(text):
    """{path: ([(line_no, added_text)], [removed_text])} from a -U0 diff."""
    out, path, line = {}, None, 0
    for raw in text.splitlines():
        if raw.startswith("+++ "):
            path = raw[6:] if raw.startswith("+++ b/") else None
            if path is not None:
                out.setdefault(path, ([], []))
        elif raw.startswith("@@"):
            m = re.search(r"\+(\d+)", raw)
            line = int(m.group(1)) if m else 0
        elif path is None or raw.startswith("--- "):
            continue
        elif raw.startswith("+"):
            out[path][0].append((line, raw[1:]))
            line += 1
        elif raw.startswith("-"):
            out[path][1].append(raw[1:])
    return out


def _untracked(ctx):
    try:
        r = subprocess.run(["git", "ls-files", "--others", "--exclude-standard", "--"] + list(ctx.files),
                           cwd=str(ctx.root), capture_output=True, timeout=30)
        return [f for f in r.stdout.decode("utf-8", "replace").splitlines() if f]
    except (OSError, subprocess.SubprocessError):
        return []


def check(ctx):
    if not ctx.files:
        return []
    text = _diff(ctx)
    if text is None:
        return []          # not a git repository (or no HEAD yet): nothing to compare against
    changes = _changes(text)
    if not ctx.staged:     # a new, untracked file is added in full
        for rel in _untracked(ctx):
            changes[rel] = ([(n, ln) for n, ln in enumerate(ctx.read(rel).splitlines(), 1)], [])
    out = []
    for path, (added, removed) in sorted(changes.items()):
        if path.startswith(".ai/"):
            continue       # files ai-skills manages (hooks, agents, worker brief): their text names these patterns
        is_config = bool(CONFIG.search(path))
        is_code = bool(CODE_FILE.search(path)) and not is_config
        for n, ln in added:
            if ALLOW in ln:
                continue
            for rx, why in (CONFIG_RULES if is_config else []):
                if rx.search(ln):
                    out.append(("block", f"{path}:{n}: {why}: `{ln.strip()[:100]}`"))
                    break
            if not is_code:
                continue   # docs and data may mention a suppression without using one
            for level, rx, why in SOURCE_RULES:
                if rx.search(ln):
                    out.append((level, f"{path}:{n}: {why}"))
                    break
            else:
                if any(rx.match(ln) for rx in COMMENTED_OUT):
                    out.append(("warn", f"{path}:{n}: looks like commented-out code (delete it; git keeps it)"))
        if is_config:
            before = {m.group(1): float(m.group(2)) for ln in removed for m in [THRESHOLD.search(ln)] if m}
            for n, ln in added:
                m = THRESHOLD.search(ln)
                if m and ALLOW not in ln and m.group(1) in before and float(m.group(2)) < before[m.group(1)]:
                    out.append(("block", f"{path}:{n}: lowers the {m.group(1)} threshold from "
                                         f"{before[m.group(1)]:g} to {m.group(2)}"))
    if any(level == "block" for level, _ in out):
        out.append(("block", "make the code pass the check instead, or say what is suppressed and why; if the rule "
                             "itself is wrong, change it in a separate, explained commit the user approves (mark the "
                             "line `ai-skills: allow`)"))
    return out
