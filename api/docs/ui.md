---
description: Decisions behind the admin UI — a section of the everypolitician.org site under /admin, behind Google IAP, calling the API as the signed-in user — and the questions still open.
date: 2026-12-13
tags: [ui, admin, nextjs, everypolitician, auth, iap, deployment]
---

# UI

The admin UI is part of the everypolitician.org site, not a separate application. Its
public pages and its admin pages show the same persons and positions; admin adds the
queues and the controls that change them. Everything admin shows and changes goes
through `/api/1`, as a job's work does. How to run it is in `site/README.md`; its
screens are the routes under `site/app/(admin)/admin/`.

## Rules

Where it lives

- Admin pages are ordinary Next routes under `/admin` in `site/`. They reuse the public
  site's components where they fit, have their own stylesheets, and are never cached.
- Admin ships with the site, not with the API. Like a job, it tracks the API as built,
  with no backward compatibility.

Access

- On the prod site, the load balancer's URL map sends `/admin/*` to a second backend
  service with IAP enabled, on the same serverless NEG as the public one. The test site
  is behind IAP as a whole.
- IAP is not authorization. It decides who reaches the admin pages at all; the API's
  roles decide what a signed-in user may do (`security.md`).
- The Next server makes every API call, never the browser: the IAP assertion reaches
  only the site backend. The site keeps one origin, its CSP stays `connect-src 'self'`,
  and the API needs no CORS.
- An admin call carries the user's credential, never the site's own: a write sent as
  the site would make the site its author.

Editing

- Admin is not a reference manager. A "New" dialog asks for a name and the one link the
  resource cannot be created without, writes the name without a source, and leaves
  everything else to the page it opens.
- While the name is typed, the dialog lists what reconcile finds under it, so that the
  dialog does not become the main source of duplicates. Creating stays one click away.
- Every write carries an optional note for its audit event.
- Every view can be linked: a list keeps its search, filters and page in the URL, a
  detail view's tabs are routes, and a dialog that must be linkable, such as a tenure's,
  is held in the URL too.

Public pages

- The public pages move from api.opensanctions.org to this API page type by page type,
  as its coverage allows, until the site makes no calls to OpenSanctions. Admin does
  not depend on it.

## Open

API contract

- What catches drift between cadre and the site's checked-in types
  (`npm run cadre-types`), as cadet's drift test does for jobs.

Public pages

- Which persons the public pages show. The leaning: only those with current exposure,
  with a summary of their historical data.

Scope

- Which screens follow. Candidates are a position's successors and pages, the
  position-page queue (`/position-pages?status=`), and a tenure's exposure and history.
- Whether territories list "all below" a parent, and positions "and below" a
  territory, which needs a recursive scope on the lists.
- Whether a fact's author shows by name, since reading accounts needs admin.
- In which order the public page types move to this API, and the coverage each needs
  first.
- Whether territories get a "New" dialog, which would ask for a parent and a level as
  well, or stay with the jobs that write them.
