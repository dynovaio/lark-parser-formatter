# How to contribute to this project

> If you are interested in contributing to the development and maintenance of
> this package, it is recommended that you use
> [uv](https://docs.astral.sh/uv/)
> for dependency management and Python version management, along with
> [poethepoet](https://poethepoet.natn.io/)
> as the task runner.

## 🌍 Environment

Clone the project

```bash
git clone https://gitlab.com/softbutterfly/open-source/lark-parser-formatter.git
cd lark-parser-formatter
```

Install the dependencies

```bash
uv sync --all-groups
```

## 🧪 Testing and coverage

You can run the tests with poe:

```bash
uv run poe test
```

In case you want to run the tests in all versions you can use [`tox`](https://tox.readthedocs.io/en/latest/) natively via our configured poe tasks:

```bash
uv run poe test:tox
```

Additional code quality and documentation checks are available via poe:

```bash
uv run poe lint
uv run poe lint:format
uv run poe lint:types
uv run poe lint:docs
```

## 🚀 Do you want to send a PR?

Before making your first commit and submitting your merge/pull request, run

```bash
uv run pre-commit install --hook-type pre-commit --hook-type commit-msg
```

Create your feature branch from `develop` following git-flow and write your commits following the Conventional Commits specification.

## 🤝 Code of Conduct

> Please note that this project is published with a [Code of Conduct](./CODE_OF_CONDUCT.md) for
> collaborators. By participating in this project, you agree to abide by its
> terms.
