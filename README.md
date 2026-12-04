# Homelab: Home Assistant - Configuration

[![License](https://img.shields.io/github/license/muhlba91/homelab-home-assistant-configuration?style=for-the-badge)](LICENSE.md)
[![Verify workflow](https://img.shields.io/github/actions/workflow/status/muhlba91/homelab-home-assistant-configuration/verify.yml?style=for-the-badge)](https://github.com/muhlba91/homelab-home-assistant-configuration/actions/workflows/verify.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/muhlba91/homelab-home-assistant-configuration/badge?style=for-the-badge)](https://scorecard.dev/viewer/?uri=github.com/muhlba91/homelab-home-assistant-configuration)

This repository contains the [Home Assistant](https://www.home-assistant.io) configuration, the generated Origami dashboard and the lifecycle scripts that deploy them.

## Requirements

- [mise](https://mise.jdx.dev)

## Configuration

### Layout

- `common/configuration/`: configuration, automations and blueprints shared by every site; the entry point is `common/configuration/configuration.yaml`.
- `sites/<site>/configuration/`: the configuration of one Home Assistant instance (e.g. `sites/vie/`); a file here overrides the same path in `common/`.
- `sites/<site>/dashboard/config.yaml`: the one config of the dashboard (see [Dashboard](#dashboard)).
- `common/components/components.yaml`: the custom integrations and frontend components, downloaded at deploy time.

`lifecycle/configuration.sh` merges `common/` and the site into the Home Assistant config folder.

### Secrets Encryption

Secrets are encrypted with [sops](https://github.com/getsops/sops) and Google Cloud KMS in `sites/<site>/configuration/secrets.enc.yaml`; `lifecycle/sops.sh` decrypts them into `secrets.yaml`, which is never committed.

### Components

Every custom integration and frontend component (cards, font, diorama images) is an entry in `common/components/components.yaml` with a pinned version, a digest where the source has one and its license. `scripts/components/install.py` downloads and verifies them into versioned folders and keeps the previous version; nothing is vendored. The frontend module list and the font resource are generated from the same file.

### Dashboard

`scripts/dashboard/` generates the Home dashboard, the Tech Hub and the backend package from `sites/vie/dashboard/config.yaml` at deploy time; nothing under `dashboard_generated/` is committed. Design decisions, recipes, the render gate, deploying and rolling back are in [`DASHBOARD.md`](DASHBOARD.md), the backend sensors in [`docs/sensors.md`](docs/sensors.md).

## Lifecycle Scripts

The scripts in `lifecycle/` are idempotent and run repeatedly: at pod start (init container) and nightly from the automation `System: Sync Configuration Start`.

### Deploying in One Pass

`sync.sh` is the only entry point. It runs under one `flock` (`.sync_state/sync.lock`; a second run leaves) and has three modes:

```bash
# nightly run: deploy, set the helper, restart on a change
./lifecycle/sync.sh run
# startup run (init container): deploy only, always exits 0, no REST calls
./lifecycle/sync.sh true
# Home Assistant started: delete the restart marker
./lifecycle/sync.sh started
```

A deploy builds a staged tree, checks it and only then touches `/config`:

1. Stage in `/config/.sync_staging`: `configuration.sh` builds the merged tree with the generated packages, `prepare.sh` installs the components under a timeout, `render.sh` renders `dashboard_generated/`. A failed step notifies and leaves the live tree as it is.
1. Compare the SHA-256 manifest of the staged tree with `.sync_state/tree.manifest`. Nothing changed (tree manifest and component changes): stop, no swap.
1. Check the staged tree with `check_config.sh`, with the live entries the tree does not manage (`.storage`, `custom_components`, `www`) symlinked in. A non-zero exit or a line starting with `ERROR:` fails it and leaves the live tree as it is.
1. Swap every managed top-level entry in (the old one waits in `/config/.sync_aside`; a failed swap puts the swapped entries back), delete the files that left the manifest and save the manifest.
1. Write the marker `.sync_state/restart_needed` unless every changed path matches `NO_RESTART` in `sync.sh`: `dashboard_generated/dashboards/*`, `.gitkeep`, `*/.gitkeep` and `secrets.enc.yaml`. Every other changed path restarts Home Assistant: other generated files (themes, modules), packages, automations, `custom_components/`, `www/` and `configuration.yaml`. Tablets reload changed dashboards by themselves.

`run` then sets `input_datetime.sync_last_result` over REST for the Watchdog and, if the marker exists, posts `homeassistant.restart`, both with the Bearer token. `started` deletes the marker, so a start (restart or pod) clears it. Every failure goes through one `notify()` straight to ntfy (secret `ntfy_url`, topic `tuxnet-home`); an unreachable ntfy only logs. Output of `run` goes to `.sync_state/sync.log`.

Accepted gaps: [`DASHBOARD.md`](DASHBOARD.md#the-check).

Environment of `sync.sh`:

- `SYNC_HA_TOKEN`: the long-lived access token (optional, default: the secret `sync_ha_token`)
- `SYNC_RESTART_URL`: the restart endpoint (optional, default: `http://127.0.0.1:8123/api/services/homeassistant/restart`)
- `CONFIG_PATH`: the Home Assistant config folder (optional, default: `DATA_PATH`, else `/config`)
- `STATE_PATH`: the state folder (optional, default: `<CONFIG_PATH>/.sync_state`)
- `REPO_PATH`: the repository checkout (optional, default: the parent of `lifecycle/`)
- `SITE`: the site (optional, default: `vie`)
- `CHECK_CONFIG_COMMAND`: the check command (optional, default: `python3 -m homeassistant --script check_config`)
- `CHECK_CONFIG_TIMEOUT`: the check timeout in s (optional, default: `180`)
- `PREPARE_TIMEOUT`: the prepare timeout in s (optional, default: `300` at startup, `900` nightly)
- `NTFY_AUTH_TOKEN`: the ntfy authorization header value, from the pod environment (optional)

### Merging the Configuration

`configuration.sh` merges the common and site configuration (site over common) into an empty folder and writes the generated packages into its `packages/`. It exits `0` or `2` (a failing generator fails the step).

```bash
./lifecycle/configuration.sh <DATA_PATH> <SOURCE_PATH> <SITE> <OUT_PATH>
```

- `DATA_PATH`: the Home Assistant data folder
- `SOURCE_PATH`: the root of this repository
- `SITE`: the site folder under `sites/`
- `OUT_PATH`: the output folder; it must be empty
- `PYTHON`: the Python interpreter of the generator (optional, default: `python3`)
- `GENERATOR_TIMEOUT`: the generator timeout in s (optional, default: `120`)

### Installing Components

`prepare.sh` is a thin wrapper of `scripts/components/install.py`, which installs every component of `common/components/components.yaml` into a versioned folder, replaces it only after the download is verified and appends the changed paths to the file named by `CHANGED_FILE`. Exit codes: `0` nothing changed, `1` changes applied, `2` error.

```bash
./lifecycle/prepare.sh <DATA_PATH> [SOURCE_PATH] [STATE_PATH]
```

- `DATA_PATH`: the Home Assistant data folder
- `SOURCE_PATH`: the root of this repository (optional, default: `.`)
- `STATE_PATH`: the folder that keeps the component hashes between runs (optional, default: a new temporary folder)

### Rendering the Dashboard

`render.sh` runs the dashboard generator and replaces the content of `OUTPUT_PATH` with `dashboards`, `themes` and `modules`; `sync.sh` points it into the staged tree. It exits `0` or `2`.

```bash
./lifecycle/render.sh <DATA_PATH> [SOURCE_PATH]
```

- `DATA_PATH`: the Home Assistant data folder (`<DATA_PATH>/www` is the www root)
- `SOURCE_PATH`: the root of this repository (optional, default: `.`)
- `SITE`: the site (optional, default: `vie`)
- `PYTHON`: the Python interpreter (optional, default: `python3`)
- `OUTPUT_PATH`: the output folder (optional, default: `<DATA_PATH>/dashboard_generated`)
- `GENERATOR_TIMEOUT`: the generator timeout in s (optional, default: `120`)

### Checking the Configuration

`check_config.sh <CONFIG> [LOG]` runs Home Assistant's `check_config` on a folder and copies the output to `LOG`. It fails on the check's exit code (`124`, `137` and `143` on a timeout) and on any output line starting with `ERROR:`, which a broken automation logs with exit `0`.

### Sync Token

`run` calls the Home Assistant REST API with a long-lived access token. On a setup from scratch, create it in Home Assistant under Profile, Security and store it as `sync_ha_token` with `sops sites/vie/configuration/secrets.enc.yaml`. Rotating it needs no restart: the next run reads the new value from the live `secrets.yaml`, which the wrapper decrypts before it.

The token is not needed to boot: the startup sync and `started` never read it. Until it exists, a nightly run still deploys and only a change that needs a restart waits for you, with an ntfy notice and the Watchdog alarm.

### Cluster Wrapper

Not checked from this repository: the wrapper is `extensions/configmap-scripts.yaml` in the cluster apps repository, installed as `/scripts/sync_configuration.sh`, and it is the only caller of `sync.sh` outside Home Assistant. Reloader restarts the pod when that ConfigMap changes, so a wrapper change rolls the pod. Requirements for the wrapper:

- It stays POSIX sh (`#!/bin/sh`, `set -eu`) and has no fallback to the old steps.
- It passes `run`, `true` and `started` through (`"$@"`) and nothing else.
- It runs `apk add bash libarchive-tools git sops flock curl` only when one of them is missing, and never fails the init container because of it.
- It reads `DATA_PATH`, `STATE_PATH` and `REPO_PATH` from the container environment.
- It runs `sops.sh d` before `run` and `true`, never before `started`: `started` runs inside the 60 s `shell_command` limit and needs no secrets or extra tools. A failed `sops.sh d` is logged; `true` goes on (the pod must start), `run` exits 1.
- `run` keeps the detached start of `shell_command.sync_configuration` (`setsid`, output discarded), because a deploy outlives the 60 s limit.
- Init container `003-configuration-sync` runs the Home Assistant image (`check_config` needs `python3 -m homeassistant`) with the same `env` and `envFrom` as Home Assistant, shared through YAML anchors: `check_config` resolves `!env_var` names and `notify()` reads `NTFY_AUTH_TOKEN`. It needs memory for `check_config`; its limits live in the cluster apps repository.

An outline of the logic, not the real file:

```text
#!/bin/sh
set -eu
# not for started: apk add of missing tools (never failing), sops.sh d
exec bash "${REPO_PATH}/lifecycle/sync.sh" "$@"
```

### Encrypting Secrets

`sops.sh` encrypts or decrypts the site secret files with sops and Google Cloud KMS; it needs credentials for `sops` (e.g. `GOOGLE_APPLICATION_CREDENTIALS` or Workload Identity).

```bash
./lifecycle/sops.sh <COMMAND> [SOURCE_PATH]
```

- `COMMAND`: `d` to decrypt, `e` to encrypt
- `SOURCE_PATH`: the root of this repository (optional, default: `.`)

### Backing Up and Restoring

`backup_restore.sh` backs up `.storage/` to Scaleway Object Storage when `DATA_PATH` holds an installation (`secrets.yaml` exists); otherwise wipes `DATA_PATH` and restores `.storage/` from the bucket. A missing or empty `core.config_entries` skips the backup, so a damaged folder never replaces the one in the bucket.

A restore brings the sync token back with `.storage/` ([Sync Token](#sync-token)).

```bash
./lifecycle/backup_restore.sh <DATA_PATH>
```

- `SCW_ACCESS_KEY`: the Scaleway access key
- `SCW_SECRET_KEY`: the Scaleway secret key
- `SCW_DEFAULT_REGION`: the Scaleway region (e.g. `fr-par`)
- `S3_ASSETS_BUCKET`: the bucket name
- `S3_ASSETS_BUCKET_PATH`: the key prefix within the bucket

## Continuous Integration

- GitHub Actions:
  - [`lint.yml`](.github/workflows/lint.yml) (every push): the job Conform (commit messages, the conform action) and one matrix job per mise task: `lint:python`, `lint:notice`, `lint:yaml`, `lint:shell`, `lint:actions`, `lint:js`, `lint:markdown`, `test:python`, `test:lifecycle` and `test:js`.
  - [`verify.yml`](.github/workflows/verify.yml) (pull requests, nightly): the render gate `.ci/render/run.sh` (a pytest suite in a Home Assistant container) once per channel, `stable`, `beta` and `dev` ("Checks and the Render Gate" in [`DASHBOARD.md`](DASHBOARD.md)).
  - [`dependency_review.yml`](.github/workflows/dependency_review.yml) and [`scorecard.yml`](.github/workflows/scorecard.yml): dependency review and the OpenSSF Scorecard.
- [Renovate](https://docs.renovatebot.com) Bot: updates actions, pre-commit hooks, mise tools, Python and Node dependencies and every entry of `common/components/components.yaml` (a regex manager over the file); patch and minor updates automerge, major updates are reviewed by hand.

## Development

Tool versions (Python, Node, sops, shellcheck, ruff, actionlint, markdownlint-cli2) are managed with mise. Set up once (needs network), then run the checks:

```bash
# trust the config and install the pinned tools
mise trust && mise install
# yarn for the JavaScript tasks
corepack enable
# .venv with requirements.txt, and the Node dependencies
mise run install:python && mise run install:js
# pytest and Playwright for the render gate
mise run install:gate
# all linters and tests (about 3 minutes)
mise run check
# single suites
mise run test:python
mise run test:js
mise run test:lifecycle
mise run lint:markdown
# the render gate for one channel; arguments after it go to pytest (needs network, podman or docker and Chrome)
mise exec -- .ci/render/run.sh stable
```

- Work in a git checkout: `lint:yaml` and `lint:shell` list files with `git ls-files`.
- `mise run` runs a task's dependencies (such as `install:python`); `mise exec -- <command>` only sets up `PATH`, so install first.
- mise creates the virtualenv `.venv` and sets `PYTHONPATH` to `scripts/` for the unit tests (the generator and the gate set their own path); `requirements.txt` holds PyYAML and yamllint, `requirements-gate.txt` Playwright, pytest and pytest-playwright.
- Node is needed by the JavaScript tasks and by `mise run test:python`, which syntax-checks the generated JavaScript fields.
- The Python of `mise.toml` follows the minor of the Home Assistant image, which runs the generator in the pod (3.14): write nothing newer.
- The workflows set `MISE_TASK_RUN_AUTO_INSTALL=false` and `MISE_EXEC_AUTO_INSTALL=false`, so each job installs only the tools of its `install_args`.
- The pre-commit hooks in `.pre-commit-config.yaml` call the same tools and tasks; run them inside `mise exec` so the tools are on `PATH`.
- Without podman, Chrome or network, "Offline Partial Check" in [`DASHBOARD.md`](DASHBOARD.md) runs part of the gate.

After a Python update in `mise.toml`, recreate the virtualenv:

```bash
rm -rf .venv && mise install && mise run install:python
```
