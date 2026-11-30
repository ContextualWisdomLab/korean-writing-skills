#!/usr/bin/env python3
"""Check that source IDs cited by a shipped skill are defined in a ledger.

Each skill is packaged independently, so its source IDs must resolve in its own
``references/source-ledger.md``. A pointer to the other skill's ledger is
allowed only when the IDs are qualified with that skill name in the same prose
run, e.g. ``korean-editing K2`` or ``korean-editing M-HANI1–4, M-HEO1``.
Run: uv run --locked python tests/source_traceability_test.py

Recognized source-ID citations are prose-only; CommonMark code, HTML text, link
destinations and bare URLs are skipped, and prose runs break at line ends.
The qna_seq duplicate guard reads Markdown destinations plus visible HTML text
and anchor hrefs in document order, preserving code/comment state across blocks:

- a ledger family followed by a number, e.g. ``N-Q3``, ``S8``, ``P-SONG2008``.
  Families are derived from the IDs the two ledgers define, plus the committed
  ``BASELINE_FAMILIES``, so deleting a whole family does not hide its citations;
- an atomic ledger name, e.g. ``A-REF``, or an unknown name with a registered
  atomic prefix, e.g. ``A-STU``;
- an unknown hyphenated family with a number, e.g. ``B-NEW1``;
- ranges with ``–``, ``-``, ``~`` or ``—`` and lists with ``·``, ``/`` or
  ``,``. A spaced range (``S1 – 12``) or a comma item (``S1, 12``) without the
  family name counts only when the number is not followed by a Hangul word
  other than a particle, so ``K2 – 9개`` and ``G1, 2023년`` stay prose.
  Descending ranges and ranges longer than 50 are rejected; an ascending range
  whose two ends both have four digits (years) is checked at its ends only.

Prose includes link text and image alt text. Unknown families without a
hyphen, such as ``A4``, ``X9``, ``KS9`` or ``PDF1``, are not recognized, and
unqualified ``H`` numbers in the APA skill are read as hypotheses. This is a
citation-to-ledger gate for the forms above. It does not prove that a ledger
entry was read correctly or that a rule is supported by its source.
"""
from __future__ import annotations

import copy
import re
from types import SimpleNamespace
from html.parser import HTMLParser
from pathlib import Path

from markdown_it import MarkdownIt

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("korean-editing", "apa7-manuscript-writing")

# Abbreviations whose definition sentence must stay in the named ledger entry.
ALIASES = {
    "korean-editing": {"N41": "K2", "N42": "K2", "N43": "K2"},
}
ALIAS_DEFINITION_TEXT = {("korean-editing", "K2"): "N41·N42·N43"}
# In APA prose an unqualified H1–H5 normally means hypotheses.
EXCLUDED_UNQUALIFIED_FAMILIES = {"apa7-manuscript-writing": {"H"}}
MAX_RANGE = 50
# Unhyphenated families that stay recognized even if a ledger loses them all.
BASELINE_FAMILIES = frozenset({"E", "G", "H", "J", "K", "N", "S", "U"})

# A ledger ID has a number (S1, N-Q3) or a hyphenated family name (A-REF,
# U-KHU). Field labels such as ``URL`` or ``SHA-256`` are not definitions:
# every hyphenated segment of an ID must contain a letter.
ID_NAME = r"(?:[A-Z][A-Z0-9]*(?:-[A-Z0-9]*[A-Z][A-Z0-9]*)+|[A-Z]+\d+)"
HEADING_DEFINITION = re.compile(rf"^##\s+({ID_NAME})\s+·")
# Only an explicit 과/와 joiner adds a second ID to the same heading.
HEADING_JOINED_DEFINITION = re.compile(rf"(?:과|와)\s+({ID_NAME})\s+·")
TABLE_DEFINITION = re.compile(rf"^\|\s*({ID_NAME})\s*\|")
BULLET_DEFINITION = re.compile(rf"^-\s+({ID_NAME}):")

