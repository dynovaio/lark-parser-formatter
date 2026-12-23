# AGENTS.md - Lark Parser Formatter

## Project Overview

**Lark Parser Formatter** is a code formatter for Lark grammar files. It is a command-line tool that can be used to format Lark grammar files in-place or to check for formatting issues.

## Workflows

### Command execution

#### Python-realted commands

To run commands the environment should be activated in the project root

```bash
source .venv/bin/activate
```

If environment is not activated, any command which requires python should be
run with `uv run`

```bash
uv run <command>
```

Available Poe tasks are listed in `pyproject.toml` as `tool.poe.tasks`. Poe
tasks have preference over raw commands.

```bash
poe <task_name>
```

For any command that is not defined in `pyproject.toml` or requires specific
options for tools, you can invoke them directly if virtual environment is
activated or with `uv run`.

#### Node-related commands

Somre utilities like `openspec` requires nodejs environment. For those commands, instead of `uv run`, use `pnpm`.

```bash
pnpm openspec <openspec_options>
```

### Git branching

When the user requests to create a new branch or for any feature implementation use git flow. Always start from `develop`.

For a new feature:

```bash
git flow feature start <feature_name>
```

When the feature is ready to be merged:

```bash
git flow feature finish <feature_name>
```

### Commit changes

Every time the prompt says `Commit changes` (or similar), you MUST review ALL changes, classify them and make a commit plan, and ask for confirmation, even if there is a single commit.

The commit plan should be presented as an implementation plan with the details for each commit following this strcutre:

```mardown
### **Commit #$number**: short description

- **Type**: type of commit according to conventional commits config
- **Scope**: scope of the commit according to conventional commits config
- **Message**: $type($scope$): short commit message
- **Description**:
    - Long commit message describing changes in a bullet list
    - ...
- **Files included**:
    - The list of files to be commited
    - ...
    - ...
```

All the commits MUST be atomic and follow conventional commits rules.

To get the files changes you should use a plain `git status` without mixing it with any other command, so you don't forget to check any file.

Keep in mind to never use the `--no-verify` flag unless explicitly allowed.

If there are any error to be fixed in order to commit, let me know and summarize the changes required or the problem to be fixed. I will use the correct instance to solve the problems and return to you so you can continue with committing changes.

The changes to be commited include new and untracked files (except those discarded by .gitignore).

If is necessary you can as for clarifications about code changes to `backend-engineer` and `frontend-engineer`.

### Commit and push constraints

- DO NOT commit changes unles it is explicitly requested.
- DO NOT push changes unles it is explicitly requested.

### Script creation for task completions

If for any reason you should need to create an script to complete any task, you
should create it under `.agents-scripts`. Never create utilitiary scripts in
`/tmp`, `docs`, `docs/arch` or project root. These directories are reserved
for documentation and architectural purposes.

## Constraints

1. Do not use `poetry`.
2. Do not use `pip`.
3. Prefer poe tasks instead of raw commands.
4. If raw comman is required use `uv run <command>`.
5. If multiple commands are executed activate environment first with `source .venv/bin/activate`.
6. Do not use `git filter-branch` under any condition, unless explicitly required.
