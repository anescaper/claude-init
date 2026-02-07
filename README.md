# claude-init

Auto-generate `.claude/` configuration for any project. Scans your codebase, detects languages and frameworks, and generates a complete Claude Code setup — agents, skills, commands, permissions, and project docs.

## Quick Start

```bash
git clone https://github.com/anescaper/claude-init.git
cd your-project
python3 /path/to/claude-init/init.py
```

Or point at a project:

```bash
python3 init.py /path/to/your-project
```

## What It Generates

```
your-project/
├── CLAUDE.md                          # Project overview + commands
└── .claude/
    ├── settings.json                  # Language-appropriate permissions
    ├── .gitignore                     # Excludes settings.local.json
    ├── agents/
    │   ├── rust-dev.md                # One agent per detected language/framework
    │   ├── frontend-dev.md
    │   └── code-reviewer.md           # Always generated
    ├── skills/
    │   ├── root-patterns/SKILL.md     # One skill per component
    │   └── frontend-patterns/SKILL.md
    └── commands/
        ├── test.md                    # /test — run all tests
        ├── build.md                   # /build — build all components
        └── review.md                  # /review — code review
```

## Supported Languages

| Language | Markers | Frameworks |
|----------|---------|------------|
| Rust | `Cargo.toml` | axum, actix, rocket, bevy, leptos |
| Python | `requirements.txt`, `pyproject.toml` | fastapi, django, flask |
| TypeScript | `package.json` + `tsconfig.json` | next, react, vue, angular, express, fastify, svelte, astro, remix |
| JavaScript | `package.json` | next, react, vue, angular, express, fastify, svelte, astro, remix |
| Go | `go.mod` | — |
| Solana | `Anchor.toml` | anchor |
| Java | `pom.xml`, `build.gradle` | — |
| Ruby | `Gemfile` | — |
| Elixir | `mix.exs` | — |
| Dart | `pubspec.yaml` | — |

## CLI Flags

| Flag | Description |
|------|-------------|
| `--dry-run` | Preview what would be generated without writing files |
| `--force` | Overwrite existing `.claude/` configuration |

## Examples

### Preview configuration for a Rust + TypeScript monorepo

```bash
python3 init.py /path/to/my-monorepo --dry-run
```

Output:
```
Scanning /path/to/my-monorepo ...
Detected: rust, typescript
Frameworks: axum, react
Components: 3
  - .: rust [axum] (42 source files)
  - frontend: typescript [react] (28 source files)
  - shared: typescript (5 source files)

Dry run — files that would be generated:
  [dry-run] Would create: CLAUDE.md
  [dry-run] Would create: .claude/settings.json
  [dry-run] Would create: .claude/.gitignore
  [dry-run] Would create: .claude/agents/api-dev.md
  [dry-run] Would create: .claude/agents/frontend-dev.md
  [dry-run] Would create: .claude/agents/ts-dev.md
  [dry-run] Would create: .claude/agents/code-reviewer.md
  [dry-run] Would create: .claude/skills/.-patterns/SKILL.md
  [dry-run] Would create: .claude/skills/frontend-patterns/SKILL.md
  [dry-run] Would create: .claude/skills/shared-patterns/SKILL.md
  [dry-run] Would create: .claude/commands/test.md
  [dry-run] Would create: .claude/commands/build.md
  [dry-run] Would create: .claude/commands/review.md

Would create 13 files.
```

### Generate configuration for the current project

```bash
python3 init.py --force
```

## Requirements

- Python 3.10+
- No external dependencies

## License

MIT