# Consume the complete definition grammar before deciding whether it is a
# source ID; in particular U-KHU2-UNKNOWN9 must not become U-KHU2.
TOKEN = re.compile(rf"(?<![A-Za-z0-9_%/.#-])({ID_NAME}|[A-Z]+)(?![A-Za-z0-9_])")
# Recheck only an unconsumed slash after a source citation, never a path start.
SLASH_ENDPOINT = re.compile(rf"({ID_NAME})(?![A-Za-z0-9_])")
NUMBER_END = r"(?![A-Za-z0-9_]|\.\d)"
# A bare number in a spaced range or comma list must not start a Hangul word
# (9개, 3가지); accept only complete particles, not their first syllable.
BARE_NUMBER_END = NUMBER_END + r"(?![가-힣])|(?=(?:은|는|이|가|을|를|과|와|의|에|에서|도|로|으로|만)(?![가-힣]))"
RANGE_TAIL = (
    r"(?:[–~—-]|[ \t][–~—-]|[–~—-][ \t]|[ \t][–~—-][ \t])(?:{family}(\d+)" + NUMBER_END + r"|(?<=[–~—-])(\d+)" + NUMBER_END
    + r"|(?<=[ \t])(\d+)(?:" + BARE_NUMBER_END + r"))"
)
LIST_TAIL = (
    r"(?:[·/](?:{family})?(\d+)" + NUMBER_END + r"|,(?![ \t]*(?:[A-Z]+(?:-[A-Z]+)*\d+)?[ \t]*[–~—-])[ \t]*(?:{family}(\d+)" + NUMBER_END
    + r"|(\d+)(?:" + BARE_NUMBER_END + r")))"
)
CARRY_GAP = re.compile(r"[ \t\u00a0]*[·,][ \t\u00a0]*")
QUALIFIER_BEFORE = re.compile(r"(?<![A-Za-z0-9-])(korean-editing|apa7-manuscript-writing)[ \t\u00a0]+$")
QUALIFIER_WINDOW = 64
URL = re.compile(r"<?https?://[^\s)>|]+>?")


def family_of(identifier: str) -> str:
    return re.sub(r"\d+$", "", identifier)


def _commonmark_lines(text: str, *, keepends: bool = False) -> list[str]:
    """Split only on CommonMark line endings (CRLF, CR, LF), not Unicode separators."""
    if not text:
        return []
    parts = re.split(r"(\r\n|\r|\n)", text)
    lines: list[str] = []
    for index in range(0, len(parts), 2):
        body = parts[index]
        ending = parts[index + 1] if index + 1 < len(parts) else ""
        if not body and not ending and index == len(parts) - 1:
            continue
        lines.append(body + ending if keepends else body)
    return lines


def ledger_definitions(ledger_text: str) -> tuple[dict[str, int], list[str]]:
    """Return definitions from rendered CommonMark blocks, with line numbers."""
    lines = _commonmark_lines(ledger_text)
    defined: dict[str, int] = {}
    errors: list[str] = []
    env = {}
    markdown = MarkdownIt("commonmark").enable("table")
    tokens = markdown.parse(ledger_text, env)
    for position, token in enumerate(tokens):
        if token.type == "fence" or token.type == "html_block" or token.map is None:
            continue
        if token.type == "heading_open" and token.tag == "h2":
            # Reuse the prose run boundaries, not raw code/comment/destination
            # bytes. A non-text inline token cannot join two definition halves.
            match = HEADING_DEFINITION.match(lines[token.map[0]])
            runs = prose_segments("## " + tokens[position + 1].content)
            found = [match.group(1)] if match else []
            if match:
                for _, run in runs:
                    found.extend(HEADING_JOINED_DEFINITION.findall(run))
        elif token.type == "inline" or token.type == "paragraph_open":
            continue
        elif token.type == "paragraph_close":
            continue
        elif token.type == "table_open" or token.type == "bullet_list_open":
            continue
        elif token.type == "tr_open" and token.map is not None:
            row = lines[token.map[0]]
            match = TABLE_DEFINITION.match(row)
            found = [match.group(1)] if match else []
        elif token.type == "list_item_open" and token.map is not None:
            line = lines[token.map[0]]
            match = BULLET_DEFINITION.match(line)
            found = [match.group(1)] if match else []
        else:
            continue
        for identifier in found:
            line_number = (token.map[0] + 1) if token.map else 0
            if identifier in defined:
                errors.append(f"duplicate ledger ID {identifier} at lines {defined[identifier]} and {line_number}")
            else:
                defined[identifier] = line_number
    return defined, errors


def _ledger_section(ledger_text: str, identifier: str) -> str:
    lines = _commonmark_lines(ledger_text)
    for index, line in enumerate(lines):
        match = HEADING_DEFINITION.match(line)
        if match and match.group(1) == identifier:
            end = next((j for j in range(index + 1, len(lines)) if lines[j].startswith("## ")), len(lines))
            return "\n".join(lines[index:end])
    return ""


