# React 19.3 + TypeScript 6.0 (web/)

Commands: `npm run style | types | build | tests`, all inside check.
Sources (2026-12-29): react.dev/reference/rules, react.dev/learn/you-might-not-need-an-effect,
react.dev/learn/react-compiler, react.dev/reference/react/useActionState, biomejs.dev/linter/domains.

## Before using what the project does not use yet
Your memory may be of an older version. Read first how the installed one does it. If it disagrees with this sheet or
with the code of the project, they win. A guide does not decide to add a package.
- TanStack Router: `web/node_modules/@tanstack/router-core/skills/router-core/SKILL.md`, its official guide. Its table
  says which other file to open: only the one of your task.
- React: react.dev/llms.txt lists the pages, and with `.md` at the end each one is plain text.
- TanStack Query: the same, with tanstack.com/query/latest/llms.txt.
- Tailwind 4: tailwindcss.com/docs. Playwright: playwright.dev/docs.

## Check already rejects
`useEffect`, `useMemo` and `useCallback`; hooks inside an `if`; a component defined inside
another; a function over 80 lines; `key={index}`; a direct `fetch(`; `any` and `!`; raw HTML; a clickable `div`;
`Date.now()` while rendering; a test without `expect`, with a forced click or a fixed wait; a first screen over 150 KB;
a package from an unofficial address; an ignore that is not needed;
a contract that was not regenerated; a text written between two tags instead of in `texts/`;
a class of Tailwind that does not exist or skips the names of `ui/theme.css`; a text missing in one language;
a screen that imports from another; a promise without `await`; an empty `catch`; `console`; files that import each other in a circle; a ternary inside
another; a parameter assigned again; `export default`; unused code; another format (Biome does the work of ESLint and Prettier).

## Rules
- Calculate during render what comes from other data.
  Bad: `useEffect(() => setFull(a + b), [a, b])` Good: `const full = a + b`
- `useEffect` only connects something outside React (a chart, a map) and cleans it up.
  Disable the rule on that line with a reason; only the person can accept it.
- Colours have two floors in `ui/theme.css`: the palette (`primary-700`) and what it is for (`action`).
  Screens only use the second. Red, amber and green are only for states.
- `className` is always a plain text. Write first for the smallest screen and widen with `sm:`.
- A piece goes up to `ui/` when two screens use it and it knows nothing about vehicles.
- Server data lives in React Query. Never copy it into `useState`. `api` does not throw:
  in a `queryFn`, throw its `error`, or a failure looks like empty data.
- A text for people is never in an attribute or a string of a component, like `aria-label="Close"`:
  it goes in `texts/`. No tool catches this.
- No `as` to silence a type: it hides a change of the API. No tool catches this.
- Never change props or state in place. Bad: `items.push(x)` Good: `setItems([...items, x])`
- A form uses `useActionState`: known errors are returned, not thrown, together with what
  the person wrote, because React clears the form.
- `useOptimistic` only for what can be undone. Never to release a vehicle.
- After saving, `await queryClient.invalidateQueries(...)` inside the action. Without the
  wait, the button is free again while the screen still shows the old value.
- Every screen shows loading, empty, error, no permission and old data with its time.
  Data is old when `dataUpdatedAt` says so: a request that hangs gives no error. The
  current time comes from one clock, `useSyncExternalStore` with a timer.
- One error boundary per screen, so a broken one does not take the rest with it.
- `lazy` for the chart; nothing else until the build passes the budget.
- axe leaves invisible text in `incomplete`, not in `violations`. Join both:
  `[...violations, ...incomplete.filter((rule) => rule.id === "color-contrast")]`, and expect `[]`.
- Tests look for roles and visible text, never for classes. Every slice adds one test
  with its whole journey, at 320 and 1280 px.

## Mistakes we already made
- 2026-12-27: TypeScript 7 broke the type generator → stay on 6.0.
