# Front-end (React)

The screen of the demo, built from the approved preview (UI-01). It calls only the API (`/api/...`); it never connects to Atlas.

| Address | Mode |
|---|---|
| `/?code=<customer code>` | Customer (phone, from the QR Code): pick who you are, then chat |
| `/?code=<agent code>&mode=agent` | Support agent (projector): serve a customer, full Atlas I/O, QR Code |

- Colors and fonts: `../brand/tokens.json` (single palette). Sizes and spaces: `src/theme.ts`. No value is hard-coded in a component.
- Text in PT-BR, EN and ES: `src/i18n.ts`. The answer comes in the same language (API `locale`).
- Theme Dark, Light or System; language and theme are kept in the browser.

Run locally: `make api` in one terminal, `make web` in another, then `make agent-link` and paste the address.
Checks: `make web-test`. Container: `docker compose up --build` serves the screen on http://127.0.0.1:8080.
