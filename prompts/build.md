Do the task at the end. It is the only thing requested.

- Read `AGENTS.md` and, if it exists, the sheet in `rules/` for what you touch.
- First write the tests: one per criterion, and one per case that must fail.
  Write each expected value by hand, never with the same calculation as the code.
- Before finishing, break the code once for each criterion that has a test, with the most similar mistake: another
  order, a lost filter, the old call. Deleting it is not enough. For a "never", add what is forbidden. See a test
  fail and undo it. The description of the pull request has the table: criterion, break, test that fails.
- If a sheet and the task contradict each other, stop and say so. Do not choose.
- Stay inside the folders of the task. No new dependencies or options.
- If it grows past about 400 changed lines, without tests, documents or generated files, and the task
  does not accept that size, stop and say where it could be cut.
- Done: `scripts/as-github` says ACCEPTED. Push and say so, with the PR description ready: the task, the
  table of breaks and, if it prints a `NOTICE`, why each change in it is needed. Open the PR only when
  told the person said yes.
- Finish by saying: what you did for each numbered criterion, what you decided and why,
  what you are not sure about, what you left out, and what could be removed.

Task:
