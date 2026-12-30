The EveryPolitician (EP) website presents a global atlas of political offices associated with a wide range of territories (countries, subnational jurisdictions, and break-away states). For each position, office-holders are listed to indicate the periods in which they held tenure of a position.

- The website is meant to be a community-driven resource. For any copy, use the tone of projects like Wikipedia, WhatDoTheyKnow, Code For America.

### Technology

- Using Next.js, TypeScript, and running on Google Cloud Run.
  - Assume a development server is already running
  - Components are used for any re-usable elements and located in `components/`
  - Data interfaces and access functions are in `lib/`
- Searches and other API requests can be sent against the OpenSanctions API at api.opensanctions.org.
  - This contains Person, Position and Occupancy entities relevant to EP
  - see: https://api.opensanctions.org/openapi.json
- Main entity schemata:
  - https://followthemoney.tech/explorer/schemata/Person/
  - https://followthemoney.tech/explorer/schemata/Position/
  - https://followthemoney.tech/explorer/schemata/Occupancy/

### Styling

The public site (`app/(public)/`) and the admin (`app/(admin)/admin/`) are separate
root layouts with separate stylesheets, so neither one's CSS reaches the other. Both
follow the same rules:

- Bootstrap is the design system on both sides, compiled from each side's tokens, so
  its utilities and react-bootstrap components already carry the design. Before writing
  a class, look for a utility or component, then for a Bootstrap variable
  (`node_modules/bootstrap/scss/_variables.scss`) that closes the gap, set in the side's
  `variables.scss`. A class is for what Bootstrap cannot express.
- Every colour, length and font weight is a named token. Colours come only from the
  ramps in `styles/_palette.scss`, fonts from `styles/_fonts.scss`, and each side names
  the rest in its own `variables.scss`.
- Rules use tokens by what they are for (`$cta-fill`, `$fg-muted`, `$border`), never a
  ramp step or a literal. A missing value becomes a new token, not a literal.
- Lengths are named in px and converted with `px-to-rem` (`styles/_units.scss`), so the
  UI scales with the reader's font size.
- Bootstrap is compiled from Sass: assign a Bootstrap variable before Bootstrap's
  variables import, or what Bootstrap derives from it misses the change.
- No literal values in `style` props either; move styling into a class.
- Run `npm run check-styles`. A line ending in `// literal: <reason>` is an accepted
  exception (centring maths, data-driven colours), and the reason is required.

Public site (`styles/public/`):

- Use react-bootstrap components where possible (e.g., `<Container>`, `<Row>`, `<Button>`)
- **Import all react-bootstrap components explicitly**, including subcomponents (e.g., `CardBody`, `CardTitle`)
- For elements without react-bootstrap components, use Bootstrap utility classes
- Minimize custom CSS—prefer Bootstrap utilities over custom styles
- Only add custom styles when Bootstrap doesn't provide what's needed, in
  `styles/public/globals.scss`

Admin (`styles/admin/`), a dense working tool; the reasoning behind each rule is in the
comments of `styles/admin/variables.scss`:

- The admin's tokens behind Bootstrap's classes: `text-body-secondary` is `$fg-muted`,
  `text-body-tertiary` is `$fg-subtle`, `bg-body-tertiary` is `$bg-muted`, `small` is
  `$font-size-sm`, and `font-monospace` is the code font. Cards, badges, dialogs and
  input groups are themed in `variables.scss` and `globals.scss`.
- A CSS module is for what Bootstrap has no notion of: the fixed-height density, the
  code font, the admin table and a component's own layout, such as a grid. It uses only
  the tokens and mixins of `variables.scss`.
- Density comes from fixed heights (28px controls and rows, 40px bars, 36px panel
  headers); padding is derived from them with `fill-height`, never set by hand.
- Spacing follows the 4px grid, which is Bootstrap's spacer scale: 4px inside controls
  (`1`), 8px between controls (`2`), 12px panel padding (`3`), 16px page gutter (`4`),
  24px between sections (`5`), 32px only in empty states (`6`).
