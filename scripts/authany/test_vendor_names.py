#!/usr/bin/env python3
"""Tests of vendor_names.py.

    python3 scripts/authany/test_vendor_names.py
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.dont_write_bytecode = True

import vendor_names  # noqa: E402

PAGE = "portal/src/screens/New.tsx"
SERVER = "pkg/portal/mcp/server.go"

# Lines that must be reported end with the marker; the marker is removed before the file is written.
HIT = " <<hit"

TSX = """\
import authgear, { Page } from "@authgear/web";
import {
  useSettingsAnchor,
} from "../../hook/authgear";
export * from "./authgear";
const lazy = () => import("../../hook/authgear");
// The Authgear plugin
/* Authgear
   a block comment about authgear */
const COMMAND = "npx skills add authgear/authgear-skills"; // Authgear's <<hit
const NAME = "authgear-portal"; <<hit
const ORIGIN = "https://portal.authgear.com"; <<hit
const KEY = "authgear-portal-appearance"; <<hit
const ROUTE = "/path/*";
const MESSAGE_ID = "Screen.authgear-title";
const { authgearClientID } = useSystemConfig();
const url = authgearEndpoint + path;
const NG_APP_AUTHGEAR_URL = useAuthgearThing();

export function Screen() {
  useEffect(() => {
    authgear?.open(path as Page);
    this.authgear.logout();
  }, [authgear]);
  const options = {
    authgear: client,
  };
  return (
    <div>
      {/* Authgear comment */}
      <p>
        Don't have an Authgear account? <<hit
      </p>
      <p>
        Powered by authgear <<hit
      </p>
      <h1>Welcome to Authgear.</h1> <<hit
      <a title="Authgear">Visit https://authgear.com today</a> <<hit
      <code>{`claude mcp add authgear ${authgearEndpoint}/mcp`}</code> <<hit
      <pre>{`
        /plugin install authgear@authgear-skills <<hit
      `}</pre>
    </div>
  );
}
"""

GO = """\
package mcp

import (
	"github.com/authgear/authgear-server/pkg/lib/config"
)

import authgearconfig "github.com/authgear/authgear-server/pkg/portal/config"

// Authgear sets client_id.
type Server struct {
	AuthgearConfig *authgearconfig.AuthgearConfig
}

var quote = '"' // a rune, not the start of a string about Authgear
var name = "authgear-portal" <<hit

const instructions = `An Authgear project is configured by its authgear.yaml. <<hit
Read https://docs.authgear.com/llms.txt first. <<hit
`

