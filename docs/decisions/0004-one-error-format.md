# 4. One error format, with a fixed code

Status: accepted, 2026-12-29. **Not built yet**: it will arrive with the API. Today only the names of the rules exist, in
the database.

## What forces the decision

The web, the simulator and any other program must know which rule was broken without reading a sentence that may change.
Whoever investigates a failure must be able to find that exact request.

## Options

- **Do nothing.** Use the errors of FastAPI as they come. `detail` is
  [a text in some and a list in others](https://fastapi.tiangolo.com/tutorial/handling-errors/), and has no code of ours.
- **A format of our own.** Total freedom, and everybody has to learn it.
- **[RFC 9457](https://www.rfc-editor.org/rfc/rfc9457.html)**, a public standard for errors in HTTP APIs. It allows
  adding fields.

## Decision

Every error will use RFC 9457 and will be created in one place. `type` is a standard field; the other three are ours:

| Field | What it will say |
|---|---|
| `type` | A link to the explanation of that error in `docs/errors.md`. The standard identifies the error by this field |
| `code` | One name of a closed list. For a rule of the database, the name of its constraint, such as `vehicle_open_defects` |
| `request_id` | The identifier of the request, also written in the log |
| `errors` | Each field that was filled in wrongly |

The same list will produce `docs/errors.md` and the contract of the API. `check` will fail if a rule of the database has
no error, if an error is not documented or if an answer has another shape. An unexpected failure will show nothing
internal.

## What we lose

- `type` and `code` say almost the same: each `code` needs its own `type`, and they must not disagree.
- The name of a constraint becomes public: renaming it breaks the programs that use it.
- A conflict between two transactions is rejected without the name of a rule: it needs a code of our own.
- The errors that FastAPI creates by itself have to be converted too.

## How to undo it

Before other programs use the API, change the one place that creates the errors. After that it breaks the contract: both
formats would have to live together for a time.

## What would change it

- Programs that read the text of `detail` to decide what to do: the codes would not be enough.
- A customer whose systems require another format.
