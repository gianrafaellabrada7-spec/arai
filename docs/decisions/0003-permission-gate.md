# 3. One permission gate, in ordinary code

Every tool call passes through `core/arai/permissions/gate.py` before it runs, whichever brain made
it. The tool decides the level, never the model:

| Level | Examples | What happens |
|---|---|---|
| Safe | Search memory, search the web | Runs, and is logged |
| Changes | Read a new folder, create a file, open a web page | Asks once, and can be allowed from then on |
| Risky | Replace a file | Asks every time |
| Blocked | Password and key files, ARAI's own data, network paths | Never runs |

**Why.** A model can be wrong, or be talked into something by a web page it reads. A rule it can't
argue with is safer than an instruction in its prompt. New tools must go through the same registry,
so later phases inherit the gate.
