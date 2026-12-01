# cs-memory-guidance-check

A lint for the Memory section of a Copilot Studio agent's instructions.

Companion to the post **Copilot Studio | Memory Went GA, and Off Does Not Mean Deleted**
on [The Workbench](https://www.theworkbench.blog).

Memory in Copilot Studio lets an agent carry what it learns into later conversations.
A maker can shape what it keeps by writing guidance into the agent's instructions.
This script reads that guidance from a local file and reports three things.

## The one hard rule

Agent instructions cannot change three things, and the Copilot Studio documentation
says so plainly under
[Keep in mind](https://learn.microsoft.com/microsoft-copilot-studio/agents-experience/memory-instructions#keep-in-mind):
instructions cannot turn Memory on or off, cannot change who can see memories, and
cannot change how long memories are kept.

Guidance that tries to do any of those three reads like a control and is not one. It
is the kind of line that ends up quoted in a privacy review as evidence of a control
that does not exist. That is what exit code 4 is for, and it is the only check here
that comes from a single documented sentence rather than from judgment.

## What it reports

| Exit | State | Meaning |
|---|---|---|
| 0 | `OK` | Guidance found, it names specific things, and it claims no control it does not have |
| 2 | `ABSENT` | No memory guidance at all, so the agent uses the built-in criteria only |
| 3 | `GENERIC` | Guidance found, but it names nothing specific |
| 4 | `FALSE_CONTROL` | Guidance claims retention, visibility, or on/off control |
| 1 | `ERROR` | Bad arguments or an unreadable file |

When more than one condition applies, all of them are reported and the exit code is
the most severe. In a pipeline, treat 4 as a stop and 2 or 3 as a warning: 4 traces
to one documented sentence, while 2 and 3 are judgment calls made by a regular
expression.

It also reports, as advice that never changes the exit code:

- Whether the guidance sits under one `Memory` heading. The docs ask makers to
  [keep it together](https://learn.microsoft.com/microsoft-copilot-studio/agents-experience/memory-instructions#write-memory-guidance).
- Which of the
  [five areas](https://learn.microsoft.com/microsoft-copilot-studio/agents-experience/memory-instructions#what-memory-guidance-can-add)
  of effective guidance the text covers: what to remember, when to ask and confirm,
  when to update, what to record for ongoing work, and what not to remember.

## What this is not

It does not talk to Copilot Studio, Dataverse, Microsoft Graph, or any tenant. It
reads a text file. It cannot tell you what an agent will actually remember, because
that is the model's judgment, and the documentation is direct about this: guidance
makes a save more likely and
[does not guarantee a result](https://learn.microsoft.com/microsoft-copilot-studio/agents-experience/memory-instructions#keep-in-mind).

Two further limits worth saying out loud:

- **It has not been run against a live agent by me.** Memory runs on the Microsoft
  Copilot harness, which bills by Copilot Credits, and I did not spend them. Every
  number below comes from running the script against the files in `samples/`.
- **The GENERIC check is a heuristic.** It counts the words in the guidance that name
  something, after removing function words, vague quantifiers like "important" and
  "relevant", and the vocabulary of memory itself ("remember", "details", "user").
  Fewer than four and the text is flagged. That is modelled on the docs' own pair of
  examples, where the difference between weak and strong guidance is whether it names
  the details. It will be wrong sometimes. Raise or lower the floor with
  `--min-specific`.

## Run it

```
python memcheck.py samples/store-operations.md
python memcheck.py path/to/your-instructions.md --json
```

Python 3.9 or later. No packages to install.

## Measured output

```
$ python memcheck.py samples/false-control.md
Instructions file     : samples/false-control.md
State                 : FALSE_CONTROL
Guidance              : 68 words, under a Memory heading
Names specifically    : 28 thing(s) (arrives, bid, buyer, closes, date, days, delete, delivery, ...)
Areas covered         : 2 of 5 (what to record for ongoing work; what not to remember)
Findings              :
  - Claims retention control (matched "Retain"). Instructions cannot change how long
    memories are retained. Retention is 28 days of inactivity and cannot be extended.
  - Claims visibility control (matched "visible only to"). Instructions cannot change
    who can see memories. Personal memories are visible only to that user; agents with
    their own account use shared memory.
Exit                  : 4
```

That sample is deliberately good guidance with two bad lines in it. It names 28
specific things and still fails, because naming things well is not the same as
staying inside what instructions can do.

## Tests

```
python tests/run_tests.py
```

Five cases, one per state plus one for guidance that is correct but scattered through
the instructions instead of kept together. Each case asserts the exit code a pipeline
would gate on and the state label a person would read, because an exit code that is
right for the wrong reason is still a bug.

Measured on a fresh clone:

```
ok    store-operations.md: exit 0, OK
ok    scattered.md: exit 0, OK
ok    no-guidance.md: exit 2, ABSENT
ok    generic.md: exit 3, GENERIC
ok    false-control.md: exit 4, FALSE_CONTROL, retention+visibility

5/5 cases passed
```

## Samples

| File | State | Why |
|---|---|---|
| `store-operations.md` | `OK` | Field service agent. Names the region, the van stock list, and the distributor, and covers all five areas |
| `scattered.md` | `OK` | Onboarding agent. Good guidance, but spread across three headings instead of one |
| `no-guidance.md` | `ABSENT` | Expense policy agent. Nothing about memory at all |
| `generic.md` | `GENERIC` | Helpdesk agent. "Remember important details about the user" |
| `false-control.md` | `FALSE_CONTROL` | Bid review agent. Sets a 90-day retention and declares who can see the notes |

The sample instructions are my own writing, shaped to the structure the docs
recommend. They are not copied from Microsoft's examples.

## Contributions

This repository is a publishing surface for a blog post, so pull requests are closed
automatically. If something here no longer matches what Copilot Studio actually does,
the comments on the post are the right place.
