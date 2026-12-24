# Authany Server

Authany is a self-hosted identity platform: one deployment, unlimited projects, each project with its own fully isolated user pool, login pages, branding and domain. Think of it as running your own Auth0 for every product, internal tool and customer you have, without per-project deployments and without a vendor's name anywhere your users can see it.

This repository is the server: the Go services, the hosted login/signup UI, the admin console and the platform admin API. Deployment, brand assets, translations and build scripts live in a separate private repository.

## What it does

**Projects as tenants.** Every project is a separate tenant with its own users, credentials, sessions, settings and admins. A person who signs up for one project does not exist in another. Project admins only see their own projects; platform admins see everything.

**Domains.** Each project gets `{project}.authanyid.com` and can bring its own domain (TLS is issued on demand). The platform itself runs on `id.authany.com` (platform login) and `manage.authany.com` (admin console).

**Login methods.** Email or phone with password; passwordless one-time codes over email, SMS and WhatsApp; passkeys (WebAuthn); social and enterprise login through Google, Apple, Facebook, GitHub, LinkedIn, Microsoft Entra ID, Azure AD B2C, ADFS and WeChat; LDAP directories. Multi-factor with TOTP, OTP and recovery codes.

**Protocols.** OpenID Connect and OAuth 2.0 for applications (web, SPA, mobile, machine-to-machine), SAML 2.0 identity provider for enterprise apps, a session resolver for reverse-proxy setups, and a GraphQL Admin API per project.

**Security.** Bot protection (Cloudflare Turnstile, reCAPTCHA), rate limits and account lockout, session management across devices, audit log, roles and groups, hooks that can block or observe events (webhooks and TypeScript hooks).

**Customisation.** Per-project branding of the hosted pages (logo, colours, CSS, templates), email and SMS templates, 23 end-user languages, custom UI via the authentication-flow API. The admin console itself is available in English and Simplified Chinese with an in-app switcher.

## Architecture

| Component | Role |
|---|---|
| `cmd/authgear`, `pkg/lib`, `pkg/auth` | Core identity server: authentication flows, OAuth/OIDC/SAML, sessions, hooks, the hosted UI |
| `cmd/portal`, `pkg/portal`, `portal/` | Admin console backend (GraphQL) and the React frontend project admins use |
| `pkg/siteadmin` | Platform-wide admin API: every project, every collaborator, usage |
| `authui/` | Frontend assets for the hosted login and account pages |
| `resources/` | Built-in templates, translations and static assets, overridable per deployment and per project |

Runtime dependencies: PostgreSQL (app, audit and search databases), Redis, S3-compatible object storage. Project configuration is stored in the database and hot-reloaded. Services run as containers behind Caddy with wildcard and on-demand certificates.

Local development, tests and conventions are documented in [`CONTRIBUTING.md`](../CONTRIBUTING.md) and [`AGENTS.md`](../AGENTS.md).

## Branches and releases