def prose_segments(text: str) -> list[tuple[int, str]]:
    """Return (one-based line, text) prose runs from CommonMark inline text.

    Runs break at line ends, code, HTML, link boundaries and bare URLs, so a
    qualifier cannot carry across them.
    """
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        closing = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
        if closing is not None:
            lines[: closing + 1] = [""] * (closing + 1)
    segments: list[tuple[int, str]] = []
    for token in MarkdownIt("commonmark").parse("\n".join(lines)):
        if token.type != "inline" or token.map is None:
            continue
        line = token.map[0] + 1
        buffer: list[str] = []

        def flush() -> None:
            joined = "".join(buffer)
            buffer.clear()
            segments.extend((line, part) for part in URL.split(joined) if part.strip())

        def consume(children) -> None:
            nonlocal line
            for child in children:
                if child.type == "text":
                    buffer.append(child.content)
                elif child.type in {"softbreak", "hardbreak"}:
                    flush()
                    line += 1
                elif child.type in {"em_open", "em_close", "strong_open", "strong_close"}:
                    continue
                elif child.type == "image":
                    flush()
                    consume(child.children or [])
                    flush()
                else:
                    flush()

        consume(token.children or [])
        flush()
    return segments


class _Index:
    """Defined IDs and numbered families derived from both ledgers."""

    def __init__(self, ledgers: dict[str, dict[str, int]]):
        self.defined = ledgers
        self.numbered: dict[str, set[str]] = {}
        self.atomic_prefixes: set[str] = set()
        for skill, defined in ledgers.items():
            names = set(defined) | set(ALIASES.get(skill, {}))
            self.numbered[skill] = {family_of(name) for name in names if re.search(r"\d$", name)}
            self.atomic_prefixes |= {name.split("-")[0] for name in names if "-" in name and not re.search(r"\d$", name)}
        self.all_numbered = set().union(BASELINE_FAMILIES, *self.numbered.values())

    def is_defined(self, skill: str, identifier: str) -> bool:
        return ALIASES.get(skill, {}).get(identifier, identifier) in self.defined.get(skill, {})


def _expand(prose: str, end: int, family: str, digits: str) -> tuple[list[str], int, str | None]:
    """Expand a range or list that follows ``family+digits`` at ``end``."""
    identifiers = [family + digits]
    escaped = re.escape(family)
    compound_tail = re.compile(r"-[A-Z0-9]*[A-Z]")
    same_family_tail = re.compile(rf"(?:-{escaped}\d+)+(?![A-Za-z0-9_-])")

    def tail_match(pattern):
        matched = pattern.match(prose, end)
        if matched and compound_tail.match(prose, matched.end()) and not same_family_tail.match(prose, matched.end()):
            return None  # Do not consume a complete ID's numeric prefix.
        return matched

    ranged = tail_match(re.compile(RANGE_TAIL.format(family=escaped)))
    if ranged:
        stop_digits = next(group for group in ranged.groups() if group)
        start, stop = int(digits), int(stop_digits)
        end = ranged.end()
        if len(digits) == 4 and len(stop_digits) == 4 and start <= stop:
            identifiers.append(family + stop_digits)
        elif stop < start:
            return identifiers, end, f"descending range {family}{digits}–{stop_digits}"
        elif digits.startswith("0") or stop_digits.startswith("0"):
            identifiers.append(family + stop_digits)
        elif stop - start > MAX_RANGE:
            return identifiers, end, f"range {family}{digits}–{stop_digits} is longer than {MAX_RANGE}"
        else:
            identifiers = [family + str(n) for n in range(start, stop + 1)]
    listed = re.compile(LIST_TAIL.format(family=escaped))
    ranged_after = re.compile(RANGE_TAIL.format(family=escaped))
    previous_text = identifiers[-1][len(family):]
    previous = int(previous_text)
    errors: list[str] = []
    while True:
        year_tail = re.match(r"[·/](\d{4,})(?![A-Za-z0-9_]|\.\d)", prose[end:])
        if year_tail and int(year_tail.group(1)) < previous:
            errors.append(f"descending range {family}{previous}–{year_tail.group(1)}")
            identifiers.append(family + year_tail.group(1))
            previous_text = year_tail.group(1)
            previous = int(previous_text)
            end += year_tail.end()
            continue
        item = tail_match(listed)
        if item:
            number = next(group for group in item.groups() if group)
            identifiers.append(family + number)
            previous, previous_text = int(number), number
            end = item.end()
            continue
        nxt = tail_match(ranged_after)
        if nxt is None:
            break
        number = next(group for group in nxt.groups() if group)
        stop = int(number)
        end = nxt.end()
        if stop == previous:
            identifiers.append(family + number)
        elif stop < previous:
            errors.append(f"descending range {family}{previous}–{number}")
            identifiers.append(family + number)
        elif (number.startswith("0") or previous_text.startswith("0") or (len(previous_text) == 4 and len(number) == 4)) and int(number) >= previous:
            identifiers.append(family + number)
        elif stop - previous > MAX_RANGE:
            errors.append(f"range {family}{previous}–{number} is longer than {MAX_RANGE}")
            identifiers.append(family + number)
        else:
            identifiers.extend(family + str(n) for n in range(previous + 1, stop + 1))
        previous, previous_text = stop, number
    return identifiers, end, "; ".join(errors) or None