var errNoDB = errors.New("portal's Authgear project has no database credentials") <<hit
"""


def marked(source):
    """(file content, numbers of the marked lines)"""
    lines = source.split("\n")
    hits = [i for i, l in enumerate(lines, 1) if l.endswith(HIT)]
    return "\n".join(l[: -len(HIT)] if l.endswith(HIT) else l for l in lines), hits


class Repo:
    def __init__(self, root):
        self.root = root
        os.makedirs(root)
        self.git("init", "--quiet")
        self.git("symbolic-ref", "HEAD", "refs/heads/main")

    def git(self, *args):
        return subprocess.run(
            ["git", "-C", self.root, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
             "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", *args],
            check=True, capture_output=True, text=True).stdout.strip()

    def write(self, path, content):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(content)

    def commit(self, files, message="c"):
        for path, content in files.items():
            self.write(path, content)
        self.git("add", "-A")
        self.git("commit", "--quiet", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.repo = Repo(os.path.join(tmp.name, "repo"))

    def baseline(self, text=""):
        path = os.path.join(self.tmp, "baseline")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def run_script(self, *args, baseline=""):
        return subprocess.run(
            [sys.executable, "-B", os.path.join(HERE, "vendor_names.py"), args[0], "--repo", self.repo.root,
             "--baseline", self.baseline(baseline), *args[1:]],
            capture_output=True, text=True)

    def found(self, files, baseline=""):
        """The (path, line) pairs the check reports for a tree of these files."""
        self.repo.commit(files)
        new, _ = vendor_names.new_mentions(self.repo.root, "HEAD", self.baseline(baseline))
        return [(m.path, m.number) for m in new]

    def tokens(self, path, line):
        self.repo.commit({path: line + "\n"})
        return [m.token for m in vendor_names.mentions(self.repo.root, "HEAD")]


class WhatCounts(Case):
    def test_visible_strings_and_jsx_text(self):
        tsx, tsx_hits = marked(TSX)
        go, go_hits = marked(GO)
        files = {PAGE: tsx, SERVER: go, "portal/src/locale-data/en.json": '{"Screen.authgear-title": "Title"}\n'}

        found = self.found(files)

        self.assertEqual([n for p, n in found if p == PAGE], tsx_hits)
        self.assertEqual([n for p, n in found if p == SERVER], go_hits)
        self.assertEqual(sorted({p for p, _ in found}), [SERVER, PAGE])

    def test_vendor_identifiers_match_as_words_and_prefixes(self):
        for literal, token in [
            ('"x-authgear-user-id"', "x-authgear-user-id"),
            ('"authgear_web_session"', "authgear_web_session"),
            ('"SHARED_AUTHGEAR_ENDPOINT"', "SHARED_AUTHGEAR_ENDPOINT"),
            ('"authgearimages:///%s"', "authgearimages"),
            ('`json:"isAuthgearOnce"`', "isAuthgearOnce"),
            ('"urn:authgear:params:oauth:grant-type:id-token"', "urn:authgear:params:oauth:grant-type:id-token"),
            ('"https://authgear.com/claims/user/roles"', "https://authgear.com/claims/user/roles"),
            ('"ag.v2.identify"', "ag.v2.identify"),
            ('"/img/ag_brand_logo.svg"', "img/ag_brand_logo.svg"),
            ('"https://oursky.typeform.com/x"', "https://oursky.typeform.com/x"),
            ('"skygear-session"', "skygear-session"),
        ]:
            with self.subTest(literal=literal):
                self.assertEqual(self.tokens("pkg/a.go", "var v = " + literal), [token])

    def test_ordinary_words_do_not_count(self):
        words = ["agent", "user_agent", "User-Agent", "page", "page_size", "pageArgs", "PageArgs", "image", "image_url",
                 "gear", "gearIcon", "bytegear", "tag_name", "tag.name", "lag-time", "AGPL-3.0", "Ag", "e.g.",
                 "storage.v2", "magento", "author", "authentication", "auth_gear"]
        self.assertEqual(self.tokens("pkg/a.go", "var v = " + repr(" ".join(words)).replace("'", '"')), [])
        self.assertEqual(self.tokens("portal/src/a.tsx", "const v = <p>%s</p>;" % " ".join(words)), [])

    def test_comments_markup_and_files_that_are_not_shipped(self):
        found = self.found({
            "resources/authgear/templates/en/web/a.html":
                "<!-- Authgear -->\n{{/* Authgear */}}\n{{- /* authgear\n */ -}}\n<p>Authgear</p>\n",
            "resources/authgear/a.yaml": "# Authgear\nname: Authgear\n",
            "authui/src/a.css": "/* authgear */\n.x { content: 'authgear'; }\n",
            "portal/src/a.test.tsx": 'const a = "Authgear";\n',
            "portal/src/a.stories.tsx": 'const a = "Authgear";\n',
            "portal/src/__generated__/a.ts": 'const a = "Authgear";\n',
            "portal/src/a.generated.ts": 'const a = "Authgear";\n',
            "pkg/a_test.go": 'var a = "Authgear"\n',
            "docs/a.txt": "Authgear\n",
            "README.md": "Authgear\n",
            "go.mod": "module github.com/authgear/authgear-server\n",
            "scripts/authany/vendor-names.baseline": "authgear\n",
        })
        self.assertEqual(found, [("authui/src/a.css", 2), ("resources/authgear/a.yaml", 2),
                                 ("resources/authgear/templates/en/web/a.html", 5)])

    def test_static_assets_with_a_vendor_name(self):
        found = self.found({"resources/authgear/static/authgear-new.css": "a {}\n", "portal/src/img/ag_logo.svg": "<svg/>\n",
                            "portal/src/authgear.ts": "export {};\n"})
        self.assertEqual(found, [("portal/src/img/ag_logo.svg", 0), ("resources/authgear/static/authgear-new.css", 0)])

    def test_console_strings_are_checked_as_the_portal_shows_them(self):
        en = '{"a": "Authgear", "b": "by Authgear", "c": "fine", "d": "npm i @authgear/web"}'
        overrides = '{"en": {"a": "Authany"}, "zh-CN": {"c": "由 Authgear 提供", "gone": "Authgear"}}'
        self.repo.commit({"portal/src/locale-data/en.json": en, "resources/portal/translations.json": overrides})

        found = [(m.path, m.text) for m in vendor_names.mentions(self.repo.root, "HEAD")]

        self.assertEqual(found, [("console:en", "b = by Authgear"), ("console:en", "d = npm i @authgear/web"),
                                 ("console:zh-CN", "c = 由 Authgear 提供")])

    def test_builtin_translations_by_key(self):
        self.repo.commit({"resources/authgear/templates/de/translation.json": '{"authgear.x": "ok", "b": "bei Authgear"}'})
        found = [(m.path, m.text) for m in vendor_names.mentions(self.repo.root, "HEAD")]
        self.assertEqual(found, [("resources/authgear/templates/de/translation.json", "b = bei Authgear")])

    def test_external_link_turns_vendor_urls_into_text(self):
        page = ('<ExternalLink href="https://docs.authgear.com/a">docs</ExternalLink>;\n'
                "<ExternalLink\n  href={`https://github.com/authgear/x/${a}`}\n>\n  source\n</ExternalLink>;\n"
                '<a href="https://docs.authgear.com/b">docs</a>;\n'
                '<ExternalLink href="https://oursky.typeform.com/x">survey</ExternalLink>;\n')
        policy = "const UPSTREAM_LINK = /authgear\\.com/;\n"

        accepted = "portal/src/ExternalLink.tsx\t" + policy
        self.assertEqual(self.found({PAGE: page, "portal/src/ExternalLink.tsx": policy}, baseline=accepted),
                         [(PAGE, 7), (PAGE, 8)])
        # without the policy in ExternalLink, the links count like any other
        self.repo.commit({"portal/src/ExternalLink.tsx": "export {};\n"})
        new, _ = vendor_names.new_mentions(self.repo.root, "HEAD", self.baseline())
        self.assertEqual([m.number for m in new if m.path == PAGE], [1, 3, 7, 8])


class Baseline(Case):
    def test_accepted_identifiers_anywhere_but_not_in_prose(self):
        found = self.found({"pkg/a.go": 'var a = "x-authgear-user-id"\nvar b = "x-authgear-new"\n'
                                        'var c = "set the x-authgear-user-id header"\n'
                                        'var d = "github.com/authgear/authgear-server/pkg/x"\n'},
                           baseline="# headers\nx-authgear-user-id\ngithub.com/authgear/authgear-server/*\n")
        self.assertEqual(found, [("pkg/a.go", 2), ("pkg/a.go", 3)])

    def test_accepted_lines_are_counted_and_survive_moves_and_realignment(self):
        line = 'pkg/a.go\tName: "Authgear",\n'
        self.assertEqual(self.found({"pkg/a.go": 'var x = 1\n\n\n\t\tName:   "Authgear",\n'}, baseline=line), [])
        self.assertEqual(self.found({"pkg/a.go": '\tName: "Authgear",\n\tName: "Authgear",\n'}, baseline=line),
                         [("pkg/a.go", 2)])
        self.assertEqual(self.found({"pkg/a.go": '\tName: "Authgear Inc",\n'}, baseline=line), [("pkg/a.go", 1)])

    def test_path_globs_accept_a_family_of_files(self):
        files = {f"resources/authgear/templates/{lang}/a.html": "<p>Authgear</p>\n" for lang in ("de", "fr")}
        self.assertEqual(self.found(files, baseline="resources/authgear/templates/*/a.html\t<p>Authgear</p>\n"), [])

    def test_a_translation_key_can_be_accepted_in_every_language(self):
        files = {f"resources/authgear/templates/{lang}/translation.json": '{"app.name": "Authgear %s"}' % lang
                 for lang in ("de", "fr")}
        family = "resources/authgear/templates/*/translation.json\tapp.name = *\n"
        self.assertEqual(self.found(files, baseline=family), [])
        # "*" in a path is one directory, so the messages' translations are not covered
        files = {"resources/authgear/templates/de/messages/translation.json": '{"app.name": "Authgear"}'}
        self.assertEqual([p for p, _ in self.found(files, baseline=family)], list(files))

    def test_long_lines_are_recorded_with_a_digest(self):
        self.repo.commit({"pkg/a.go": 'var a = "Authgear %s"\n' % ("x" * 400)})
        entry = self.run_script("list").stdout.strip()
        self.assertLess(len(entry), 180)
        self.assertEqual(self.run_script("check", baseline=entry + "\n").returncode, 0)


class TheShippedBaseline(Case):
    def test_does_not_accept_the_vendor_by_another_route(self):
        lines = ['"npx skills add authgear/authgear-skills"', '"authgear@authgear-skills"', '"authgear-portal"',
                 '"authgear"', '"Authgear"', '"authgear.com"', '"portal.authgear.com"', '"https://docs.authgear.com/new"',
                 '"https://authgear.com/claims/new"', '"x-authgear-new-header"', '"authgear.button"']
        self.repo.commit({"pkg/a.go": "".join(f"var v = {l}\n" for l in lines)})

        new, _ = vendor_names.new_mentions(self.repo.root, "HEAD", vendor_names.BASELINE)

        self.assertEqual([m.number for m in new], list(range(1, len(lines) + 1)))


class Commands(Case):
    def test_check_exit_codes(self):
        self.repo.commit({"pkg/a.go": 'var a = "ok"\n'})
        self.assertEqual(self.run_script("check").returncode, 0)

        self.repo.commit({"pkg/a.go": 'var a = "Authgear"\n'})
        p = self.run_script("check")
        self.assertEqual(p.returncode, 1)
        self.assertIn('pkg/a.go:1: var a = "Authgear"', p.stdout)
        self.assertIn('pkg/a.go\tvar a = "Authgear"', p.stdout)

        self.assertEqual(self.run_script("check", "--tree", "no-such-rev").returncode, 2)
        self.repo.commit({"portal/src/locale-data/en.json": "<<<<<<< not json"})
        self.assertEqual(self.run_script("check").returncode, 2)

    def test_check_the_tree_a_merge_would_give(self):
        start = self.repo.commit({"README.md": "x\n"})
        self.repo.commit({"pkg/ours.go": 'var a = "ok"\n'})
        self.repo.git("checkout", "--quiet", "-b", "upstream", start)
        self.repo.commit({"pkg/theirs.go": 'var b = "Authgear"\n'})

        p = self.run_script("check", "--merge", "main", "upstream")

        self.assertEqual(p.returncode, 1, p.stderr)
        self.assertIn("pkg/theirs.go:1", p.stdout)

    def test_review_lists_what_text_search_cannot_read(self):
        base = self.repo.commit({"portal/src/ReactApp.tsx": "const routes = [];\n", "portal/src/img/old.png": "1"})
        head = self.repo.commit({
            "portal/src/ReactApp.tsx": 'const routes = [\n  { path: "connect-ai-agent" },\n];\n',
            "portal/src/img/old.png": "2",
            "portal/src/screens/NewScreen.tsx": "export {};\n",
            "portal/src/screens/NewScreen.test.tsx": "export {};\n",
            "resources/authgear/templates/en/web/new_page.html": "<p></p>\n",
            "pkg/a.go": "package a\n",
        })

        p = self.run_script("review", "--base", base, "--head", head)

        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.split("\n")[:-1], [
            'new route: portal/src/ReactApp.tsx: { path: "connect-ai-agent" },',
            "changed image: portal/src/img/old.png",
            "new page: portal/src/screens/NewScreen.tsx",
            "new page: resources/authgear/templates/en/web/new_page.html",
        ])


if __name__ == "__main__":
    unittest.main()
