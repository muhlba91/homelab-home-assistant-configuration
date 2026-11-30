# Agent Instructions

Home Assistant configuration of one household: `common/` and `sites/vie/` are merged and deployed by `lifecycle/`; the dashboard is generated from `sites/vie/dashboard/config.yaml` by `scripts/dashboard/`. Merging to `main` is the deploy; the pod is never touched without the owner's approval.

## Start Here

- Reading order: this file, then `README.md` (layout, lifecycle scripts, setup and commands under Development), then `DASHBOARD.md` (decision log under "Design Decisions", recipes, the render gate, deploying), `docs/sensors.md` (backend sensors) and `scripts/dashboard/js/README.md` (the embedded scripts).
- Single suites: `mise run test:python`, `mise run test:js`, `mise run test:lifecycle`, `mise run lint:markdown`.
- Skip `work/`, `tmp/`, `tmp_state/` and `build/` when reading; they are git-ignored scratch and output.

## Before Finishing

- `mise run check` passes (needs a git checkout).
- The render gate passes for every change to the dashboard, the generator, `lifecycle/` or `.ci/` (`mise exec -- .ci/render/run.sh stable`). It needs podman or docker, Chrome and network; when they are missing, report the gate as not run.
- Every test artifact, render and screenshot goes into the git-ignored `build/`.

## Rules

### Dashboard

- Change lights, shutters, plugs, devices, rooms, status rows, batteries, alerts and thresholds through `sites/vie/dashboard/config.yaml`. A smoke or leak sensor also goes into `sites/vie/configuration/automation/security/smoke.yaml` or `flood.yaml`, a battery that should alert into `sites/vie/configuration/automation/battery/low.yaml`; `TestAlarmAutomations` and `TestBatteryAutomation` cross-check them. A new kind of card is code (recipe in `DASHBOARD.md`).
- Never edit or commit `dashboard_generated/` or the generated package `packages/dashboard_backend.yaml`; never hand-write a safety sensor or safety group that the generator writes.
- Keep entity IDs out of Python and JavaScript; `test_code_has_no_entity_id_literals` scans the top-level modules, `schema/`, `rooms/` and `js/*.js`.
- Embedded scripts in `scripts/dashboard/js/`: classic scripts without module syntax, semicolons, at most 160 characters per line, no `]]]` (`scripts/dashboard/js/README.md`).
- Colors are theme tokens; no `card-mod` and no hex colors, enforced on the generated output only.
- Load no frontend component that `DASHBOARD.md` lists as forbidden.

### Lifecycle

- The startup path never fails the pod (exit 0); every error keeps the last good state and is reported (ntfy, or the log when nothing can be sent); no fallback that hides an error; a changed path outside the `NO_RESTART` list restarts.

### Commits

- Conventional Commits, lowercase imperative subject of 3 to 6 words and 100 characters at most, scopes only `ci`, `deps` and `release`, no prose body.
- The only allowed trailer is a `BREAKING CHANGE:` footer for a breaking change; no attribution trailers (`Co-Authored-By`, `Signed-off-by`, "Generated with").
- `.conform.yaml` checks the header length, the imperative mood, lowercase, the types and the scopes; the word count and the missing body are not machine checked.
- Commit and push only when asked.

### Live System

- Live-system changes (sync, reload, restart, pod delete, files on the pod) need the owner's explicit approval for that one action.