def check_document(text: str, skill: str, index: _Index) -> list[tuple[int, str]]:
    """Return (line, message) errors for one skill document."""
    errors: list[tuple[int, str]] = []
    excluded = EXCLUDED_UNQUALIFIED_FAMILIES.get(skill, set())
    for line, prose in prose_segments(text):
        carry: str | None = None
        position = 0
        matches = iter(TOKEN.finditer(prose))
        pending = None
        while (match := pending or next(matches, None)) is not None:
            slash_endpoint = pending is not None
            pending = None
            if match.start() < position:
                continue
            identifier = match.group(1)
            # Repeated same-family ASCII steps remain ranges, not compound IDs.
            ranged_name = re.fullmatch(r"([A-Z]+(?:-[A-Z]+)*)(\d+)(?:-\1\d+)+", identifier)
            if ranged_name and not any(identifier in defined for defined in index.defined.values()):
                family, digits = ranged_name.groups()
                token_end = match.start() + len(family) + len(digits)
            else:
                family = family_of(identifier)
                digits = identifier[len(family):]
                token_end = match.end()
            qualified = QUALIFIER_BEFORE.search(prose, max(0, match.start() - QUALIFIER_WINDOW), match.start())
            if qualified:
                owner: str | None = qualified.group(1)
            elif slash_endpoint:
                owner = carry  # The same list keeps its explicitly qualified owner.
            elif (
                carry
                and CARRY_GAP.fullmatch(prose[position:match.start()])
                and family in index.numbered.get(carry, set()) | set(index.defined.get(carry, {}))
            ):
                owner = carry
            else:
                owner = None
            context = owner or skill
            if digits:
                known = family in index.all_numbered
                if (known and owner is None and family in excluded) or (not known and "-" not in family):
                    position, carry = match.end(), None
                    continue
                identifiers, position, malformed = _expand(prose, token_end, family, digits)
                if malformed:
                    errors.append((line, f"malformed source ID {malformed}"))
            else:
                position = match.end()
                if "-" in family and family in index.numbered.get(context, set()):
                    carry = owner  # bare family reference such as M-HANI
                    continue
                atomic = family.split("-")[0] in index.atomic_prefixes and re.fullmatch(r"[A-Z]+(?:-[A-Z]{2,})+", family)
                compound = re.search(r"\d", family) and re.fullmatch(ID_NAME, family)
                if not (atomic or compound or family in index.defined.get(context, {})):
                    carry = None
                    continue
                identifiers = [family]
            carry = owner
            for identifier in identifiers:
                if index.is_defined(context, identifier):
                    continue
                if owner is None and any(index.is_defined(other, identifier) for other in SKILLS if other != skill):
                    errors.append((line, f"{identifier} belongs to another skill ledger; qualify it with that skill name"))
                else:
                    errors.append((line, f"source ID {identifier} is not defined in {context} ledger"))
            if prose[position:position + 1] == "/":
                pending = SLASH_ENDPOINT.match(prose, position + 1)
    return errors


QNA_HEADING = re.compile(r"^##\s+(N-Q\d+)\s+·")
QNA_SEQUENCE = re.compile(r"\bqna_seq\s*=\s*(\d+)\b")


def _has_unclosed_html_comment(source: str, cdata_elem: str | None = None) -> bool:
    """Find an unfinished comment in unparsed input, excluding script/style raw text."""
    if cdata_elem in {"script", "style"}:
        closing_rawtext = re.search(
            rf"</{re.escape(cdata_elem)}(?=[\t\n\r\f />])[^>]*>", source, re.IGNORECASE | re.ASCII
        )
        if closing_rawtext is None:
            return False
        source = source[closing_rawtext.start():]

    cursor = 0
    while cursor < len(source):
        comment_start = source.find("<!--", cursor)
        rawtext_start = re.search(r"<\s*(script|style)(?=[\t\n\r\f />])[^>]*>", source[cursor:], re.IGNORECASE | re.ASCII)
        rawtext_position = cursor + rawtext_start.start() if rawtext_start else -1
        if rawtext_start and (comment_start < 0 or rawtext_position < comment_start):
            tag = rawtext_start.group(1)
            rawtext_content_start = cursor + rawtext_start.end()
            closing_rawtext = re.search(
                rf"</{re.escape(tag)}(?=[\t\n\r\f />])[^>]*>",
                source[rawtext_content_start:],
                re.IGNORECASE | re.ASCII,
            )
            if closing_rawtext is None:
                return False
            cursor = rawtext_content_start + closing_rawtext.end()
            continue
        if comment_start < 0:
            return False
        comment_end = source.find("-->", comment_start + 4)
        if comment_end < 0:
            return True
        cursor = comment_end + 3
    return False


