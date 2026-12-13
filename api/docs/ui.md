---
description: Architecture of the admin UI — a section of the everypolitician.org site under /admin, behind Google IAP, calling the API as the signed-in user — and the questions still open.
date: 2026-12-13
tags: [ui, admin, nextjs, everypolitician, auth, iap, deployment]
---

# UI

The admin UI is part of the everypolitician.org site, not a separate application. Its
public pages and its admin pages show the same persons and positions; admin adds the
queues and the controls that change them. Everything admin shows and changes goes
through `/api/1`, as a job's work does. Work on it starts once cadre is deployed.

## Rules

Where it lives

- The admin pages live in the site, `site/` in this repository, a Next.js server on
  Cloud Run behind the external load balancer. They are ordinary Next routes under
  `/admin`, with dynamic segments: `/admin/positions/12`.
- Admin reuses the public site's components where they fit, and has its own
  stylesheets under `site/styles/admin`.
- Admin pages are never cached.

Access

- On the prod site, `/admin` is covered by Google IAP and the rest of the site is not;
  the load balancer's URL map sends `/admin/*` to a backend service with IAP enabled.
  The test site is behind IAP as a whole.
- IAP is not authorization. The API's roles decide what a signed-in user may do; IAP
  only decides who reaches the admin pages at all. The user is an account with roles,
  like a job (`security.md`).
- The Next server makes every API call, never the browser: the IAP assertion reaches
  only the site backend, and the browser never holds it. The site keeps one origin,
  its CSP stays `connect-src 'self'`, and the API needs no CORS.
- Run locally, the site has no IAP in front of it. In development only, it sends the
  developer's personal secret from `CADRE_DEV_SECRET` in place of the assertion
  (`security.md`). It never sends its own job token for an admin call, which would
  make the site the author of the admin's writes.

Public pages

- The public pages move from api.opensanctions.org to this API page type by page type,
  as its coverage allows, until the site makes no calls to OpenSanctions. Admin does
  not depend on it.

Screens

- Accounts (`/admin/accounts`) is the first: admin lists accounts, creates job
  accounts, changes roles, rotates secrets and disables or enables accounts, and any
  signed-in user makes their personal secret there. Each write carries an optional
  note for its audit event.
- Regimes (`/admin/regimes/{code}`), opened from a menu in the app bar: any account
  that reads data sees a regime's issuer, source and rules, and the position types
  each rule links. It is read-only, since the regime data job writes regimes from
  `jobs/data/regimes/`.
- Positions (`/admin/positions`): any account that reads data searches and filters
  positions by type, alignment, status, territory and body, and opens one to see its
  fields, its facts with their rank, source and author, its holders and its
  records. Type "not aligned" is the alignment queue. A data editor aligns a position
  to a type, or clears it, and links it to another territory from the header; each
  is a dialog that picks from a search and writes through the position's `ep`
  record. A data editor adds a holder by picking a person, which creates a tenure
  under an `admin` key, since clients never mint `ep` keys.
- Tenures open in a dialog over the list they were listed in, a position's holders
  or a person's tenures, linked from the list's URL. It shows the picked dates and
  status, marked as picked, and the tenure's facts and records; a data editor adds,
  retires and deprecates its facts there, which is how its dates change, and
  deletes it.
- Adding facts is one form wherever it appears, rows sharing a source, rank and
  record, built for typing: Tab runs through the rows, leaving a filled last row
  adds the next, and a row without a value is not sent.
- People (`/admin/people`): any account that reads data searches persons by name,
  record key or a position they held, filters them by status and by a territory
  they held office in or below (reached from a territory's People tab), and opens one to see their status, dates, facts,
  tenures with the positions held and where, and records; admin also sees history. A
  restricted person's details are withheld from anyone but admin, who decides on
  removals. Read-only, but for the tenure dialog.
- Territories (`/admin/territories`): any account that reads data searches the
  territories and filters them by level and by parent, the territories directly
  below. A territory's page shows its fields and tabs for its facts, children,
  positions, bodies and records, each paged, and its history for admin. A data
  editor moves it below another territory, picked from a search as a position's
  territory is, and sets its code, level and status together in one dialog with a
  note for its history; cadre refuses a change that breaks the hierarchy.
- A list keeps its search, filters and page in the URL, so every view can be linked
  and the back button steps through it. A detail view's tabs are routes of their own
  under the resource's path.

Releases

- Admin ships with the site, not with the API. Like a job, it tracks the API as built,
  with no backward compatibility.

## To build

- A data editor creates persons, positions and bodies from a "New" button on their
  list. The dialog asks for a name and the one link the resource cannot be created
  without: nothing more for a person, a territory for a position or a body. Admin
  is not a reference manager; everything else is set on the page the dialog opens
  once it has created the resource.
- While the name is typed, the dialog lists the closest matches from reconcile, with
  the territory as context once one is picked, each linked to its page. Creating stays
  one click away; the list is there so that the dialog does not become the main source
  of duplicates.
- These dialogs, and adding a holder, create without a key (`identity.md`). The tenures
  admin has created under `admin` keys keep those records.

## Open

API contract

- What catches drift between cadre and the site's checked-in types
  (`npm run cadre-types`), as cadet's drift test does for jobs.

Deployment

- Whether two backend services can share the prod site's serverless NEG, one with IAP
  and one without, or admin needs a second Cloud Run service from the same image.

Scope

- Which screens follow. Candidates are the remaining writes on a position (body),
  its remaining tabs (successors, pages), a tenure's exposure and history, a
  person's similar people, and the position-page queue (`/position-pages?status=`).
- Whether territories list "all below" a parent, and positions "and below" a
  territory, which needs a recursive scope on the lists.
- Whether a fact's author shows by name, since reading accounts needs admin.
- In which order the public page types move to this API, and the coverage each needs
  first.

Creating

- Whether territories get a "New" dialog, which would ask for a parent and a level as
  well, or stay with the jobs that write them.
- Whether the dialog asks for a source for the name it writes, as the form for adding
  facts does.
