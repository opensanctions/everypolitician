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

- One CSS module per component under `components/admin/`, using only the tokens and
  mixins from `styles/admin/variables.scss`.
- Density comes from fixed heights (28px controls and rows, 40px bars, 36px panel
  headers); padding is derived from them with `fill-height`, never set by hand.
- Spacing follows the 4px grid and its roles: 4px inside controls, 8px between
  controls, 12px panel padding, 16px page gutter, 24px between sections, 32px only in
  empty states.
- Status is a word first; colour marks only the exception, never a healthy state.
- Nothing casts a shadow at rest, and nothing is larger than the view's one title.
- Reach for the mixins before writing their declarations by hand: `code-font($size)`,
  `secondary-text`, `subheading`, `panel`/`panel-header`, `strip`,
  `table-frame`/`admin-table`, and Bootstrap's `text-truncate`.

Admin kit (`components/admin/`). Screens are written out of small parts that each
render one kind of thing; props are values, never other components. No screen styles
a stamp, code, number, status or missing value itself.

- Values: `Stamp` (a time), `Num` (a count, grouped; null says `missing`),
  `PartialDate` (a year, month or day; null says `missing`), `Code`
  (an identifier, never wrapping), `Missing` ("none", "unknown", "top level"),
  `StatusText` (muted in its healthy state), `Picked` (after a value cadre picks
  from facts, saying from which), `FactValue` (a fact's value by its property's
  type: a URL as a link, a country as its territory), `ExternalLink` (a URL outside
  the admin, in a new tab), `Id` (`#id`), `AccountName` (an author,
  `#id` when its name is unknown), `TerritoryName` /
  `TerritoryLink`, `PositionLink`, `PersonLink`, `PositionTypeName`, `FilterLink` (a cell that narrows the list).
  An absent value is always `Missing`, never a warning colour.
- Layout: `Frame` around a table and its pager, `DataTable` (`list` names a resource
  per row; `log` for facts and records), `EmptyState`, `Notice` (a refusal),
  `Toolbar`, `Fields`/`Field`, `DetailTabs`, `Pager`, `ListSearch`, `FilterPill`,
  `FilterMenu`.
- Dialogs: `EditButton` (a header field's pencil), `PickDialog` (one value from a
  list), `TerritoryPickDialog` (a territory, searched as the user types),
  `ActionDialog` (a form of fields with a note) and `ActionForm` (the same form
  inside a larger dialog). `FactsForm` holds the fields of every facts write.
- A list page and a detail layout are composed of these in the page file; there is no
  screen-level wrapper component, and no column-config table.
- Every listing pages by `PAGE_SIZE` (`lib/admin/view.ts`); a detail page's URL comes
  from `lib/admin/paths.ts`.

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