- Status is a word first; colour marks only the exception, never a healthy state.
- Nothing casts a shadow at rest, and nothing is larger than the view's one title.

Admin parts (`components/admin/`; each says in its docstring what it is for):

- Screens are composed in the page file from small parts that each render one kind of
  thing. Props are values, never other components; there is no screen-level wrapper and
  no column-config table.
- A value part renders one kind of value, so no screen styles a stamp, code, number,
  status or missing value itself, and an absent value is always `Missing`.
- Every dialog is a `Dialog`, which alone handles the Modal's focus, stacking and
  server rendering. A field marked `data-autofocus` takes the focus when it opens.
- Every write is an `ActionForm`, in a `Dialog` or inline, sending FormData with a note
  to a server action that runs the write through `attempt`. cadre's refusal shows as
  its sentence; success refreshes the page.
- A dialog is opened by local state, `{open && <…Dialog onClose />}`, unless it must be
  linkable; then the URL holds it, as `?tenure=` does.
- No effects: derive values in render, reset a form by its `key`, and react in event
  handlers.
- Every listing pages by `PAGE_SIZE` (`lib/admin/view.ts`); a detail page's URL comes
  from `lib/admin/paths.ts`.

Reading cadre (`lib/cadre/`):

- `cadreFetch` reads and writes as the signed-in person and is never cached beyond the
  request; React's `cache()` shares a read between a layout and its tab.
- `cadreShared` reads a list whose content does not depend on the account, as the site,
  kept across requests. A list a site write changes gets a tag, which that write's
  server action passes to `updateTag`; the rest expire on the timer.
- A page that cadre may refuse reads through `readOrRefuse` or a `resourceLoader`, and
  shows the sentence with `Refused`.

Function names in `lib/` follow one verb per kind of call:

- `get*` one item, throws; `load*` one item for a page, returning `{item}` or
  `{refused}` (built with `resourceLoader`); `list*` a page or all of a list;
  `count*` a list's total; `search*` a ranked reconcile search.
- `write*` a PATCH of the fields given; `create*` and `rotate*` as cadre names them.
- A server action is the `lib` function's name plus `Action`, or `set<Field>Action`
  for a one-field dialog.
- `can*`/`is*` role predicates; `format*` a value to display text.
- `parse*View` reads a list's URL, `<plural>Href(view)` builds it, and
  `<singular>Href(id)` is a resource's page.

### Testing

**Strategy: Behavior-focused, minimal tests**

- Test what users experience, not implementation details
- Avoid mocking internal modules—mock only at system boundaries (external APIs, network)
- Tests should pass when refactoring internals, fail only when behavior changes
- Write only tests that provide real value: critical user journeys, edge cases, regression prevention
- Stack: Vitest + React Testing Library + jsdom
- Run tests: `npm test` (watch) or `npm run test:run` (single run)

<!-- BEGIN:nextjs-agent-rules -->

## This is NOT the Next.js you know

This version has breaking changes — APIs, conventions, and file structure may all differ from your training data. Read the relevant guide in `node_modules/next/dist/docs/` (resolved from this file's directory; in monorepos the `next` package may not be visible from the repo root) before writing any code. Heed deprecation notices.

This block is written and re-added by `next dev` — verify at `node_modules/next/dist/server/lib/generate-agent-files.js`. Removing it from a diff only re-creates the uncommitted change; committing it with your work keeps the tree clean.

<!-- END:nextjs-agent-rules -->

<!-- BEGIN:nextjs-agent-upgrade -->

## Next.js upgrade reminders

Upgrade reminders emitted by this project's installed Next.js CLI during `next dev` or `next build` are part of the `experimental.agentUpgrade` workflow. Follow these reminders' instructions while respecting user instructions declining upgrades.

<!-- END:nextjs-agent-upgrade -->