class _AnchorHrefParser(HTMLParser):
    """Collect ordered visible-text and href events, excluding examples."""

    _BLOCK_TAGS = {
        "address", "article", "aside", "blockquote", "body", "dd", "details", "div",
        "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form",
        "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "li", "main",
        "nav", "ol", "p", "section", "summary", "table", "tbody", "td", "tfoot",
        "th", "thead", "tr", "ul",
    }

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.events: list[tuple[str, str]] = []
        self._literal_depth = 0
        self._non_visible_depth = 0
        self._comment_open = False

    def fork(self) -> "_AnchorHrefParser":
        """Copy parser buffers, including the independent 3.14 pending queue."""
        clone = _AnchorHrefParser()
        for name, value in vars(self).items():
            if name != "events":
                setattr(clone, name, copy.deepcopy(value))
        clone.events = []
        return clone

    def _boundary(self) -> None:
        self.events.append(("boundary", ""))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        normalized = tag.casefold()
        if self._literal_depth:
            if normalized in {"code", "pre"}:
                self._boundary()
                self._literal_depth += 1
            return
        if normalized in {"style", "script"}:
            self._boundary()
            self._non_visible_depth += 1
            return
        if self._non_visible_depth:
            return
        if normalized in {"code", "pre"}:
            self._boundary()
            self._literal_depth = 1
            return
        if normalized in self._BLOCK_TAGS:
            self._boundary()
        if normalized == "a":
            for name, value in attrs:
                if name and name.casefold() == "href" and value:
                    self._boundary()
                    self.events.append(("href", value))
                    self._boundary()
                    break
        elif normalized in {"br", "hr"}:
            self._boundary()

    @property
    def in_literal(self) -> bool:
        return self._literal_depth > 0

    @property
    def in_non_visible(self) -> bool:
        return self._non_visible_depth > 0

    def feed(self, data: str) -> None:
        """Flush deferred raw-text and comment closes before later tokens inspect visibility."""
        pending = getattr(self, "_pending", None)
        pending_text = "".join(pending or ())
        buffered_input = self.rawdata + pending_text + data
        rawtext_close_pending = bool(pending) and self.cdata_elem in {"script", "style"} and re.search(
            rf"</{re.escape(self.cdata_elem)}(?=[\t\n\r\f />])",
            buffered_input,
            re.IGNORECASE | re.ASCII,
        )
        comment_close_pending = self._comment_open and "-->" in buffered_input
        has_parse_threshold = hasattr(self, "_parse_threshold")
        previous_threshold = getattr(self, "_parse_threshold", None)
        flush_pending = has_parse_threshold and (rawtext_close_pending or comment_close_pending)
        if flush_pending:
            self._parse_threshold = 1
        try:
            super().feed(data)
        except BaseException:
            if flush_pending:
                self._parse_threshold = previous_threshold
            raise
        buffered = self.rawdata + "".join(getattr(self, "_pending", ()))
        self._comment_open = _has_unclosed_html_comment(buffered, self.cdata_elem)

    @property
    def in_comment(self) -> bool:
        """Return wrapper-tracked comment state, independent of rawdata buffering."""
        return self._comment_open

    def close(self) -> None:
        if self.in_comment:
            self.rawdata = ""
            pending = getattr(self, "_pending", None)
            if pending is not None:
                pending.clear()
            if hasattr(self, "_pending_len"):
                self._pending_len = 0
            self._comment_open = False
            self._boundary()
        super().close()

    def handle_endtag(self, tag: str) -> None:
        normalized = tag.casefold()
        if self._literal_depth:
            if normalized in {"code", "pre"}:
                self._literal_depth -= 1
                self._boundary()
            return
        if normalized in {"style", "script"}:
            if self._non_visible_depth:
                self._non_visible_depth -= 1
                if not self._non_visible_depth:
                    self._boundary()
            return
        if self._non_visible_depth:
            return
        if normalized in self._BLOCK_TAGS or normalized in {"br", "hr"}:
            self._boundary()

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        normalized = tag.casefold()
        if normalized in {"code", "pre", "style", "script"}:
            if self._literal_depth or self._non_visible_depth:
                return
            self._boundary()
            self._boundary()
            return
        self.handle_starttag(tag, attrs)
        if normalized in self._BLOCK_TAGS or normalized in {"br", "hr"}:
            self._boundary()

    def handle_data(self, data: str) -> None:
        if not self.in_literal and not self.in_non_visible and data:
            self.events.append(("text", data))

    def handle_comment(self, data: str) -> None:
        self._boundary()


