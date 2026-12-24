#!/usr/bin/env python3
"""Fail on vendor names that would reach a customer. (Authany)

Authany is Authgear underneath, and nothing a customer sees may say so. main follows upstream every day, so
every tree is scanned whole (not only the lines a change adds) for the vendor's name, the company's older
names and the "ag_" / "ag." prefix: string literals and JSX text in the code, the console strings as the
portal shows them, built-in templates, translations and configuration. Whatever still names the vendor has
to be listed in vendor-names.baseline; anything else fails.

    vendor_names.py check  [--tree REV | --merge BASE HEAD]   exit 0 clean, 1 new mentions, 2 could not tell
    vendor_names.py list   [--tree REV | --merge BASE HEAD]   every mention, as baseline lines
    vendor_names.py review --base REV --head REV              new pages, routes and images: text search cannot
                                                             read them, so a person looks before the merge

Comments, imports, code identifiers (useAuthgear, AuthgearConfig), tests, docs and generated files are not
mentions: nobody outside the repository sees them.
"""
import argparse
import collections
import hashlib
import json
import os
import re
import subprocess
import sys

BASELINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor-names.baseline")

# The vendor (authgear), the company's older product and company names, and the "ag_" / "ag." prefix. Matched
# where a word starts (authgear-portal, authgearimages, SHARED_AUTHGEAR_ENDPOINT, useAuthgear), never inside
# one: "agent", "page", "image" and "gear" are ordinary words.
MENTION_RE = re.compile(
    r"(?<![A-Za-z0-9])(?i:authgear|oursky|skygear)"
    r"|(?<=[a-z0-9])(?:Authgear|AUTHGEAR|Oursky|Skygear)"
    r"|(?<![A-Za-z0-9])(?:ag|AG)(?=[_.][A-Za-z]|-[a-z]{2})")
# What belongs to the identifier or URL a mention sits in.
TOKEN_CHARS = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_$./:@*-")

NOT_SHIPPED_RE = re.compile(
    # not part of any image: docs, tests and tooling
    r"^(docs|e2e|devtools|k6|hack|scripts|\.github|\.claude|portal/docs|portal/comments-api|portal/\.storybook"
    r"|authui/\.storybook|portal/vendor|portal/scripts)/"
    # build and local development files
    r"|^(Makefile|makefiles/|custombuild/|packagetracker/|nginx\.conf|docker-compose[\w.-]*$|\.[\w.-]+$)"
    r"|(^|/)(\.[\w.-]+rc(\.json)?|Dockerfile|Makefile|skyrocket\.yaml)$"
    r"|_test\.go$|\.(test|spec|stories)\.[jt]sx?$|(^|/)(__\w+__|testdata)/|\.generated\.\w+$"
    r"|(^|/)wire_gen\.go$|(^|/)\w*_mock\w*\.go$|(^|/)schema\.graphql$"
    r"|\.md$|(^|/)go\.(mod|sum)$|(^|/)package(-lock)?\.json$|(^|/)tsconfig[\w.]*\.json$"
    r"|(^|/)(vite|tailwind|eslint|jest|stylelint|postcss)[\w.]*config[\w.]*$"
    # the Authgear ONCE installer, which Authany does not ship
    r"|^(cmd/)?once/"
    # block lists of other people's domains and names
    r"|^resources/authgear/\w*(list|name)\.txt$"
    # Authany's own map from upstream documentation paths to ours
    r"|^portal/src/authanyDocs\.ts$")

CONSOLE_EN = "portal/src/locale-data/en.json"
CONSOLE_TRANSLATIONS = "resources/portal/translations.json"
EXTERNAL_LINK = "portal/src/ExternalLink.tsx"
# Links ExternalLink renders as plain text (or re-points at docs.authany.com).
NEUTRALIZED_URL_RE = re.compile(r"^.(https?://([a-z0-9-]+\.)*authgear\.com(/|.$)|https?://github\.com/authgear/)", re.I)

# Static files a browser asks for by name.
ASSET_RE = re.compile(r"^(resources|authui/src|portal/src|portal/public)/.*\.(css|svg|png|jpe?g|gif|webp|ico|woff2?|ttf|eot|js)$")

