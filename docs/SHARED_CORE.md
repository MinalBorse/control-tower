# Guide: moving the shared files into one core library

Ten copilots each carry their own copy of `llm.py`, `middleware.py`, `security.py`, `memory.py` and `checkpoints.py`.
They are almost identical: only the import lines differ (`from sales import config` vs `from cyber import config`).

## Why it was NOT done automatically
Changing ten projects at once would break all of them at the same time, and each project must keep running on its own
(they are separate GitHub repos). A safe refactor is done one project at a time, with its tests green after every step.

## The safe way, one project at a time
1. Create a package `werknord_core/` with the five files. Replace `from <pkg> import config` with a small function
   `configure(settings)` that each project calls once at start-up with its own `config` module.
2. In ONE project (start with the smallest, the Process Suite): delete its copies, import from `werknord_core`, run its tests.
3. Only when they pass, do the next project. Commit after each one.
4. Publish `werknord_core` as its own repo and add it as a dependency (`uv add git+https://github.com/MinalBorse/werknord-core`).

## What you gain
One place to fix a bug in the input guard or the cost tracker, and one version of the security rules for all copilots.