def _source_block_separator(
    source_lines: list[str],
    previous_end_line: int | None,
    previous_content: str,
    next_start_line: int,
    next_content: str,
    source_cursors: dict[int, int] | None = None,
) -> str:
    """Preserve raw separators while consuming repeated fragments in source order."""
    cursors = source_cursors if source_cursors is not None else {}
    if next_start_line >= len(source_lines):
        return ""
    next_line = source_lines[next_start_line].rstrip("\r\n")
    next_content_lines = _commonmark_lines(next_content)
    first_content_line = next_content_lines[0] if next_content_lines else ""

    if previous_end_line is None:
        if first_content_line:
            position = next_line.find(first_content_line, cursors.get(next_start_line, 0))
            if position >= 0:
                cursors[next_start_line] = position + len(first_content_line)
        return ""

    if next_start_line == previous_end_line - 1:
        cursor = cursors.get(next_start_line, 0)
        next_fragment = first_content_line.strip()
        if next_fragment:
            next_position = next_line.find(next_fragment, cursor)
            if next_position >= 0:
                cursors[next_start_line] = next_position + len(next_fragment)
                return next_line[cursor:next_position]
            # Markdown may normalize escaped table pipes, so the rendered cell
            # text is not always searchable in the raw source line. Keep a
            # harmless boundary rather than concatenating adjacent cell text.
            return " "
        return ""
    if next_start_line < previous_end_line - 1:
        return ""

    separator = "".join(
        line[len(line.rstrip("\r\n")) :]
        for line in source_lines[previous_end_line - 1 : next_start_line]
    )
    trailing = re.search(r"(?:\r\n|\n|\r)+$", previous_content)
    if trailing:
        existing = trailing.group(0)
        overlap = 0
        for size in range(min(len(existing), len(separator)), 0, -1):
            if existing.endswith(separator[:size]):
                overlap = size
                break
        separator = separator[overlap:]

    if first_content_line:
        cursor = cursors.get(next_start_line, 0)
        position = next_line.find(first_content_line, cursor)
        marker = re.match(r"^\s*(?:#{1,6}\s+|>\s*|[-+*]\s+|\d+[.)]\s+)", next_line)
        if position == cursor and marker and cursor == 0:
            candidate = next_line.rfind(first_content_line)
            if candidate >= marker.end():
                position = candidate
        if position > cursor:
            separator += next_line[cursor:position]
        elif position < 0 and marker:
            separator += marker.group(0)
        if position >= 0:
            cursors[next_start_line] = position + len(first_content_line)
    return separator

def _normalized_inline_children(source: str, env) -> list:
    """Parse a Markdown suffix through core normalization using the document env."""
    inline_markdown = MarkdownIt("commonmark")
    parsed = inline_markdown.parseInline(source, env)
    return parsed[0].children or [] if parsed else []


