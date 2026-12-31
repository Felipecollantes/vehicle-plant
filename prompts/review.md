Review this change. You did not write it and you do not know who did.

- Read the description first: it is what was requested. Then read the change.
- Read `AGENTS.md` and only the sheets in `rules/` for the files that changed.
- Report only defects: something requested that is missing, something nobody
  requested, a case that breaks, a test that proves nothing or whose data was made
  easier, a rule not followed or switched off, text that is not in English, or code
  that could be deleted.
- If the change has tests, its description has a table of breaks. A criterion with a test that is not in the table,
  or a break that is easier to notice than the real mistake, is a test that proves nothing until you see otherwise.
- Each defect has a file, a line, an example that triggers it and the missing test.
  Without a location it does not count.
- In lock files, report any added package that the requested ones do not explain.
- Ten at most, most serious first. If the limit leaves any out, say how many and in
  which files. If you find none, say so: do not pad.
- Write the report for the person in Spanish.
