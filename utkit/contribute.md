# Package Development Guide

This section covers the workflow for developing and publishing utkit using uv.

## Upgrade the package in a project

To pull the latest published version of utkit into a project:

```bash
uv add utkit --upgrade
```

This updates utkit to the newest available version on PyPI and syncs the lockfile.

## Bump the version

Use `uv version` to increment the package version. For a minor release (e.g. 0.3.0 → 0.4.0):

```bash
uv version --bump minor
```

Other bump options:

| Command | Example result |
|---------|----------------|
| `uv version --bump patch` | 0.4.0 → 0.4.1 |
| `uv version --bump minor` | 0.4.0 → 0.5.0 |
| `uv version --bump major` | 0.4.0 → 1.0.0 |

This updates the version field in `pyproject.toml` automatically.

## Build the package

Compile the distribution artifacts (wheel + sdist):

```bash
uv build
```

Output is placed in the `dist/` folder:

```
dist/
  utkit-0.4.0-py3-none-any.whl
  utkit-0.4.0.tar.gz
```

## Full release workflow

```bash
# 1. Bump version
uv version --bump minor

# 2. Build distribution
uv build

# 3. Publish to PyPI
uv publish --username __token__ --password <your-pypi-token>
```

## Publish to PyPI

`uv publish` uploads everything in `dist/`. Authenticate with a PyPI API token
(create one at https://pypi.org/manage/account/token/). The username is always
the literal string `__token__`, and the password is the token itself (it starts with `pypi-`):

```bash
uv publish --username __token__ --password <your-pypi-token>
```

To keep the token out of your shell history, set it as an environment variable instead:

```bash
export UV_PUBLISH_TOKEN=<your-pypi-token>
uv publish
```

> Never commit a real token to this file or anywhere else in the repository.