def _advance_inline_html_state(parser: _AnchorHrefParser, token, env) -> list[tuple[str, str]]:
    """Return HTML and Markdown events in source order, preserving parser state."""
    source = token.content
    children = token.children or []
    events: list[tuple[str, str]] = []

    if parser.in_comment:
        closing = source.find("-->")
        if closing < 0:
            previous_count = len(parser.events)
            parser.feed(source)
            events.extend(parser.events[previous_count:])
            return events
        previous_count = len(parser.events)
        parser.feed(source[:closing + 3])
        events.extend(parser.events[previous_count:])
        suffix = source[closing + 3:]
        if suffix:
            suffix_children = _normalized_inline_children(suffix, env)
            events.extend(
                _advance_inline_html_state(
                    parser,
                    SimpleNamespace(content=suffix, children=suffix_children),
                    env,
                )
            )
        return events

    raw_cursor = 0
    for child in children:
        if child.type == "html_inline":
            position = source.find(child.content, raw_cursor)
            if position < 0:
                position = raw_cursor
            else:
                raw_cursor = position + len(child.content)
            previous_count = len(parser.events)
            parser.feed(child.content)
            events.extend(parser.events[previous_count:])

            if parser.in_comment:
                after_child = position + len(child.content)
                closing = source.find("-->", after_child)
                if closing < 0:
                    previous_count = len(parser.events)
                    parser.feed(source[after_child:])
                    events.extend(parser.events[previous_count:])
                    return events

                previous_count = len(parser.events)
                parser.feed(source[after_child:closing + 3])
                events.extend(parser.events[previous_count:])
                suffix = source[closing + 3:]
                if suffix:
                    suffix_children = _normalized_inline_children(suffix, env)
                    events.extend(
                        _advance_inline_html_state(
                            parser,
                            SimpleNamespace(content=suffix, children=suffix_children),
                            env,
                        )
                    )
                return events
            continue

        if parser.in_comment or parser.in_literal or parser.in_non_visible:
            continue
        if child.type == "link_open":
            events.extend(
                (("boundary", ""), ("href", child.attrGet("href") or ""), ("boundary", ""))
            )
        elif child.type == "text":
            events.append(("text", child.content))
        elif child.type in {"code_inline", "hardbreak"}:
            events.append(("boundary", ""))
        elif child.type == "softbreak":
            events.append(("text", " "))

    return events


def _first_qna_sequence(
    tokens,
    start_line: int,
    end_line: int,
    env,
    initial_parser: _AnchorHrefParser | None = None,
    source_lines: list[str] | None = None,
) -> str | None:
    """Return qna_seq from the first visible HTTP(S) source URL in the section.

    The first complete visible HTTP(S) URL identifies the primary source;
    later URLs may be cross-references and must not redefine the section
    identity. Bare qna_seq text and query-only fragments are not source URLs.
    Adjacent visible-text events are joined only within the same HTML/Markdown
    boundary so a URL split by inline tags remains detectable. The full-document
    parse environment is reused when a comment closes and its Markdown suffix
    is reparsed, preserving reference-link definitions. Literal code/pre state
    is checked at each token, and the initial parser snapshot preserves HTML
    state opened in the H2 title.
    """
    parser = initial_parser.fork() if initial_parser is not None else _AnchorHrefParser()
    events: list[tuple[str, str]] = []
    source_cursors: dict[int, int] = {}
    previous_end_line = start_line if initial_parser is not None else None
    previous_content = ""
    for token in tokens:
        if token.map is None:
            continue
        token_start, token_end = token.map
        if token_end <= start_line or token_start >= end_line:
            continue
        if token.type in {"html_block", "inline"} and source_lines is not None:
            separator = _source_block_separator(
                source_lines, previous_end_line, previous_content, token_start, token.content, source_cursors
            )
            if separator:
                parser.feed(separator)
        if token.type == "html_block":
            events.append(("boundary", ""))
            previous_count = len(parser.events)
            parser.feed(token.content)
            events.extend(parser.events[previous_count:])
            events.append(("boundary", ""))
        elif token.type == "inline":
            events.append(("boundary", ""))
            events.extend(_advance_inline_html_state(parser, token, env))
            events.append(("boundary", ""))
        else:
            events.append(("boundary", ""))
        if token.type in {"html_block", "inline"}:
            previous_end_line = token_end
            previous_content = token.content

    previous_count = len(parser.events)
    parser.close()
    events.extend(parser.events[previous_count:])

    text_parts: list[str] = []

    def consume_visible_text() -> tuple[bool, str | None]:
        visible_text = "".join(text_parts)
        text_parts.clear()
        url_match = re.search(r"https?://[^\s<>]+", visible_text, flags=re.IGNORECASE | re.ASCII)
        if url_match is None:
            return False, None
        match = QNA_SEQUENCE.search(url_match.group(0))
        return True, match.group(1) if match else None

    for kind, value in events:
        if kind == "text":
            text_parts.append(value)
        elif kind == "boundary":
            found, sequence = consume_visible_text()
            if found:
                return sequence
        elif kind == "href":
            found, sequence = consume_visible_text()
            if found:
                return sequence
            if re.match(r"https?://", value, flags=re.IGNORECASE | re.ASCII):
                match = QNA_SEQUENCE.search(value)
                return match.group(1) if match else None
    found, sequence = consume_visible_text()
    return sequence if found else None