- `main` is what production runs: the current base release plus Authany commits on top. Authany commits follow [Conventional Commits](https://www.conventionalcommits.org/), `type(scope): subject (Authany)`: the scope is `server`, `portal`, `authui` or `ci`, the common types are `feat`, `fix`, `docs`, `test`, `refactor`, `chore` and `ci`, the subject starts lower case, is imperative and carries no full stop, and every commit has a body saying what changed and why. This convention overrides the commit style of the upstream [`AGENTS.md`](../AGENTS.md).
- Base release tags (`YYYY-MM-DD.N`) are mirrored in this repository. Currently based on `2026-09-23.0`, which is also the first half of the release tags below.
- Authany changes so far (`git log --oneline <base tag>..main` is the authoritative list; the highlights; the four subjects below were pushed before the convention above and are kept as written):
  - `[Portal] Add locale selection and language switcher (Authany)` — the admin console picks its locale from `localStorage` / browser language and offers a Language submenu; the translations (en de-brand overrides and zh-CN) are built into the portal image as `resources/portal/translations.json`.
  - `[Portal] Strip residual upstream vendor links (Authany)` — external links to the base project's website, docs, community and mailboxes render as plain text; header contact/docs links, the Get Started contact and resource columns, the Billing nav entry and the Starter Kit section are removed.
  - `[CI] Replace the upstream CI with an Authany portal check (Authany)` — the workflow below.
  - `[Server] De-brand the collaborator invitation subject (Authany)` — the collaborator invitation email subject says "in Authany". The email body is overridden at deployment level (`PORTAL_CUSTOM_RESOURCE_DIRECTORY/templates/en/messages/`); the subject is hard-coded, so this change only reaches production once the portal image is built from this repository.
  - `feat(server): add seven native SMS providers (Authany)` — aliyun, aliyun_mas, tencent, yunpian, smsbao, gatewayapi and smsaero each get secret configuration, a sending client, resolver wiring, admin console backend support and a provider form.

`main` tracks upstream `main` daily. The merge runs on the operator's machine from the private deployment repository (its `upstream/upstream-sync.sh`, run by a desktop routine every morning against a checkout of this repository); this repository holds product code only. Each run does one thing: a new base release tag not yet in `main` is merged first (worktree `.upgrade/<tag>`, branch `upgrade/<tag>`, PR "Take base release <tag>"); otherwise upstream `main` is merged (worktree `.upgrade/main-<date>`, branch `sync/<date>`, PR "Sync upstream main <date>"). Conflicts confined to generated files (`wire_gen.go`, GraphQL schema and codegen output) are regenerated; the merged tree is verified the way CI does it (go build, gofmt, the CI test subset, portal typecheck); the PR body is an impact report. Any other conflict is left in place in the worktree for a person; the PR then carries the resolution notes and is marked as hand-resolved. One PR is open at a time.

`upstream/upstream-finish.sh` (same routine, same morning) merges the PR **with a merge commit** once *Authany - Server*, *Authany - Portal* and *Authany - Vendor names* are green — a hand-resolved PR, or one that adds pages, routes or images, only after a person approved it (label `approved`, or `APPROVED=1`) — and then cuts a release for every upstream base tag reachable from `main` that has none yet: it pushes `<tag>-authany.1` (which publishes the images) and creates a GitHub Release with upstream's notes, the impact report and the list of upstream commits after the tag that `main` already contains. Because `main` follows upstream `main` daily and upstream tags a commit about a day after it lands, a release is the tag plus up to a day of later upstream commits; the Release lists them. *Squash and merge* or *Rebase and merge* would flatten the upstream history, after which the next merge conflicts on everything; do not use them from the GitHub UI either.

By hand, from the deployment repository, the same thing is:

```bash
upstream/upstream-sync.sh                         # new base release → upgrade/<tag> + PR; else upstream main → sync/<date> + PR
upstream/wt.sh <name> git status                  # if it stopped on conflicts: resolve, `wt.sh <name> git add`, then
upstream/upstream-sync.sh --resume <name> --notes notes.md
upstream/upstream-finish.sh                       # checks green: merge commit; upstream tag in main: <tag>-authany.<M> + Release
```

**The base release tag must reach `origin`** (`upstream-sync.sh` pushes it; by hand, `git push origin refs/tags/<tag>`). The release tag names the base release it is built on, and the image build cross-checks that name against `git describe`, which only sees base release tags that reached `origin`. Forget it and the next release fails its cross-check instead of publishing images labelled with the wrong base release — that failure is the point.

Releases are versioned `<upstream base release>-authany.<M>`, for example `2026-09-09.0-authany.1`. The first half is literally the upstream base release tag the images are built from, not the Authany release date; `M` counts Authany releases on that base. Which half moves:

| Change | Tag |
|---|---|
| Another release on the same base release: Authany feature, bug fix, configuration or wording change | Same first half, `M` + 1 |
| Merging a new upstream base release | First half becomes the new base release tag, `M` back to 1 |

The tag carries no compatibility semantics: a deployment-incompatible change (an environment variable renamed, the compose structure changed, a manual migration needed) is called out in the release notes, not in the version.

Releasing, once `main` holds what production should run (`upstream-finish.sh` does this for an upgrade PR; for an Authany-only change on the same base it is done by hand):

```bash
git push origin main                            # never --tags, see below
git tag -a 2026-09-09.0-authany.1               # <upstream base release>-authany.<M>
git push origin 2026-09-09.0-authany.1          # this is what triggers the image build
# wait for "Authany - Images" to finish, then, in the deployment repository, rehearse on a restored backup
# (deploy/scripts/rehearse-upgrade.sh) and only then:
deploy/scripts/upgrade.sh 2026-09-09.0-authany.1
```

Pushing the tag makes [`authany-images.yaml`](workflows/authany-images.yaml) build both images for amd64 and arm64 and publish them to `ghcr.io/authany/authany-server` and `ghcr.io/authany/authany-portal`; `upgrade.sh` fills `AUTHGEAR_TAG` with the same tag. Both images come from one commit, so they are consistent by construction.

- Each image gets exactly two Docker tags: the release tag and `git-<12 hex>`. Nothing floating (`latest`, a bare base release) is published, so a deployment can never quietly move to a different build.
- The base release is both the first half of the tag and the `com.authany.base-release` label on the image, next to the usual `org.opencontainers.image.version`, `.revision` and `.source`; `docker buildx imagetools inspect --format '{{json .Image}}' <image>:<tag>` shows them. The workflow takes the label from the tag name and cross-checks it against `git describe`, so a tag naming a base release the git history does not show fails the run.
- Push the release tag explicitly. Releasing does not use `git push origin main --tags`: that pushes the ~1200 mirrored upstream tags (`YYYY-MM-DD.N`, `staging-*`) along with it, which is wanted exactly once, when taking a base release above, and not on every release.
- Only the `-authany.<M>` suffixed pattern triggers the workflow, which is what keeps those mirrored upstream tags from building the upstream tree under an Authany image name, and the workflow re-checks the tag name, so a near miss such as `2026-09-09-authany.1` or `2026-09-09.0-authany` fails the run instead of publishing under an odd Docker tag.
- If the `ubuntu-24.04-arm` runner is unavailable for this repository, run the workflow from `workflow_dispatch` with `amd64_only` (and `push_image` off for a build-only smoke test); that still publishes a manifest, from the amd64 build alone.
- Both packages are public, so the production host pulls them without logging in to `ghcr.io`.

## CI

Four workflows run here; everything else is disabled.

| Workflow | Runs on | Duration |
|---|---|---|
| [`authany-portal.yaml`](workflows/authany-portal.yaml) | pushes to `main` and pull requests touching `portal/`, plus `workflow_dispatch` | typecheck, eslint, stylelint, prettier, tests and a build of `portal/`; ~10 minutes |
| [`authany-server.yaml`](workflows/authany-server.yaml) | pushes to `main` and pull requests touching `pkg/**`, `cmd/**`, `go.mod` or `go.sum`, plus `workflow_dispatch` | `go build ./cmd/... ./pkg/...`, the config, SMS, messaging and portal tests, and `gofmt -l pkg cmd`; ~10-15 minutes |
| [`authany-vendor-names.yaml`](workflows/authany-vendor-names.yaml) | pushes to `main` and every pull request, plus `workflow_dispatch` | no vendor name a customer could see beyond the baseline (see below); under a minute |
| [`authany-images.yaml`](workflows/authany-images.yaml) | `<base release>-authany.<M>` tag pushes and `workflow_dispatch` only | two images times two architectures plus two manifests; ~9 minutes of wall clock measured, ~30 billed minutes (arm64 runners bill at a higher rate) |

Nothing builds an image on an ordinary push: the Free plan's 2000 minutes a month go a long way with two cheap checks per change, and not far at all if every push builds four images.

`authany-server.yaml` is deliberately narrower than upstream's `authgear-test` job: no `make lint`, no full `make test`, no e2e. Those are too slow on a 2 vCPU runner and a few packages fail in this tree for environmental reasons. Run the full set locally before pushing: `make lint && make test`, and `npm run typecheck && npm run eslint && npm run prettier` in `portal/`.

### Vendor names

A customer must not see the upstream vendor's name. `scripts/authany/vendor_names.py` scans the whole tree (string literals and JSX text, the console strings as the portal shows them, built-in templates, translations, configuration and static file names) for `authgear`, `oursky`, `skygear` and the `ag_` / `ag.` prefix. Comments, imports, code identifiers, tests, docs and generated files do not count.

`scripts/authany/vendor-names.baseline` lists what may stay: protocol identifiers (headers, claims, cookie names, package names), and single lines, grouped by why. Its `TO FIX` groups are debt that is visible today. When the check fails, de-brand the new mention; add it to the baseline only if a customer cannot see it. Locally:

```bash
python3 scripts/authany/vendor_names.py check
```

`main` has no branch protection, so a red pull request can still be merged by hand; `upstream-finish.sh` does not merge or release it. For an urgent upstream update, a person can label that sync pull request `vendor-names-ok`: it is then merged and released although the check is red. The names are then on `main`, so later pull requests stay red until they are removed or listed.

The upstream workflows (`ci-branches.yaml`, `ci-prs.yaml`, `ci-tags.yaml`, `custom-build.yaml`, `mirror.yaml`, `oursky.yaml`, `periodic-check-*.yaml`, `chromatic.yaml`, `authgear-once.yaml`) are kept in the tree untouched so base-release merges never conflict on them, but they are **disabled in the repository's Actions settings**: they are wired for the upstream project: they push images to `quay.io/theauthgear` under upstream's credentials, and their release paths are gated on `github.repository == 'authgear/authgear-server'`, so here they would either fail or do nothing useful. Their build jobs run on ordinary `ubuntu-24.04` runners, so runner size is not the reason. To turn one back on:

```bash
gh workflow enable "CI - Branches" --repo authany/authany-server
```

If a base release adds a new workflow file, disable it the same way (`gh workflow disable <name>`) after the merge.

## License

Apache License 2.0, unchanged from upstream: see [`LICENSE.txt`](../LICENSE.txt).

Authany Server is a modified version of the [Authgear server](https://github.com/authgear/authgear-server), copyright Oursky Limited, used under the Apache License 2.0. Upstream ships no `NOTICE` file, so there is none to reproduce here. Every file Authany has changed or added is listed under "Branches and releases" above and carries a commit whose subject ends with `(Authany)`; upstream's own [`README.md`](../README.md) and [`CONTRIBUTING.md`](../CONTRIBUTING.md) are kept for reference, each with a notice at the top marking it as upstream's and otherwise unchanged.

"Authgear" is a trademark of Oursky Limited. It is used here only to describe where this software comes from. Authany is not affiliated with or endorsed by Oursky.
