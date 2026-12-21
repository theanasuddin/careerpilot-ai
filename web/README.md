# CareerPilot web app

Next.js 16 (App Router), React 19 and Tailwind CSS 4. The look follows
[anas-uddin.vercel.app](https://anas-uddin.vercel.app): the same near-black and off-white
fills, red accent, system font and hairline frames.

## Run it

```powershell
pnpm install
copy .env.example .env.local   # then fill in your Supabase dev project and API address
pnpm dev
```

The API has to be running too, see `../api/README.md`.

## Checks

```powershell
pnpm lint
pnpm typecheck
pnpm test
pnpm build
```

## Where things are

| Path | What lives there |
| --- | --- |
| `src/app/` | Routes. `(app)/` holds the signed-in pages, which share the sidebar layout |
| `src/proxy.ts` | Refreshes the session and keeps signed-out visitors on the sign-in page |
| `src/components/ui/` | Buttons, cards, fields, chips and other building blocks |
| `src/components/shell/` | Sidebar, mobile menu and the Ctrl+K command palette |
| `src/lib/api/` | Typed API client. `schema.d.ts` is generated, don't edit it |
| `src/app/globals.css` | Colour tokens for the dark and light themes |

## When the API changes

```powershell
cd ../api
uv run python -m careerpilot.scripts.export_openapi ../web/openapi.json
cd ../web
pnpm gen:api
```

CI fails if `openapi.json` or `schema.d.ts` is out of date.