CODE_EXT = {".go", ".ts", ".tsx", ".js", ".jsx", ".mjs"}
JSX_EXT = {".tsx", ".jsx"}
MARKUP_EXT = {".html", ".htm", ".txt", ".mjml", ".svg", ".xml"}
HASH_COMMENT_EXT = {".yaml", ".yml", ".toml", ".conf", ".sh", ".py", ".env", ".tpl", ".graphql", ""}

TS_IMPORT_RE = re.compile(
    r"""^[ \t]*(?:import|export)\s+(?:type\s+)?"""
    r"""(?:(?:[\w$]+\s*,\s*)?(?:\{[^{}]*\}|\*(?:\s*as\s+[\w$]+)?|[\w$]+)\s*from\s*)?(["'])[^"'\n]*\1"""
    r"""|\b(?:import|require)\s*\(\s*(["'])[^"'\n]*\2\s*\)""", re.M)
GO_IMPORT_RE = re.compile(r'''^import\s*\(.*?^\)|^import\s+(?:[\w.]+\s+)?"[^"\n]*"''', re.M | re.S)

# path, line number (0: not a line of a file), the text a baseline line records, the identifier or URL the
# name sits in, whether that stands on its own (not inside a sentence)
Mention = collections.namedtuple("Mention", "path number text token alone")


class Unreadable(Exception):
    """The tree cannot be judged: the check must not pass."""


# --- git -------------------------------------------------------------------------------------------

def git(repo, *args, ok=(0,), stdin=None):
    p = subprocess.run(["git", "-C", repo, "-c", "core.quotepath=false", *args], capture_output=True, input=stdin)
    if p.returncode not in ok:
        raise Unreadable(f"git {' '.join(args)}: {p.stderr.decode(errors='replace').strip()}")
    return p.stdout


def read_files(repo, rev, paths):
    """{path: content} of the paths that exist in rev."""
    if not paths:
        return {}
    out = git(repo, "cat-file", "--batch", stdin="".join(f"{rev}:{p}\n" for p in paths).encode())
    files, at = {}, 0
    for path in paths:
        end = out.index(b"\n", at)
        header = out[at:end].split()
        at = end + 1
        if header[-1] == b"missing":
            continue
        size = int(header[-1])
        files[path] = out[at:at + size].decode("utf-8", errors="replace")
        at += size + 1
    return files


def merge_tree(repo, base, head, conflicts_ok=False):
    """The tree merging head into base gives, without touching any working tree."""
    out = git(repo, "merge-tree", "--write-tree", "--no-messages", base, head, ok=(0, 1) if conflicts_ok else (0,))
    return out.decode().split("\n", 1)[0].strip()


# --- reading one file ------------------------------------------------------------------------------

def blank(chars, start, end):
    """Overwrite chars[start:end] with spaces, keeping the newlines so that line numbers stay true."""
    for i in range(start, end):
        if chars[i] != "\n":
            chars[i] = " "


def blank_all(text, *patterns):
    chars = list(text)
    for pattern in patterns:
        for m in pattern.finditer(text):
            blank(chars, *m.span())
    return "".join(chars)


def scan(src, go):
    """(src with its comments blanked, spans of its string literals). Not a parser: it knows just enough of
    TypeScript/TSX and Go to tell a comment from a string, and leaves everything else (JSX text too) as code."""
    chars, strings, braces = list(src), [], []  # braces: the depth of "{" inside each open template ${
    i, n = 0, len(src)
    while i < n:
        c, two = src[i], src[i:i + 2]
        starts_comment = src[i - 1:i] not in (":", "\\")  # not https://… in JSX text, nor \// in a regex
        if two == "//" and starts_comment:
            end = src.find("\n", i)
            end = n if end < 0 else end
            blank(chars, i, end)
            i = end
        elif two == "/*" and starts_comment and src.find("*/", i + 2) >= 0:
            end = src.find("*/", i + 2) + 2
            blank(chars, i, end)
            i = end
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] not in (c, "\n"):
                j += 2 if src[j] == "\\" else 1
            if j < n and src[j] == c:
                strings.append((i, j + 1))
                i = j + 1
            else:
                i += 1  # an apostrophe in JSX text
        elif c == "`" or (c == "}" and braces and braces[-1] == 0):
            if c == "}":
                braces.pop()
            j = i + 1
            while j < n and src[j] != "`" and (go or src[j:j + 2] != "${"):
                j += 2 if src[j] == "\\" and not go else 1
            strings.append((i, j + 1))
            if src[j:j + 2] == "${":
                braces.append(0)
                i = j + 2
            else:
                i = j + 1
        else:
            if braces and c in "{}":
                braces[-1] += 1 if c == "{" else -1
            i += 1
    return "".join(chars), strings