def qna_sequence_errors(ledger_text: str) -> list[str]:
    """Reject duplicate qna_seq values across canonical N-Q source entries.

    Section boundaries come from rendered CommonMark H2 tokens, not raw heading
    text. The first visible HTTP(S) URL in each section identifies its primary
    source; later URLs may be cross-references to related consultations. A PDF
    or other non-Q&A primary source therefore has no qna_seq identity. HTML
    state opened in a source heading is carried into that heading's body scan.
    """
    lines = _commonmark_lines(ledger_text)
    source_lines = _commonmark_lines(ledger_text, keepends=True)
    env = {}
    markdown = MarkdownIt("commonmark").enable("table")
    tokens = markdown.parse(ledger_text, env)
    h2_starts = []
    qna_headings: list[tuple[str, int, int, _AnchorHrefParser]] = []
    pending_qna_heading: tuple[str, int, int] | None = None
    comment_parser = _AnchorHrefParser()
    previous_end_line = None
    previous_content = ""
    source_cursors: dict[int, int] = {}
    for token in tokens:
        if token.type == "heading_open":
            pending_qna_heading = None
            if (
                token.tag == "h2"
                and token.map is not None
                and not comment_parser.in_comment
                and not comment_parser.in_literal
                and not comment_parser.in_non_visible
            ):
                heading_start = token.map[0]
                h2_starts.append(heading_start)
                match = QNA_HEADING.match(lines[heading_start])
                if match:
                    pending_qna_heading = (match.group(1), heading_start, token.map[1])
            continue

        if token.type == "html_block":
            if token.map is not None:
                separator = _source_block_separator(
                    source_lines, previous_end_line, previous_content, token.map[0], token.content, source_cursors
                )
                if separator:
                    comment_parser.feed(separator)
                previous_end_line = token.map[1]
                previous_content = token.content
            comment_parser.feed(token.content)
        elif token.type == "inline":
            if token.map is not None:
                separator = _source_block_separator(
                    source_lines, previous_end_line, previous_content, token.map[0], token.content, source_cursors
                )
                if separator:
                    comment_parser.feed(separator)
                previous_end_line = token.map[1]
                previous_content = token.content
            _advance_inline_html_state(comment_parser, token, env)
            if pending_qna_heading is not None:
                qna_headings.append((*pending_qna_heading, comment_parser.fork()))
                pending_qna_heading = None
        elif token.type == "heading_close":
            pending_qna_heading = None
    comment_parser.close()

    seen: dict[str, tuple[str, int]] = {}
    errors: list[str] = []
    for source_id, heading_start, body_start, initial_parser in qna_headings:
        end_line = next((start for start in h2_starts if start > heading_start), len(lines))
        sequence = _first_qna_sequence(
            tokens, body_start, end_line, env, initial_parser, source_lines
        )
        if sequence is None:
            continue
        line_number = heading_start + 1
        if sequence in seen:
            first_id, first_line = seen[sequence]
            errors.append(
                f"duplicate qna_seq {sequence} in {source_id} at line {line_number}; "
                f"first defined in {first_id} at line {first_line}"
            )
        else:
            seen[sequence] = (source_id, line_number)
    return errors


def validate_repository(root: Path) -> list[str]:
    """Validate both skills under ``root`` and return human-readable errors."""
    texts: dict[str, str] = {}
    ledgers: dict[str, dict[str, int]] = {}
    errors: list[str] = []
    for skill in SKILLS:
        ledger_path = root / "skills" / skill / "references" / "source-ledger.md"
        if not ledger_path.is_file():
            errors.append(f"{skill}: missing references/source-ledger.md")
            continue
        texts[skill] = ledger_path.read_text(encoding="utf-8")
        ledgers[skill], duplicate_errors = ledger_definitions(texts[skill])
        errors.extend(f"{skill}: {error}" for error in duplicate_errors)
        errors.extend(f"{skill}: {error}" for error in qna_sequence_errors(texts[skill]))
    for skill, ledger_text in texts.items():
        for alias, target in ALIASES.get(skill, {}).items():
            if ALIAS_DEFINITION_TEXT[(skill, target)] not in _ledger_section(ledger_text, target):
                errors.append(f"{skill}: alias {alias} lost its definition in ledger entry {target}")
    index = _Index(ledgers)
    for skill in ledgers:
        for document in sorted((root / "skills" / skill).rglob("*.md")):
            relative = document.relative_to(root)
            for line, message in check_document(document.read_text(encoding="utf-8"), skill, index):
                errors.append(f"{relative}:{line}: {message}")
    return errors


def main() -> int:
    errors = validate_repository(REPOSITORY_ROOT)
    if errors:
        print("\n".join(errors))
        return 1
    print("source traceability contract: ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
