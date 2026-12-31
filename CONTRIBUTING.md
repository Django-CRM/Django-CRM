# Contributing to BottleCRM

Thank you for helping improve BottleCRM. Contributions of all sizes are welcome: bug fixes, features, tests, documentation, and accessibility improvements. You do not need to know the whole project, and a first open-source pull request is as welcome as a hundredth.

**The short version:** pick an issue, claim it, wait until it is assigned to you, then open a pull request.

## Claim an Issue Before You Start

Two people working on the same thing means one of them worked for nothing. Please claim first, every time, even for a small fix.

1. **Pick one.** [Starter issues nobody has taken](https://github.com/django-crm/Django-CRM/issues?q=is%3Aopen+label%3A%22good+first+issue%22+no%3Aassignee) are small and say which files to look at and when the work is done.
2. **Check that it is free.** If somebody is listed under *Assignees*, or a pull request is already linked, choose another.
3. **Claim it.** Comment `/assign` on the issue. If it is free, it is assigned to you within a minute.
4. **Start once your name is under *Assignees*,** not before.
5. **Open a pull request within 7 days.** A draft is fine. Need longer? Say so on the issue. After 7 quiet days we may offer it to somebody else.
6. **Changed your mind?** Comment `/unassign`. No explanation needed.

You can hold two issues at a time.

**Larger work.** `/assign` works on issues labelled `good first issue` or `help wanted`. For anything else, such as a [planned feature](https://github.com/django-crm/Django-CRM/issues?q=is%3Aopen+label%3Aroadmap), comment with how you would build it and wait for a maintainer to reply.

**Urgent issues.** Maintainers fix issues labelled `Critical` themselves, right away, so `/assign` does not work on them. You can still help: tell us how to reproduce the problem, or test the fix. If an issue you hold becomes urgent, we will say so on the issue and may finish it ourselves. Push what you have, even half done, so we can build on it and credit you.

**No issue for it yet?** [Open one](https://github.com/django-crm/Django-CRM/issues/new/choose), say you would like to work on it, and wait for a reply. A typo or a broken link needs no issue.

If two pull requests arrive for the same issue, we review the one from the person it is assigned to.

## Before You Write Code

- Read the [code of conduct](CODE_OF_CONDUCT.md). It applies everywhere the project works.
- Search the [existing issues](https://github.com/django-crm/Django-CRM/issues) before opening a new one.
- Found a vulnerability? Report it privately as [SECURITY.md](SECURITY.md) describes, not in an issue.
- Keep pull requests focused. Unrelated changes are easier to review when submitted separately.
- Keep new files under about 500 lines, split by topic. See [Code style](docs/contributing/code-style.md#file-size).
- Stuck? Ask on the issue, or in [Discussions](https://github.com/django-crm/Django-CRM/discussions/categories/q-a). Questions are welcome.

## Development Setup

Full instructions (cloning, Docker, the backend (`uv`), the frontend (`pnpm`), running the mobile app, adding dependencies, and running tests) live in the documentation site under Contributing:

- [Development setup](docs/contributing/development-setup.md). Get all three projects running locally.
- [Testing](docs/contributing/testing.md), running the suite, markers, and what CI runs.
- [Code style](docs/contributing/code-style.md), Python, frontend, and Flutter conventions, and what CI does and doesn't enforce.
- [Repository layout](docs/contributing/repo-layout.md), where each part of the codebase lives.
- [Security rules](docs/contributing/security-rules.md). The rules this codebase treats as non-negotiable.
- [Adding an org-scoped model](docs/contributing/adding-an-org-scoped-model.md). What a new multi-tenant model needs, including its RLS policy.

## Submitting a Pull Request

1. Create a branch from `master` with a descriptive name.
2. Make focused changes and include tests where appropriate.
3. Run the relevant development checks. See [Testing](docs/contributing/testing.md) and [Code style](docs/contributing/code-style.md).
4. Update documentation when behavior, setup, or public APIs change.
5. Leave the version in `backend/pyproject.toml` alone. It is raised when a release is made.
6. Push your branch and open a pull request against `master`, with `Fixes #123` in the description.

In the pull request description, explain what changed, why it changed, how it was tested, and include screenshots for visible UI changes. See [Pull requests](docs/contributing/pull-requests.md) for what CI runs and what review focuses on.

## Pull Request Checklist

- [ ] The issue is assigned to me.
- [ ] The change is focused and does not include unrelated edits.
- [ ] Relevant backend and frontend checks pass.
- [ ] Tests cover new or changed behavior where practical.
- [ ] Required migrations are included.
- [ ] Documentation is updated.
- [ ] No credentials, tokens, or private data are committed.