def reads_as_text(line, start):
    """Whether the name at line[start:], outside any string literal of a TSX file, is JSX text and not code."""
    word = next(m for m in re.finditer(r"[A-Za-z0-9_$]+", line) if m.start() <= start < m.end())
    if word.group().lower() not in ("authgear", "oursky", "skygear"):
        return False  # authgearEndpoint, useAuthgearX, AUTHGEAR_ORIGIN
    before, after = line[:word.start()], line[word.end():]
    if re.match(r"\.(com|io|yaml|secrets)\b|[-@/]", after) or before.endswith(("-", "@", "/")):
        return True
    if before.endswith(".") or re.match(r"\??\.[A-Za-z_$]|[(\[]", after):
        return False  # authgear.open(), this.authgear
    if word.group()[0].isupper() and not word.group().isupper():
        return True
    # any other bare "authgear" is the SDK instance, unless the line is plain prose
    return len(line.split()) > 1 and not re.search(r"[=;:(){}\[\]]", line)


def token_at(text, start, end):
    """The identifier or URL around text[start:end]."""
    while start > 0 and text[start - 1] in TOKEN_CHARS:
        start -= 1
    while end < len(text) and text[end] in TOKEN_CHARS:
        end += 1
    return text[start:end].lstrip(".:/-*$").rstrip(".:/-*$@")


def neutralized(code, start, content):
    """Whether the string starting at start is the href of an ExternalLink that turns it into plain text."""
    before = code[max(0, start - 600):start]
    tags = re.findall(r"<([A-Za-z][\w.]*)", before)
    return bool(re.search(r"\bhref\s*=\s*\{?\s*$", before) and tags and tags[-1] == "ExternalLink"
                and NEUTRALIZED_URL_RE.match(content))


def code_mentions(path, src, ext, message_ids, external_link_neutralizes):
    """(offset, token, alone) of the mentions in one source file, and the text they were found in."""
    go = ext == ".go"
    code, strings = scan(src, go)
    text = blank_all(code, GO_IMPORT_RE if go else TS_IMPORT_RE)
    outside = list(text)
    for start, end in strings:
        blank(outside, start, end)
    outside = "".join(outside)

    found = []
    for m in MENTION_RE.finditer(text):
        span = next(((s, e) for s, e in strings if s <= m.start() < e), None)
        if span:
            content = text[span[0]:span[1]]
            if content[1:-1] in message_ids:
                continue  # a translation key is looked up, not shown
            if external_link_neutralizes and neutralized(code, span[0], content):
                continue
            alone = not re.search(r"\s", content[1:-1])
        else:
            if ext not in JSX_EXT:
                continue
            line_start = text.rfind("\n", 0, m.start()) + 1
            line_end = text.find("\n", m.start())
            line = outside[line_start:len(text) if line_end < 0 else line_end]
            if not reads_as_text(line, m.start() - line_start):
                continue
            alone = False
        found.append((m.start(), token_at(text, *m.span()), alone))
    return found, text


def other_mentions(src, ext):
    """The same for anything that is not code: everything but comments counts."""
    if ext in MARKUP_EXT:
        text = blank_all(src, re.compile(r"<!--.*?-->|\{\{-?\s*/\*.*?\*/\s*-?\}\}", re.S))
    elif ext == ".css":
        text = blank_all(src, re.compile(r"/\*.*?\*/", re.S))
    elif ext == ".sql":
        text = blank_all(src, re.compile(r"--.*|/\*.*?\*/", re.S if "/*" in src else 0))
    elif ext in HASH_COMMENT_EXT:
        text = blank_all(src, re.compile(r"(^|(?<=\s))#.*", re.M))
    else:
        text = src
    return [(m.start(), token_at(text, *m.span()), True) for m in MENTION_RE.finditer(text)], text


