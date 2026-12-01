#!/usr/bin/env python3
"""Check the memory guidance in a Copilot Studio agent's instructions.

Microsoft's Copilot Studio documentation says, in as many words, that agent
instructions cannot turn Memory on or off, change who can see memories, or change
how long memories are retained:

    "Settings stay separate: Instructions can't turn Memory on or off, change who
     can see memories, or change how long memories are retained."
    -- Guide memory with agent instructions, "Keep in mind"

Guidance that tries to do any of those three things reads like a control and is
not one. That is the one hard rule this script enforces. Everything else it
reports is a checklist drawn from the same page's five areas of effective
guidance, plus the "keep memory guidance together" bullet.

What this is NOT: it does not talk to Copilot Studio, Dataverse, Microsoft Graph
or any tenant, and it cannot tell you what an agent will actually remember.
Memory involves the model's judgment. This reads a text file.

    python memcheck.py samples/store-operations.md
    python memcheck.py path/to/instructions.md --json

Exit codes:
    0  OK            guidance found, specific, claims no control it does not have
    2  ABSENT        no memory guidance found at all
    3  GENERIC       guidance found, but it names nothing specific
    4  FALSE_CONTROL guidance claims retention, visibility or on/off control
    1  ERROR         bad arguments, unreadable file

When more than one condition applies the script reports all of them and exits on
the most severe, in the order above. A pipeline that gates on this should treat
4 as a stop and 2 or 3 as a warning, because 4 is traceable to one documented
sentence while 2 and 3 are judgment calls made by a regex.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import sys

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_ABSENT = 2
EXIT_GENERIC = 3
EXIT_FALSE_CONTROL = 4

# ---------------------------------------------------------------------------
# Finding the guidance block
# ---------------------------------------------------------------------------

# A heading whose text begins with "Memory": "## Memory", "**Memory**",
# "Memory:", "### Memory guidance". Anything a maker would plausibly type when
# following the docs' advice to keep memory guidance in one place.
HEADING = re.compile(
    r"^[ \t]{0,3}(?:(#{1,6})[ \t]*|\*\*|__)?memory\b[^\n]*$",
    re.I | re.M,
)
ANY_HEADING = re.compile(r"^[ \t]{0,3}(#{1,6})[ \t]+\S", re.M)

# Lines that look like memory guidance even without a heading over them.
LOOSE = re.compile(r"\b(remember|memor(?:y|ies)|forget)\b", re.I)


def find_block(text: str) -> tuple[str, bool]:
    """Return (guidance_text, was_under_its_own_heading).

    The docs ask makers to "keep memory guidance together ... under a 'Memory'
    heading". When there is such a heading we take that section. When there is
    not, we fall back to the individual lines that mention remembering, and the
    caller reports that the guidance is scattered.
    """
    m = HEADING.search(text)
    if m:
        level = len(m.group(1) or "") or 99
        start = m.end()
        rest = text[start:]
        end = len(rest)
        for h in ANY_HEADING.finditer(rest):
            if len(h.group(1)) <= level:
                end = h.start()
                break
        block = rest[:end].strip()
        if block:
            return block, True

    loose = [ln.strip() for ln in text.splitlines() if LOOSE.search(ln)]
    return "\n".join(loose).strip(), False


# ---------------------------------------------------------------------------
# Rule 1 (hard): claims a control that instructions do not have
# ---------------------------------------------------------------------------

DURATION = r"(?:\d+\s*(?:day|week|month|year)s?|indefinitely|permanently|forever|in perpetuity)"

FALSE_CONTROL_RULES = [
    (
        "retention",
        "Instructions cannot change how long memories are retained. Retention is "
        "28 days of inactivity and cannot be extended.",
        re.compile(
            r"\bretention\b|\bretain(?:ed|s)?\b"
            r"|(?:expire|purge|delete|remove|discard|drop|erase)[^.\n]{0,60}" + DURATION +
            r"|" + DURATION + r"[^.\n]{0,60}(?:expire|purge|delete|remove|discard|drop|erase)",
            re.I,
        ),
    ),
    (
        "visibility",
        "Instructions cannot change who can see memories. Personal memories are "
        "visible only to that user; agents with their own account use shared memory.",
        re.compile(
            r"\bvisible\s+(?:only\s+)?to\b"
            r"|\bonly\s+(?:i|the\s+maker|makers?|admins?|administrators?)\s+can\s+(?:see|view|read)\b"
            r"|\b(?:do\s+not|don't|never)\s+(?:share|expose|reveal|show)\b[^.\n]{0,60}\bother\s+users?\b"
            r"|\bshare\b[^.\n]{0,40}\bwith\s+the\s+(?:team|group|other\s+users?)\b"
            r"|\bprivate\s+to\s+(?:the\s+)?(?:user|requester|requesting\s+user)\b",
            re.I,
        ),
    ),
    (
        "on_off",
        "Instructions cannot turn Memory on or off. That is the Memory toggle in "
        "the Build tab.",
        re.compile(
            r"\b(?:turn|switch)\s+(?:memory\s+)?(?:on|off)\b"
            r"|\b(?:disable|enable|deactivate|activate)\s+memory\b"
            r"|\bmemory\s+(?:must\s+be|should\s+be|is)\s+(?:on|off|enabled|disabled)\b",
            re.I,
        ),
    ),
]

# ---------------------------------------------------------------------------
# Rule 2 (heuristic): generic guidance
# ---------------------------------------------------------------------------

# The docs' own example of guidance that does not help:
#   Less effective: "Remember important details about the user."
#   More effective: "Remember each user's device type and office location..."
# The difference is that the second one names things. So: count the words that
# name something, and flag a block that names almost nothing.

VAGUE_WORDS = {
    "important", "relevant", "useful", "helpful", "appropriate", "necessary",
    "anything", "everything", "something", "any", "all", "key", "general",
    "pertinent", "significant", "notable", "various", "certain", "other",
}
MEMORY_WORDS = {
    "remember", "remembers", "remembering", "memory", "memories", "forget",
    "forgets", "recall", "recalls", "save", "saves", "saved", "saving",
    "store", "stores", "stored", "detail", "details", "information", "info",
    "fact", "facts", "context", "user", "users", "person", "people", "agent",
}
STOPWORDS = {
    "the", "a", "an", "and", "or", "but", "if", "then", "else", "when", "while",
    "for", "to", "of", "in", "on", "at", "by", "with", "from", "about", "into",
    "that", "this", "these", "those", "it", "its", "they", "them", "their",
    "you", "your", "yours", "i", "me", "my", "we", "our", "is", "are", "was",
    "were", "be", "been", "being", "do", "does", "did", "not", "no", "so",
    "as", "has", "have", "had", "can", "cannot", "will", "would", "should",
    "may", "might", "must", "shall", "also", "only", "just", "more", "most",
    "than", "there", "here", "what", "which", "who", "whom", "whose", "how",
    "why", "where", "each", "every", "both", "either", "neither", "one", "two",
    "up", "out", "over", "under", "again", "still", "ever", "never", "always",
    "before", "after", "during", "until", "unless", "because", "since",
}
WORD = re.compile(r"[A-Za-z][A-Za-z'/-]{2,}")

MIN_SPECIFIC_TOKENS = 4


def specific_tokens(block: str) -> list[str]:
    """Words that name something, rather than gesturing at it."""
    out = []
    for w in WORD.findall(block):
        lw = w.lower().strip("'-/")
        if lw in STOPWORDS or lw in VAGUE_WORDS or lw in MEMORY_WORDS:
            continue
        out.append(lw)
    # Distinct, because "store ... store ... store" names one thing, not three.
    return sorted(set(out))


# ---------------------------------------------------------------------------
# Rule 3 (advisory): coverage of the five areas
# ---------------------------------------------------------------------------

AREAS = [
    ("what to remember", re.compile(r"\bremember\b|\bkeep\b|\bsave\b", re.I)),
    ("when to ask, remember and confirm", re.compile(r"\bask\b|\bconfirm\b|\bcheck with\b", re.I)),
    ("when to update", re.compile(r"\bupdate\b|\bchanged?\b|\bmoved?\b|\bno longer\b|\breplace\b", re.I)),
    ("what to record for ongoing work", re.compile(r"\bnote\b|\brecord\b|\btrack\b|\beach run\b|\brun\b|\bprogress\b", re.I)),
    ("what not to remember", re.compile(r"\b(?:do not|don't|never|avoid)\b|\bonly facts\b|\bexclude\b", re.I)),
]


def main() -> int:
    ap = argparse.ArgumentParser(
        description="Check the memory guidance in a Copilot Studio agent's instructions."
    )
    ap.add_argument("instructions", help="path to an instructions file (text or markdown)")
    ap.add_argument("--json", action="store_true", dest="as_json", help="machine-readable output")
    ap.add_argument(
        "--min-specific",
        type=int,
        default=MIN_SPECIFIC_TOKENS,
        help=f"words that must name something before guidance counts as specific (default {MIN_SPECIFIC_TOKENS})",
    )
    args = ap.parse_args()

    path = pathlib.Path(args.instructions)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"ERROR: cannot read {path}: {exc}", file=sys.stderr)
        return EXIT_ERROR

    block, under_heading = find_block(text)

    findings: list[str] = []
    advisories: list[str] = []
    state = "OK"
    exit_code = EXIT_OK

    if not block:
        state = "ABSENT"
        exit_code = EXIT_ABSENT
        findings.append(
            "No memory guidance found. The agent will apply the built-in criteria only."
        )
        tokens: list[str] = []
        covered: list[str] = []
        missing = [name for name, _ in AREAS]
        hits: list[tuple[str, str, str]] = []
    else:
        if not under_heading:
            advisories.append(
                "Memory guidance is spread through the instructions rather than kept "
                "under one Memory heading."
            )

        hits = []
        for name, why, pattern in FALSE_CONTROL_RULES:
            m = pattern.search(block)
            if m:
                hits.append((name, why, m.group(0).strip()))

        tokens = specific_tokens(block)
        covered = [name for name, pattern in AREAS if pattern.search(block)]
        missing = [name for name, pattern in AREAS if not pattern.search(block)]

        if hits:
            state = "FALSE_CONTROL"
            exit_code = EXIT_FALSE_CONTROL
            for name, why, matched in hits:
                findings.append(f"Claims {name} control (matched \"{matched}\"). {why}")
        elif len(tokens) < args.min_specific:
            state = "GENERIC"
            exit_code = EXIT_GENERIC
            findings.append(
                f"Guidance names {len(tokens)} specific thing(s); "
                f"{args.min_specific} is the floor. Name the details the agent's "
                f"answers depend on."
            )

        if missing:
            advisories.append("Areas not covered: " + ", ".join(missing) + ".")

    if args.as_json:
        print(json.dumps(
            {
                "file": str(path),
                "state": state,
                "exit_code": exit_code,
                "under_memory_heading": under_heading,
                "guidance_words": len(block.split()) if block else 0,
                "specific_tokens": tokens,
                "areas_covered": covered,
                "areas_missing": missing,
                "false_control": [{"kind": k, "matched": m} for k, _, m in hits],
                "findings": findings,
                "advisories": advisories,
            },
            indent=2,
        ))
        return exit_code

    print(f"Instructions file     : {path}")
    print(f"State                 : {state}")
    if block:
        print(f"Guidance              : {len(block.split())} words, "
              f"{'under a Memory heading' if under_heading else 'not under a Memory heading'}")
        print(f"Names specifically    : {len(tokens)} thing(s)"
              + (f" ({', '.join(tokens[:8])}{', ...' if len(tokens) > 8 else ''})" if tokens else ""))
        print(f"Areas covered         : {len(covered)} of {len(AREAS)}"
              + (f" ({'; '.join(covered)})" if covered else ""))
    if findings:
        print("Findings              :")
        for f in findings:
            print(f"  - {f}")
    if advisories:
        print("Advisory              :")
        for a in advisories:
            print(f"  - {a}")
    if state == "OK":
        print("Verdict               : nothing here claims a control it does not have.")
    print(f"Exit                  : {exit_code}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
