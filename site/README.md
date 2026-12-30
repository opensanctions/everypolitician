# site

The everypolitician.org website: a Next.js app with the public pages and the admin
pages under `/admin`. For the project itself, see the [repository README](../README.md).

The public pages read from the OpenSanctions API. The admin pages read and write
through cadre, the EveryPolitician API, as the signed-in user: in deployment, Google
IAP covers `/admin` and the site forwards each request's IAP assertion to cadre, whose
roles decide what the user may do. The decisions behind the admin are in
`../api/docs/ui.md`.

## Development

Node.js and npm, then:

```bash
cp .env.example .env
npm install
npm run dev
```

Settings come from the environment:

- `NEXT_PUBLIC_API_URL`: the OpenSanctions API the public pages read from.
- `API_TOKEN`: the API key sent with every request to it.
- `CADRE_API_URL`: the cadre to call, in place of `https://api.everypolitician.org`.
  Point it at a local cadre (see [`../api/README.md`](../api/README.md)) to work on
  the admin.
- `CADRE_DEV_SECRET`: your personal cadre secret. Under `next dev` there is no IAP, so
  admin sends it in place of the assertion. Make one with `cadre account rotate <id>`
  or at `/me/_rotate`.
- `CADRE_SITE_SECRET`: a job account's secret with data-viewer, for the reference lists
  that are the same for every user and kept across requests. Under `next dev`,
  `CADRE_DEV_SECRET` stands in when it is empty.

`npm run cadre-types` regenerates cadre's types in `lib/cadre/openapi.ts` from the
API's OpenAPI document; it needs `../api/.venv`.

## Checks

```bash
npm run lint
npm run check-styles
npm run test:run
```

`npm test` runs the tests in watch mode. `npm install` also installs a pre-commit hook
that runs lint-staged and `tsc --noEmit`.

## Building

`make docker-build` builds the production image, passing `API_TOKEN` from the
environment as a build secret, since pages are pre-rendered at build time. CI builds and
pushes the image from `.github/workflows/build-site.yml`.

`npm run build-world-map` regenerates the world map in `public/data/` from Natural
Earth.