def normalize(text):
    """A line as the baseline records it: realigning does not matter, and long ones are cut and digested."""
    text = " ".join(text.split())
    if len(text) > 160:
        text = text[:110] + " …#" + hashlib.sha1(text.encode()).hexdigest()[:10]
    return text


def string_mentions(path, key, value):
    text = normalize(f"{key} = {value}")
    return [Mention(path, 0, text, token_at(value, *m.span()), False) for m in MENTION_RE.finditer(value)]


def load_json(path, src):
    try:
        return json.loads(src)
    except ValueError as e:
        raise Unreadable(f"{path}: {e}")


# --- the whole tree --------------------------------------------------------------------------------

def mentions(repo, rev):
    """Every mention of the vendor in rev that could reach a customer, sorted by path and line."""
    tree = git(repo, "rev-parse", "--verify", f"{rev}^{{tree}}").decode().strip()
    every = [p for p in git(repo, "ls-tree", "-r", "-z", "--name-only", tree).decode().split("\0") if p]
    grep = git(repo, "grep", "-z", "-I", "-l", "-i", "-E", r"authgear|oursky|skygear|(^|[^a-z0-9])ag[-_.]", tree, ok=(0, 1))
    named = [p.split(":", 1)[1] for p in grep.decode().split("\0") if p]

    special = read_files(repo, tree, [CONSOLE_EN, CONSOLE_TRANSLATIONS, EXTERNAL_LINK])
    en = load_json(CONSOLE_EN, special[CONSOLE_EN]) if CONSOLE_EN in special else {}
    translations = (load_json(CONSOLE_TRANSLATIONS, special[CONSOLE_TRANSLATIONS])
                    if CONSOLE_TRANSLATIONS in special else {})
    policy = special.get(EXTERNAL_LINK, "")
    neutralizes = "UPSTREAM_LINK" in policy and "authgear\\.com" in policy

    found = []
    # the console: en.json under the overrides, and each translation
    en = {**en, **translations.get("en", {})}
    for locale, strings in [("en", en)] + [(k, v) for k, v in sorted(translations.items()) if k != "en"]:
        for key in sorted(k for k in strings if k in en):
            found += string_mentions(f"console:{locale}", key, strings[key])

    for path in every:
        if ASSET_RE.match(path) and not NOT_SHIPPED_RE.search(path):
            name = path.rsplit("/", 1)[1]
            if MENTION_RE.search(name):
                found.append(Mention(path, 0, f"file name {name}", name, True))

    wanted = [p for p in named
              if not NOT_SHIPPED_RE.search(p) and p not in (CONSOLE_EN, CONSOLE_TRANSLATIONS)
              and not p.startswith("portal/src/locale-data/")]
    for path, src in read_files(repo, tree, wanted).items():
        base = path.rsplit("/", 1)[-1]
        ext = os.path.splitext(base)[1].lower()
        if not MENTION_RE.search(src):
            continue
        if base == "translation.json":
            for key, value in sorted(load_json(path, src).items()):
                found += string_mentions(path, key, str(value))
            continue
        if ext in CODE_EXT:
            hits, text = code_mentions(path, src, ext, en, neutralizes)
        else:
            hits, text = other_mentions(src, ext)
        lines = src.split("\n")
        for offset, token, alone in hits:
            number = text.count("\n", 0, offset) + 1
            found.append(Mention(path, number, normalize(lines[number - 1]), token, alone))
    return sorted(found, key=lambda m: (m.path, m.number, m.text))


def glob(pattern, star):
    """A baseline pattern as a regular expression: "*" is the only special character."""
    return re.compile(star.join(map(re.escape, pattern.split("*"))) + r"\Z", re.S)


def load_baseline(path):
    """(accepted identifiers, accepted lines {(path, text): count}, accepted families [(path glob, text)])"""
    identifiers, lines, families = [], collections.Counter(), []
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            if "\t" not in line:
                identifiers.append(line.strip())
                continue
            p, text = line.split("\t", 1)
            if "*" in p or text.endswith("*"):
                families.append((glob(p, "[^/]*"), glob(text, ".*")))
            else:
                lines[(p, text)] += 1
    return identifiers, lines, families


