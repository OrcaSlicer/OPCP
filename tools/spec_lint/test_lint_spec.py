"""Tests for lint_spec.py. Run: python3 -m unittest discover -s tools/spec_lint -p 'test_*.py'"""
import contextlib
import io
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import lint_spec  # noqa: E402


class LintCase(unittest.TestCase):
    """Each test builds a small tree: a spec folder plus files beside it."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.base = pathlib.Path(self.tmp.name)
        self.spec = self.base / "spec"
        self.spec.mkdir()
        self.write("spec/README.md", "# Spec\n\n## Scope\n\nSee [Chapter one](01-one.md#first-rule).\n")
        self.write("spec/01-one.md", "# One\n\n## First rule\n\nText.\n")

    def write(self, rel, text):
        path = self.base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def problems(self, also=()):
        return lint_spec.check(self.spec, [self.base / rel for rel in also])[0]

    def assert_one_problem(self, problems, fragment):
        self.assertEqual(len(problems), 1, problems)
        self.assertIn(fragment, problems[0])


class ChapterLinks(LintCase):
    def test_clean_folder_has_no_problems(self):
        self.assertEqual(self.problems(), [])

    def test_missing_anchor_in_a_chapter_is_reported(self):
        self.write("spec/01-one.md", "# One\n\n## First rule\n\nSee [x](README.md#no-such-heading).\n")
        self.assert_one_problem(self.problems(), "link to missing anchor README.md#no-such-heading")

    def test_chapter_link_that_leaves_the_folder_is_reported(self):
        self.write("README.md", "# Index\n")
        self.write("spec/01-one.md", "# One\n\n## First rule\n\nSee [index](../README.md).\n")
        self.assert_one_problem(self.problems(), "link leaves the folder: ../README.md")

    def test_chapter_link_to_a_page_in_the_folder_is_accepted(self):
        self.write("spec/explorer.html", "<p>page</p>")
        self.write("spec/01-one.md", "# One\n\n## First rule\n\nOpen the [explorer](explorer.html).\n")
        self.assertEqual(self.problems(), [])

    def test_chapter_link_to_a_missing_page_is_reported(self):
        self.write("spec/01-one.md", "# One\n\n## First rule\n\nOpen the [explorer](explorer.html).\n")
        self.assert_one_problem(self.problems(), "link to missing file explorer.html")


class OtherLinkForms(LintCase):
    """A chapter may use a small set of link forms; everything else is rejected, so nothing escapes the check."""

    def one_chapter(self, body):
        self.write("spec/01-one.md", "# One\n\n## First rule\n\n" + body + "\n")
        return self.problems()

    def assert_reported(self, body, fragment):
        problems = self.one_chapter(body)
        self.assertTrue(any(fragment in p for p in problems), (body, fragment, problems))

    def assert_all_reported(self, fragment, bodies):
        for body in bodies:
            with self.subTest(body=body):
                self.assert_reported(body, fragment)

    def assert_all_accepted(self, bodies):
        for body in bodies:
            with self.subTest(body=body):
                self.assertEqual(self.one_chapter(body), [])

    # --- what a chapter may write ------------------------------------------------------------

    def test_allowed_link_forms(self):
        self.write("spec/explorer.html", "<p>page</p>")
        self.assert_all_accepted((
            "See [the scope](README.md#scope), [this rule](#first-rule) and [the page](explorer.html).",
            'See [the scope](README.md#scope "Scope") and [`a.b`](README.md).',
            "See [the scope](README.md#scope 'Scope'), [it](README.md (Scope)) and [it]( README.md ).",
            "See [a site](https://example.com/a/../b), <https://example.com> and [mail](mailto:a@example.com).",
            "A line break<br>and <details><summary>a summary</summary>hidden</details> carry no attribute.",
            "Write to <user@example.com>.",
            "Write a link as `[text](missing-file.md#anchor)`, ``[text](../x.md)`` or `../README.md`.",
            "The array `tools[]`: one entry per tool.",
            "- [ ] Implement `print.gcode_file`: confine `param`.",
            "A placeholder such as `<access-code>` or `<connector-token>` is written as code.",
            "<details>\n<summary>An example with <code>print.pause</code></summary>\n\nText.\n\n</details>",
        ))

    # --- a destination outside the folder, in any disguise -----------------------------------

    def test_destinations_that_leave_the_folder_are_reported(self):
        self.write("README.md", "# Index\n")
        self.assert_all_reported("leaves the folder", (
            "See [the index](../README.md).",
            'See [the index](../README.md "Index").',
            "See [the index](<../README.md>).",
            "See [the index](/README.md).",
            "See [the index](sub/README.md).",
            "See [the parent](..).",
            "See [the parent](..#first-rule).",
            "![x](..)",
            "See the file ../README.md.",
        ))

    def test_destinations_in_a_form_that_cannot_be_checked_are_reported(self):
        self.assert_all_reported("link destination not allowed", (
            "See [x](./README.md).",
            "See [this folder](.).",
            "See [x](..\\/README.md).",
            "See [x](..&#47;README.md).",
            "See [x](%2e%2e%2fREADME.md).",
            "See [x](`README.md`).",
            "See [x](<my file.md>).",
        ))

    def test_schemes_other_than_web_and_mail_are_reported(self):
        self.assert_all_reported("link scheme not allowed", (
            "See [x](file:///etc/hosts).",
            "See <file:///etc/hosts>.",
            "See [x](javascript:alert).",
        ))

    def test_a_letter_that_only_resembles_an_ascii_letter_does_not_make_a_web_address(self):
        self.assert_reported("See [x](http\u017f://example.com/x).", "link destination not allowed")

    def test_a_file_name_that_resolves_outside_the_folder_is_reported(self):
        self.write("README.md", "# Index\n")
        (self.spec / "index.md").symlink_to(self.base / "README.md")
        self.assert_reported("See [the index](index.md).", "link leaves the folder: index.md")

    def test_raw_html_outside_the_allowed_tags_is_reported(self):
        self.assert_all_reported("raw HTML is not allowed", (
            '<a href="README.md#scope">scope</a>',
            '<a href="https://example.com/x">x</a>',
            "<a href=\n/README.md>outside</a>",
            "<a\nhref=\"/README.md\">outside</a>",
            "<a\nhref\n=\n\"/README.md\">outside</a>",
            "<img\n  src = '/outside.png'>",
            '<img srcset="https://example.com/a.png 1x, /outside.png 2x">',
            '<object data="../README.md"></object>',
            '<p style="background:url(/x.png)">text</p>',
            '<A HREF="README.md">shouting</A>',
            "<style>body{background:url(/etc/hosts)}</style>",
            "<script>fetch('/etc/hosts')</script>",
            '<iframe ` src="/README.md" `></iframe>',
            "<details open>\n<summary>s</summary>\n</details>",
            '<a name="anchor"></a>',
            "<!-- a comment -->",
            "<div>\n\ntext\n\n</div>",
            "A placeholder such as <access-code> outside code.",
            "A comparison such as n<max outside code.",
        ))

    # --- HTML blocks ---------------------------------------------------------------------------

    def test_an_html_block_holds_only_tag_lines(self):
        self.assert_all_reported("inside an HTML block", (
            '<details>\n` <iframe src="/README.md"></iframe> `\n</details>',
            "<details>\n[shown as written, not as a link](README.md)\n</details>",
            "<details>\n<summary>s</summary>\nText that belongs after a blank line.\n</details>",
            '<details>\n# heading\n` <iframe src="/README.md"></iframe> `',
            '<details>\n- item\n  ` <iframe src="/README.md"></iframe> `',
            '<details>\n>\n` <iframe src="/README.md"></iframe> `',
            "<details>\n<summary>A `code span` is not code here</summary>\n\n</details>",
        ))

    def test_a_line_inside_an_html_block_is_reported_once_and_not_read_as_markdown(self):
        self.write("README.md", "# Index\n")
        for body in ("<details>\n[x](../README.md)\n</details>",
                     "<details>\n# heading\n</details>",
                     "<details>\n[r]: README.md\n</details>",
                     "<details>\na ` lone backtick\n</details>"):
            with self.subTest(body=body):
                self.assert_one_problem(self.one_chapter(body), "inside an HTML block")
        table = self.one_chapter("<details>\n| a | b |\n|---|---|\n| `x | y` | c |\n</details>")
        self.assertEqual(len(table), 3, table)
        self.assertTrue(all("inside an HTML block" in p for p in table), table)

    def test_wording_and_secrets_are_checked_inside_an_html_block_too(self):
        self.assert_reported("<details>\n<summary>TODO write this</summary>\n\n</details>", "wording to review")

    def test_a_fence_does_not_hide_raw_html_inside_an_html_block(self):
        problems = self.one_chapter('<details>\n```html\n<iframe src="/README.md"></iframe>\n```\n</details>')
        self.assertEqual(len(problems), 3, problems)
        self.assertIn("fenced block inside an HTML block", problems[0])
        self.assertIn("inside an HTML block", problems[1])
        self.assertIn("fenced block inside an HTML block", problems[2])

    def test_a_tag_line_stands_at_the_left_margin_outside_lists_and_quotes(self):
        self.assert_all_reported("a line may start with a tag only", (
            '> <details>\n> ` <iframe src="/README.md"></iframe> `\n> </details>',
            '- <details>\n  ` <iframe src="/README.md"></iframe> `\n  </details>',
            '1. > <details>\n   > ` <iframe src="/README.md"></iframe> `',
            '- [ ] <details>\n  ` <iframe src="/README.md"></iframe> `',
            "  <details>\n  <summary>s</summary>\n\n  </details>",
            "<details><summary>s</summary>\n\n</details>",
            "<summary>s</summary> and text",
            "<code>x</code> starts a line.",
            "<br>\n[t](README.md)",
        ))

    def test_the_usual_details_block_is_accepted(self):
        self.assert_all_accepted((
            '<details>\n<summary>An example</summary>\n\n```json\n{"a": "<b>"}\n```\n\n</details>',
            '<DETAILS>\n<SUMMARY>Upper case</SUMMARY>\n\nText with `<placeholder>`.<BR>\n\n</DETAILS>',
            "<details>\n<summary>Text such as [x](../README.md) is shown as written</summary>\n\nBody.\n\n</details>",
            "<details>\n<summary>Two lines<br>with <code>code</code></summary>\n\nBody.\n\n</details>",
        ))

    def test_a_line_that_starts_with_an_autolink_is_prose(self):
        self.assert_all_accepted(("<https://example.com>\nis explained by `<placeholder>`.", "<user@example.com>\nwrote `<b>`."))

    # --- fenced blocks -------------------------------------------------------------------------

    def test_fences_in_the_plain_form_are_accepted(self):
        self.assert_all_accepted((
            '```json\n{"a": 1}\n```',
            "~~~text\n[not a link](../README.md)\n~~~",
            '1. A step:\n\n   ```json\n   {"a": "../x"}\n   ```\n\n2. The next step.',
            "- An item:\n  ```text\n  <placeholder>\n\n  more\n  ```",
            "````text\n```\nnested\n```\n````",
            "```c#\n[not a link](../README.md)\n```",
            '``` json title="x"\n{"a": 1}\n```',
            "~~~ a`b` c\n[not a link](../README.md)\n~~~",
        ))

    def test_the_language_of_a_fence_is_the_first_word_after_it(self):
        self.assert_reported('``` json title="x"\n{"a": }\n```', "JSON example does not parse")

    def test_a_fence_that_a_renderer_may_not_read_as_a_fence_is_reported(self):
        self.write("README.md", "# Index\n")
        self.assert_all_reported("a fenced block must open", (
            "    ```\n[outside](/README.md)\n    ```",
            "\t```\n[outside](/README.md)\n\t```",
            "- ~~~\n  code\n  ~~~\n  [x](../README.md)\n  ~~~",
            "> ~~~\n> code\n> ~~~",
            "1. ```\n   code\n   ```",
            "``` a`b\n[x](../README.md)\n```",
        ))

    def test_text_after_a_fence_with_several_words_is_prose(self):
        self.write("README.md", "# Index\n")
        self.assert_reported("~~~ two words\ncode\n~~~\n[x](../README.md)\n~~~\ncode\n~~~", "link leaves the folder: ../README.md")

    def test_a_closing_fence_is_indented_like_its_opening_fence(self):
        self.write("README.md", "# Index\n")
        self.assert_all_reported("closing fence is not indented like its opening fence", (
            "```\ncode\n    ```\n[a](README.md)\n```\n[x](../README.md)\n```\nend",
            "1. item\n   ```\n   code\n```\n[a](README.md)\n```\n[x](../README.md)",
            "1. item\n   ```\n   code\n      ```\n   [x](../README.md)",
        ))

    def test_a_line_that_would_end_a_list_items_fence_early_is_reported(self):
        self.write("README.md", "# Index\n")
        self.assert_reported("1. item\n   ```\n[x](../README.md)\n   ```", "indented less than its fence")

    def test_a_fence_left_open_is_reported(self):
        self.assert_reported("```json\n{}", "fenced block is not closed")

    def test_a_click_directive_in_a_diagram_is_reported(self):
        self.assert_reported("```mermaid\nflowchart LR\n  A --> B\n  click A href \"/README.md\"\n```",
                             "click directive in a diagram")

    def test_a_destination_on_the_next_line_is_reported(self):
        self.assert_reported("See [outside](\n/README.md\n).", "link destination must start on the line")

    # --- reference definitions and footnotes --------------------------------------------------

    def test_reference_definitions_and_footnotes_are_rejected(self):
        self.assert_all_reported("reference-style definition", (
            "See [the index][index].\n\n[index]: README.md#scope",
            "See [index].\n\n> [index]: README.md",
            "See [index][].\n\n- [index]: README.md",
            "See [index].\n\n[index]:README.md",
            "See [index].\n\n[index]:\n  README.md",
            "See [index].\n\n- [ ] [index]: README.md",
            "See [`index`].\n\n[`index`]: README.md",
            "See [two words].\n\n[two\nwords]: README.md",
            "A claim.[^1]\n\n[^1]: A footnote.",
            "A note [sic]: kept as written.",
            'See [a`].\n\n[a`]: README.md "`"',
        ))

    # --- code spans ----------------------------------------------------------------------------

    def test_a_backtick_outside_a_code_span_is_reported(self):
        self.write("README.md", "# Index\n")
        self.assert_all_reported("code span is not closed on its line", (
            "A span that `starts here\nand ends` on the next line.",
            "\\`[x](../README.md)\\`",
            "\\\\`a` and \\`[x](../README.md)`",
            "``a` [x](../README.md)",
            "<https://example.com/`> [x](../README.md) `",
        ))

    def test_an_escaped_backtick_does_not_hide_a_link(self):
        self.write("README.md", "# Index\n")
        self.assert_reported("\\`[x](../README.md)\\`", "link leaves the folder: ../README.md")

    def test_a_backtick_in_a_link_title_does_not_hide_the_next_link(self):
        self.write("README.md", "# Index\n")
        self.assert_all_reported("link destination not allowed", (
            '[t](README.md "`") [x](../README.md) `',
            '[t](README.md\n"`") [x](../README.md) `',
            "[t](README.md '`') ![x](/README.md) `",
        ))

    def test_a_backtick_that_a_bare_web_address_swallows_is_reported(self):
        self.assert_all_reported("code span is not closed on its line", (
            'https://example.co`<a href="/README.md">t</a>`',
            'See www.example.com/`<a href="/README.md">t</a>`',
            "Step 2http://example.com/`code` now.",
            ">www.example.com/`code` now.",
            "| a |\n|---|\n|www.example.com/`code`|",
            "(www.example.com/`code` now.",
        ))
        self.assert_all_accepted(("See https://example.com/a and `code`, or `https://example.com/`.",))

    def test_an_address_that_github_does_not_link_swallows_nothing(self):
        self.assert_all_accepted(("See awww.example.com/`code`, xhttp://example.com/`code` and 2www.example.com/`code`.",))

    def test_a_bare_web_address_may_hold_a_parent_step(self):
        self.assert_all_accepted(("See www.example.com/a/../b and https://example.com/a/../b.",))

    def test_a_bare_address_that_github_links_with_another_scheme_is_reported(self):
        self.assert_all_reported("link scheme not allowed", (
            "See ftp://example.com/x.", "See xmpp:user@example.com/room.", "Step 2ftp://example.com/x.",
            '[t](README.md "ftp://example.com/x")', 'x](README.md "ftp://example.com/x") y',
        ))
        self.assert_all_accepted(("Write `ftp://example.com/x` and `xmpp:user@example.com` as code.",
                                  "Use sftp://example.com/a/../b here."))

    def test_an_address_with_another_scheme_is_reported_once(self):
        for body in ("See ftp://example.com/a/../b.", "See xmpp:user@example.com/a/../b.", "See [x](ftp://example.com/x)."):
            with self.subTest(body=body):
                self.assert_one_problem(self.one_chapter(body), "link scheme not allowed")

    def test_a_backslash_inside_a_code_span_is_kept(self):
        self.assert_all_accepted(("Replace `/` and `\\` with `_`.", "The patterns ``a`b`` and `\\d+`."))

    # --- tables --------------------------------------------------------------------------------

    def test_a_code_span_in_a_table_may_not_hold_an_unescaped_pipe(self):
        self.write("README.md", "# Index\n")
        table = "| a | b |\n|---|---|\n"
        self.assert_all_reported("code span in a table holds an unescaped |", (
            table + "| `x | [t](../README.md) ` | c |",
            "a | b\n--- | ---\n`x | [t](../README.md) ` | c",
            table + "| `x \\\\| [t](../README.md) ` | c |",
        ))
        self.assert_all_accepted((table + "| `a \\| b` | c |", "The value is `a | b` in prose."))

    # --- characters that change how lines and blanks are read -----------------------------------

    def test_control_characters_and_unusual_spaces_are_reported(self):
        for char in ("\t", "\x0c", "\x0b", "\x1c", "\x85", "\u2028", "\u00a0", "\u200b", "\ufeff"):
            with self.subTest(char=repr(char)):
                self.assert_reported("Text" + char + "more.", "control or unusual space character")

    def test_a_file_with_windows_line_ends_is_accepted(self):
        (self.spec / "01-one.md").write_bytes(b"# One\r\n\r\n## First rule\r\n\r\nText with `code`.\r\n\r\n```json\r\n{}\r\n```\r\n")
        self.assertEqual(self.problems(), [])

    def test_a_byte_order_mark_is_reported(self):
        (self.spec / "01-one.md").write_bytes(b"\xef\xbb\xbf# One\n\n## First rule\n\nText.\n")
        self.assertTrue(any("control or unusual space character U+FEFF" in p for p in self.problems()))

    def test_only_a_line_feed_ends_a_line(self):
        self.write("README.md", "# Index\n")
        self.assert_reported("a\x0c```\n[x](../README.md)\n```", "link leaves the folder: ../README.md")

    def test_a_line_of_unusual_spaces_does_not_end_an_html_block(self):
        self.assert_reported('<details>\n\u00a0\n` <iframe src="/README.md"></iframe> `', "inside an HTML block")

    # --- missing targets in every allowed form -------------------------------------------------

    def test_missing_targets_are_reported_in_every_link_form(self):
        for body, fragment in (('See [x](missing.md "Title").', "link to missing file missing.md"),
                               ("See [`a.b`](missing.md).", "link to missing file missing.md"),
                               ("![x](missing.png)", "link to missing file missing.png"),
                               ('See [x](README.md#no-such-heading "T").', "link to missing anchor README.md#no-such-heading")):
            with self.subTest(body=body):
                self.assert_one_problem(self.one_chapter(body), fragment)


class AlsoFiles(LintCase):
    def test_link_into_the_folder_with_an_existing_anchor_is_accepted(self):
        self.write("checklist.md", "# Checklist\n\n[First rule](spec/01-one.md#first-rule)\n")
        self.assertEqual(self.problems(also=["checklist.md"]), [])

    def test_link_into_the_folder_with_a_missing_anchor_is_reported(self):
        self.write("checklist.md", "# Checklist\n\n[First rule](spec/01-one.md#second-rule)\n")
        self.assert_one_problem(self.problems(also=["checklist.md"]), "link to missing anchor spec/01-one.md#second-rule")

    def test_link_to_a_missing_file_is_reported(self):
        self.write("checklist.md", "# Checklist\n\n[Trace](golden/01.jsonl)\n")
        self.assert_one_problem(self.problems(also=["checklist.md"]), "link to missing file golden/01.jsonl")

    def test_link_to_an_existing_file_or_folder_is_accepted(self):
        self.write("golden/01.jsonl", "{}\n")
        self.write("checklist.md", "# Checklist\n\n[Trace](golden/01.jsonl) and [the spec](spec/)\n")
        self.assertEqual(self.problems(also=["checklist.md"]), [])

    def test_missing_anchor_in_another_also_file_is_reported(self):
        self.write("requirements.md", "# Requirements\n\n## REQ-ONE-001\n\nText.\n")
        self.write("checklist.md", "# Checklist\n\n[One](requirements.md#req-one-001) [Two](requirements.md#req-two-002)\n")
        problems = self.problems(also=["checklist.md", "requirements.md"])
        self.assert_one_problem(problems, "link to missing anchor requirements.md#req-two-002")

    def test_missing_anchor_in_a_markdown_file_that_is_not_linted_is_reported(self):
        self.write("docs/design.md", "# Design\n\n## Staging\n\nText.\n")
        self.write("requirements.md", "# Requirements\n\n[ok](docs/design.md#staging) [bad](docs/design.md#missing)\n")
        self.assert_one_problem(self.problems(also=["requirements.md"]), "link to missing anchor docs/design.md#missing")

    def test_also_file_gets_the_wording_checks(self):
        self.write("checklist.md", "# Checklist\n\nThis is TODO.\n")
        self.assert_one_problem(self.problems(also=["checklist.md"]), "wording to review")


class Addresses(LintCase):
    def test_a_private_address_is_reported(self):
        self.write("spec/01-one.md", "# One\n\n## First rule\n\nThe printer is at 192.168.1.5 today.\n")
        self.assert_one_problem(self.problems(), "looks like a real secret, address or email")

    def test_a_dotted_version_number_is_not_an_address(self):
        self.write("spec/01-one.md", '# One\n\n## First rule\n\nThe module reports `"sw_ver": "01.10.00.00"`.\n')
        self.assertEqual(self.problems(), [])

    def test_the_secret_patterns_can_be_applied_to_any_text(self):
        self.assertEqual(lint_spec.secrets('"sw_ver":"01.10.00.00"'), [])
        self.assertEqual(lint_spec.secrets("http://192.168.1.5/webcam"), ["192.168.1.5"])


class Allowlist(LintCase):
    NOTICE = "Its default STUN server is `stun:stun.cloudflare.com:3478`; trusted ranges are `10.0.0.0/8`, `172.16.0.0/12` and `192.168.0.0/16`.\n"
    ENTRY = {"02-two.md": {"stun.cloudflare.com": "an example", "10.0.0.0/8": "a range", "172.16.0.0/12": "a range", "192.168.0.0/16": "a range"}}

    def test_the_text_a_file_allows_is_accepted_in_that_file(self):
        self.write("spec/02-two.md", "# Two\n\n## First rule\n\n" + self.NOTICE)
        with mock.patch.dict(lint_spec.ALLOW, self.ENTRY):
            self.assertEqual(self.problems(), [])

    def test_the_same_text_in_another_file_is_reported(self):
        self.write("spec/01-one.md", "# One\n\n## First rule\n\n" + self.NOTICE)
        with mock.patch.dict(lint_spec.ALLOW, self.ENTRY):
            self.assertEqual(len(self.problems()), 4, self.problems())


class Implementations(LintCase):
    def test_a_chapter_that_names_an_implementation_is_reported(self):
        self.write("spec/01-one.md", "# One\n\n## First rule\n\nOrcaSonar answers within 2 s.\n")
        self.assert_one_problem(self.problems(), "names an implementation")

    def test_a_reference_implementation_note_is_reported(self):
        self.write("spec/01-one.md", "# One\n\n## First rule\n\n> **Reference implementation.** It answers within 2 s.\n")
        self.assert_one_problem(self.problems(), "names an implementation")

    def test_a_wire_value_in_lower_case_is_accepted(self):
        self.write("spec/01-one.md", '# One\n\n## First rule\n\nThe module is `{"name": "orcasonar"}`.\n')
        self.assertEqual(self.problems(), [])

    def test_a_web_address_that_carries_the_name_is_accepted(self):
        self.write("spec/01-one.md", "# One\n\n## First rule\n\nThe schemas live at https://github.com/OrcaSlicer/OPCP.\n")
        self.assertEqual(self.problems(), [])

    def test_a_file_outside_the_folder_may_name_an_implementation(self):
        self.write("requirements.md", "# Requirements\n\nOrcaSonar stages every print ([First rule](spec/01-one.md#first-rule)).\n")
        self.write("spec/01-one.md", "# One\n\n## First rule\n\nText.\n")
        self.assertEqual(self.problems(also=["requirements.md"]), [])

    def test_the_readme_is_checked_like_a_chapter(self):
        self.write("spec/README.md", "# Spec\n\n## Implementations\n\nOrcaSonar implements the Printer role.\n")
        self.assert_one_problem(self.problems(), "names an implementation")


class RoleName(LintCase):
    """The client role is called Client; `Slicer` is not a role."""

    def one_chapter(self, body):
        self.write("spec/01-one.md", "# One\n\n## First rule\n\n" + body + "\n")
        return self.problems()

    def test_the_role_name_is_reported_wherever_a_chapter_uses_it(self):
        for body in ("The Slicer MUST send it.",
                     "Slicers send it.",
                     "### Request (Slicer \u2192 Printer)",
                     "| Direction |\n|---|\n| Slicer to Printer |",
                     "The value is `Slicer`.",
                     "```mermaid\nsequenceDiagram\n    participant Slicer\n```",
                     '```json\n{"from": "Slicer"}\n```',
                     "<details>\n<summary>What the Slicer sends</summary>\n\nText.\n\n</details>"):
            with self.subTest(body=body):
                self.assert_one_problem(self.one_chapter(body), "names a role that the protocol does not have")

    def test_every_use_on_a_line_is_reported_with_its_line_number(self):
        problems = self.one_chapter("Text.\n\nThe Slicer asks and the Slicer waits.")
        self.assertEqual(len(problems), 2, problems)
        self.assertTrue(all(p.startswith("01-one.md:7: ") for p in problems), problems)

    def test_the_kind_of_program_and_wire_values_are_accepted(self):
        for body in ("A Client is any program, such as a slicer.", "The type is `urn:orcaslicer-org:device:orcasonar`."):
            with self.subTest(body=body):
                self.assertEqual(self.one_chapter(body), [])

    def test_a_program_name_that_ends_in_the_word_is_accepted(self):
        self.write("spec/01-discovery.md", "# Discovery\n\n## Scope\n\nOrcaSlicer keeps the registry of model ids.\n")
        self.assertEqual(self.problems(), [])

    def test_a_web_page_in_the_folder_is_checked_too(self):
        self.write("spec/explorer.html", "<p>OrcaSlicer</p>\n<script>const s = '" + "x" * 500 + " The Slicer reads it. " + "y" * 500 + "';</script>\n")
        problems = self.problems()
        self.assert_one_problem(problems, "The Slicer reads it.")
        self.assertTrue(problems[0].startswith("explorer.html:2: "), problems)
        self.assertLess(len(problems[0]), 300)

    def test_the_text_a_file_allows_is_accepted_in_that_file_alone(self):
        text = "The label reads `Slicer version`.\n"
        self.write("spec/01-one.md", "# One\n\n## First rule\n\n" + text)
        self.write("spec/02-two.md", "# Two\n\n## Second rule\n\n" + text)
        with mock.patch.dict(lint_spec.ALLOW, {"02-two.md": {"Slicer version": "a label"}}):
            problems = self.problems()
        self.assert_one_problem(problems, "names a role that the protocol does not have")
        self.assertTrue(problems[0].startswith("01-one.md:5: "), problems)

    def test_a_file_outside_the_folder_may_use_the_word(self):
        self.write("requirements.md", "# Requirements\n\nThe Slicer reads it ([First rule](spec/01-one.md#first-rule)).\n")
        self.assertEqual(self.problems(also=["requirements.md"]), [])


class CommandLine(LintCase):
    def setUp(self):
        super().setUp()
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    def test_exit_code_and_also_argument(self):
        self.write("checklist.md", "# Checklist\n\n[Trace](golden/01.jsonl)\n")
        self.assertEqual(lint_spec.main([str(self.spec)]), 0)
        self.assertEqual(lint_spec.main([str(self.spec), "--also", str(self.base / "checklist.md")]), 1)

    def test_mermaid_preview_is_written_beside_the_tool_not_beside_the_spec(self):
        self.write("spec/01-one.md", "# One\n\n## First rule\n\n```mermaid\nflowchart LR\n  a --> b\n```\n")
        out = pathlib.Path(lint_spec.__file__).resolve().parent / "out" / "mermaid.html"
        if out.exists():
            out.unlink()
        self.assertEqual(lint_spec.main([str(self.spec), "--mermaid"]), 0)
        self.assertTrue(out.exists())
        self.assertFalse((self.base / "lint").exists())


if __name__ == "__main__":
    unittest.main()
