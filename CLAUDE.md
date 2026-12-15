# Claude Code Pointer — lab-openthai-asr

Read before editing code:

- **Agent commands & hard constraints**: [AGENTS.md](./AGENTS.md)
- **Design tokens & UI standards**: [DESIGN.md](./DESIGN.md)
- **Specs**: [docs/](./docs/) · **Decision log**: [PLAN.md](./PLAN.md)

## Specific Instructions

- Language: the user works in Thai; reply in Thai, keep code, identifiers, and operational files in English.
- Work phase by phase as listed in `PLAN.md`; stop and ask the user immediately when information is missing (dataset ids, repo licences, API behaviour not documented) instead of guessing.
- Before finishing a task: `ruff check . ; pytest` in the touched service, run the relevant `--selftest`, and for UI changes open the page in the browser at 1440 px and 390 px (light/dark) and check the console.
- Keep `AGENTS.md` and `DESIGN.md` updated when commands, service boundaries, or tokens change; append a new Rev to `PLAN.md` for any decision change.
- No emoji in UI, `DESIGN.md`, or `docs/05-ux-ui-design.md`. No AI attribution in commits.