def new_mentions(repo, rev, baseline=BASELINE):
    """(mentions the baseline does not cover, one per line; number of baseline lines that match nothing now)"""
    identifiers, lines, families = load_baseline(baseline)
    exact = {i for i in identifiers if not i.endswith("*")}
    prefixes = tuple(i[:-1] for i in identifiers if i.endswith("*"))

    per_line = collections.OrderedDict()
    for m in mentions(repo, rev):
        # an accepted identifier is fine wherever code uses it, but not when a sentence shows it
        if m.alone and (m.token in exact or (prefixes and m.token.startswith(prefixes))):
            continue
        per_line.setdefault((m.path, m.number, m.text), m)

    new, left = [], collections.Counter(lines)
    for m in per_line.values():
        if left[(m.path, m.text)] > 0:
            left[(m.path, m.text)] -= 1
        elif not any(p.match(m.path) and text.match(m.text) for p, text in families):
            new.append(m)
    return new, sum(left.values())


# --- pages, routes and images ----------------------------------------------------------------------

def review(repo, base, head):
    """What a change adds that the text search cannot judge."""
    found = []
    status = git(repo, "diff", "--no-renames", "--name-status", "-z", f"{base}...{head}").decode().split("\0")
    for change, path in zip(status[::2], status[1::2]):
        if change == "D" or NOT_SHIPPED_RE.search(path):
            continue
        if re.match(r"(portal/src|portal/public|authui/src|resources)/.*\.(png|jpe?g|gif|svg|webp|ico|avif)$", path):
            found.append((path, f"{'new' if change == 'A' else 'changed'} image: {path}"))
        elif change == "A" and re.match(
                r"portal/src/.*(Screen|Page)\.tsx$|resources/authgear/templates/en/web/.*\.html$", path):
            found.append((path, f"new page: {path}"))
    diff = git(repo, "diff", "--no-renames", "--unified=0", "--no-color", "--no-ext-diff", "--src-prefix=a/",
               "--dst-prefix=b/", f"{base}...{head}", "--", "portal/src/*.tsx").decode(errors="replace")
    path = None
    for line in diff.split("\n"):
        if line.startswith("+++ "):
            path = line[len("+++ b/"):].rstrip("\t")
        elif (line.startswith("+") and path and not NOT_SHIPPED_RE.search(path)
              and re.search(r'^\+\s*\{?\s*path:\s*"|<Route\b', line)):
            found.append((path, f"new route: {path}: {line[1:].strip()}"))
    return [text for _, text in sorted(found, key=lambda f: f[0])]


# --- command line ----------------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "list", "review"])
    ap.add_argument("--repo", default=".")
    ap.add_argument("--tree", default="HEAD", help="commit or tree to scan (default HEAD)")
    ap.add_argument("--merge", nargs=2, metavar=("BASE", "HEAD"), help="scan the tree merging HEAD into BASE gives")
    ap.add_argument("--conflicts-ok", action="store_true", help="with --merge: scan a conflicted tree too")
    ap.add_argument("--baseline", default=BASELINE)
    ap.add_argument("--base", help="review: where the change forked from")
    ap.add_argument("--head", help="review: the change")
    a = ap.parse_args(argv)
    try:
        if a.command == "review":
            if not a.base or not a.head:
                ap.error("review needs --base and --head")
            for line in review(a.repo, a.base, a.head):
                print(line)
            return 0
        tree = merge_tree(a.repo, *a.merge, conflicts_ok=a.conflicts_ok) if a.merge else a.tree
        if a.command == "list":
            for line in dict.fromkeys(f"{m.path}\t{m.text}" for m in mentions(a.repo, tree)):
                print(line)
            return 0
        new, stale = new_mentions(a.repo, tree, a.baseline)
    except (Unreadable, OSError) as e:
        print(f"vendor_names: cannot check: {e}", file=sys.stderr)
        return 2
    if stale:
        print(f"note: {stale} line(s) of the baseline match nothing any more", file=sys.stderr)
    if not new:
        print("No vendor name beyond the baseline.")
        return 0
    print(f"{len(new)} new mention(s) of the vendor name:")
    for m in new:
        print(f"{m.path}:{m.number}: {m.text}" if m.number else f"{m.path}: {m.text}")
    print("\nDe-brand them. Only what a customer cannot see may be accepted instead, by adding its line to "
          "scripts/authany/vendor-names.baseline under the matching reason:")
    for m in new:
        print(f"{m.path}\t{m.text}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
