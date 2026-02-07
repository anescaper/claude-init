# claude-init

Auto-generate `.claude/` configuration for any project.

## Project Structure

| File | Purpose |
|------|---------|
| `init.py` | Main CLI script — detection + generation |
| `CLAUDE.md` | This file |
| `README.md` | Usage documentation |

## How It Works

1. **Detection** (`ProjectDetector`): Scans root + subdirectories for language markers (`Cargo.toml`, `package.json`, etc.), framework config files (`next.config.*`, `Anchor.toml`, etc.), and dependency lists.

2. **Generation** (`ConfigGenerator`): From detected `ProjectInfo`, generates:
   - `CLAUDE.md` — project overview with structure table and quick commands
   - `.claude/settings.json` — language-appropriate allow/deny permissions
   - `.claude/.gitignore` — excludes `settings.local.json`
   - `.claude/agents/*.md` — one dev agent per component + code-reviewer
   - `.claude/skills/*/SKILL.md` — one skill per component
   - `.claude/commands/*.md` — `/test`, `/build`, `/review`

## Supported Languages

rust, python, typescript, javascript, go, java, ruby, elixir, dart, solana

## Quick Commands

```bash
python3 init.py                     # Configure current directory
python3 init.py /path/to/project    # Configure specific project
python3 init.py --dry-run           # Preview without writing
python3 init.py --force             # Overwrite existing config
```

## Conventions

- Zero dependencies — stdlib Python 3 only
- Single-file architecture — everything in `init.py`
- All data mappings embedded in the script (no external config files)
