#!/usr/bin/env python3
"""claude-init: Auto-generate .claude/ configuration for any project.

Usage:
    python3 init.py [target_directory] [--force] [--dry-run]

Scans a project, detects languages/frameworks/structure, and generates
a complete .claude/ setup (CLAUDE.md, settings.json, agents, skills, commands).
"""

import argparse
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------------------
# Data mappings
# ---------------------------------------------------------------------------

LANG_MARKERS: dict[str, list[str]] = {
    "rust": ["Cargo.toml"],
    "python": ["requirements.txt", "pyproject.toml", "setup.py", "Pipfile"],
    "go": ["go.mod"],
    "java": ["pom.xml", "build.gradle", "build.gradle.kts"],
    "ruby": ["Gemfile"],
    "elixir": ["mix.exs"],
    "dart": ["pubspec.yaml"],
}

# If these files exist, language is typescript instead of javascript
TS_MARKERS = {"tsconfig.json", "tsconfig.base.json"}

# framework → (language, detection source)
FRAMEWORK_CONFIG_FILES: dict[str, tuple[str, str]] = {
    "next.config.js": ("nextjs", "config"),
    "next.config.mjs": ("nextjs", "config"),
    "next.config.ts": ("nextjs", "config"),
    "vite.config.js": ("vite", "config"),
    "vite.config.ts": ("vite", "config"),
    "angular.json": ("angular", "config"),
    "svelte.config.js": ("svelte", "config"),
    "astro.config.mjs": ("astro", "config"),
    "remix.config.js": ("remix", "config"),
    "Anchor.toml": ("anchor", "config"),
}

# dep name → framework
JS_FRAMEWORK_DEPS: dict[str, str] = {
    "next": "nextjs",
    "react": "react",
    "vue": "vue",
    "angular": "angular",
    "@angular/core": "angular",
    "express": "express",
    "fastify": "fastify",
    "svelte": "svelte",
    "astro": "astro",
    "@remix-run/node": "remix",
}

RUST_FRAMEWORK_DEPS: dict[str, str] = {
    "axum": "axum",
    "actix-web": "actix",
    "rocket": "rocket",
    "bevy": "bevy",
    "leptos": "leptos",
    "anchor-lang": "anchor",
}

PYTHON_FRAMEWORK_DEPS: dict[str, str] = {
    "fastapi": "fastapi",
    "django": "django",
    "flask": "flask",
}

LANG_PERMISSIONS: dict[str, dict[str, list[str]]] = {
    "rust": {
        "allow": [
            "Bash(cargo build*)",
            "Bash(cargo test*)",
            "Bash(cargo clippy*)",
            "Bash(cargo fmt*)",
            "Bash(cargo run*)",
            "Bash(cargo check*)",
        ],
        "deny": [],
    },
    "python": {
        "allow": [
            "Bash(python3*)",
            "Bash(python*)",
            "Bash(pip install*)",
            "Bash(pip3 install*)",
            "Bash(pytest*)",
        ],
        "deny": [],
    },
    "typescript": {
        "allow": [
            "Bash(npm run*)",
            "Bash(npm test*)",
            "Bash(npm install*)",
            "Bash(npx*)",
            "Bash(tsc*)",
        ],
        "deny": [],
    },
    "javascript": {
        "allow": [
            "Bash(npm run*)",
            "Bash(npm test*)",
            "Bash(npm install*)",
            "Bash(npx*)",
            "Bash(node*)",
        ],
        "deny": [],
    },
    "go": {
        "allow": [
            "Bash(go build*)",
            "Bash(go test*)",
            "Bash(go run*)",
            "Bash(go vet*)",
            "Bash(go fmt*)",
        ],
        "deny": [],
    },
    "java": {
        "allow": [
            "Bash(mvn*)",
            "Bash(gradle*)",
            "Bash(./gradlew*)",
        ],
        "deny": [],
    },
    "ruby": {
        "allow": [
            "Bash(bundle*)",
            "Bash(rails*)",
            "Bash(rake*)",
            "Bash(ruby*)",
        ],
        "deny": [],
    },
    "elixir": {
        "allow": [
            "Bash(mix*)",
            "Bash(iex*)",
            "Bash(elixir*)",
        ],
        "deny": [],
    },
    "dart": {
        "allow": [
            "Bash(dart*)",
            "Bash(flutter*)",
            "Bash(pub*)",
        ],
        "deny": [],
    },
    "solana": {
        "allow": [
            "Bash(anchor build*)",
            "Bash(anchor test*)",
            "Bash(anchor deploy --provider.cluster devnet*)",
            "Bash(solana*)",
        ],
        "deny": [
            "Bash(*mainnet*)",
            "Bash(cat *keypair*)",
            "Bash(cat *secret*)",
        ],
    },
}

LANG_COMMANDS: dict[str, dict[str, str]] = {
    "rust": {"build": "cargo build", "test": "cargo test", "lint": "cargo clippy"},
    "python": {"build": "", "test": "pytest", "lint": "ruff check ."},
    "typescript": {"build": "npm run build", "test": "npm test", "lint": "npm run lint"},
    "javascript": {"build": "npm run build", "test": "npm test", "lint": "npm run lint"},
    "go": {"build": "go build ./...", "test": "go test ./...", "lint": "go vet ./..."},
    "java": {"build": "mvn compile", "test": "mvn test", "lint": ""},
    "ruby": {"build": "", "test": "bundle exec rspec", "lint": "bundle exec rubocop"},
    "elixir": {"build": "mix compile", "test": "mix test", "lint": "mix credo"},
    "dart": {"build": "dart compile exe", "test": "dart test", "lint": "dart analyze"},
    "solana": {"build": "anchor build", "test": "anchor test", "lint": "cargo clippy"},
}

LANG_AGENT_TEMPLATES: dict[str, dict[str, str]] = {
    "rust": {
        "name": "rust-dev",
        "role": "Rust development specialist responsible for writing, testing, and maintaining Rust code.",
        "instructions": """- Follow Rust idioms: prefer `Result<T, E>` over panics, use iterators, derive traits
- Run `cargo clippy` before considering work complete
- Ensure all public items have documentation comments
- Use `thiserror` or similar for custom error types
- Prefer `&str` over `String` in function parameters where possible
- Write unit tests in the same file using `#[cfg(test)]` modules""",
    },
    "python": {
        "name": "python-dev",
        "role": "Python development specialist responsible for writing, testing, and maintaining Python code.",
        "instructions": """- Follow PEP 8 style conventions
- Use type hints for function signatures
- Prefer `pathlib.Path` over `os.path` for file operations
- Use `async/await` for I/O-bound operations when the project uses async
- Write tests using pytest with descriptive test names
- Handle exceptions specifically, never bare `except:`""",
    },
    "typescript": {
        "name": "ts-dev",
        "role": "TypeScript development specialist responsible for writing, testing, and maintaining TypeScript code.",
        "instructions": """- Use strict TypeScript — avoid `any` types
- Prefer interfaces over type aliases for object shapes
- Use `const` by default, `let` only when mutation is needed
- Prefer async/await over raw Promises
- Write tests with descriptive names
- Use proper error handling with typed errors""",
    },
    "javascript": {
        "name": "js-dev",
        "role": "JavaScript development specialist responsible for writing, testing, and maintaining JavaScript code.",
        "instructions": """- Use modern ES6+ syntax (const/let, arrow functions, destructuring)
- Prefer async/await over callbacks and raw Promises
- Use JSDoc for function documentation
- Write tests with descriptive names
- Handle errors explicitly""",
    },
    "go": {
        "name": "go-dev",
        "role": "Go development specialist responsible for writing, testing, and maintaining Go code.",
        "instructions": """- Follow Go conventions: short variable names, error checking after every call
- Run `go vet` and `go fmt` before considering work complete
- Use table-driven tests
- Return errors rather than panicking
- Use interfaces for testability and abstraction
- Keep packages focused and small""",
    },
    "java": {
        "name": "java-dev",
        "role": "Java development specialist responsible for writing, testing, and maintaining Java code.",
        "instructions": """- Follow Java naming conventions (camelCase methods, PascalCase classes)
- Use appropriate design patterns but avoid over-engineering
- Write JUnit tests for all public methods
- Use Optional instead of null where appropriate
- Prefer composition over inheritance""",
    },
    "ruby": {
        "name": "ruby-dev",
        "role": "Ruby development specialist responsible for writing, testing, and maintaining Ruby code.",
        "instructions": """- Follow Ruby style guide (snake_case methods, CamelCase classes)
- Write RSpec tests with clear context/describe blocks
- Use Ruby idioms (blocks, procs, symbols)
- Follow Rails conventions if using Rails
- Keep methods short and focused""",
    },
    "elixir": {
        "name": "elixir-dev",
        "role": "Elixir development specialist responsible for writing, testing, and maintaining Elixir code.",
        "instructions": """- Use pattern matching and guard clauses effectively
- Write ExUnit tests
- Follow OTP conventions for GenServer and Supervisor patterns
- Use pipelines (|>) for data transformations
- Document public functions with @doc and @moduledoc""",
    },
    "dart": {
        "name": "dart-dev",
        "role": "Dart/Flutter development specialist responsible for writing, testing, and maintaining Dart code.",
        "instructions": """- Follow Dart style guide (lowerCamelCase, UpperCamelCase for types)
- Use null safety features effectively
- Write widget tests for Flutter UI components
- Prefer const constructors where possible
- Use proper state management patterns""",
    },
    "solana": {
        "name": "solana-dev",
        "role": "Solana/Anchor smart contract developer responsible for writing, testing, and deploying on-chain programs.",
        "instructions": """- Follow Anchor framework conventions for account validation
- Use PDAs for deterministic account addressing
- NEVER deploy to mainnet without explicit approval
- NEVER expose private keys or keypair files
- Validate all account constraints in instruction handlers
- Write comprehensive tests using anchor test framework
- Keep instruction handlers focused and small
- Use events for off-chain indexing""",
    },
}

FRAMEWORK_AGENT_OVERRIDES: dict[str, dict[str, str]] = {
    "nextjs": {
        "name": "frontend-dev",
        "role": "Next.js frontend developer responsible for pages, components, and API routes.",
        "extra_instructions": """- Use App Router patterns (app/ directory) if Next.js 13+
- Prefer Server Components by default, use 'use client' only when needed
- Use next/image for optimized images, next/link for navigation
- Implement proper loading.tsx and error.tsx boundaries""",
    },
    "react": {
        "name": "frontend-dev",
        "role": "React frontend developer responsible for components, state management, and UI.",
        "extra_instructions": """- Use functional components with hooks
- Prefer composition over prop drilling
- Use React.memo only when profiling shows benefit
- Implement proper error boundaries""",
    },
    "vue": {
        "name": "frontend-dev",
        "role": "Vue.js frontend developer responsible for components and application state.",
        "extra_instructions": """- Use Composition API with <script setup>
- Follow Vue naming conventions (PascalCase components, kebab-case in templates)
- Use computed properties over methods for derived state""",
    },
    "angular": {
        "name": "frontend-dev",
        "role": "Angular frontend developer responsible for components, services, and modules.",
        "extra_instructions": """- Follow Angular style guide (feature modules, shared modules)
- Use OnPush change detection where possible
- Prefer reactive forms over template-driven forms
- Use proper dependency injection""",
    },
    "express": {
        "name": "api-dev",
        "role": "Express.js API developer responsible for routes, middleware, and server logic.",
        "extra_instructions": """- Use router-level middleware for route groups
- Implement proper error handling middleware
- Validate request bodies at the boundary
- Use async error wrapper for route handlers""",
    },
    "fastify": {
        "name": "api-dev",
        "role": "Fastify API developer responsible for routes, plugins, and server logic.",
        "extra_instructions": """- Use Fastify plugin system for modular route registration
- Define JSON Schema for request/response validation
- Use fastify-autoload for automatic route registration""",
    },
    "fastapi": {
        "name": "api-dev",
        "role": "FastAPI developer responsible for endpoints, schemas, and application logic.",
        "extra_instructions": """- Use Pydantic models for request/response validation
- Use dependency injection for shared resources
- Use async def for I/O-bound endpoints
- Define proper OpenAPI tags and descriptions""",
    },
    "django": {
        "name": "web-dev",
        "role": "Django developer responsible for models, views, and application logic.",
        "extra_instructions": """- Follow Django conventions (apps, models, views, urls)
- Use class-based views for CRUD, function views for custom logic
- Write migrations for all model changes
- Use Django ORM properly, avoid raw SQL""",
    },
    "flask": {
        "name": "api-dev",
        "role": "Flask developer responsible for routes, blueprints, and application logic.",
        "extra_instructions": """- Use blueprints for modular route organization
- Use Flask-SQLAlchemy for database operations
- Implement proper error handlers""",
    },
    "axum": {
        "name": "api-dev",
        "role": "Axum API developer responsible for routes, extractors, and server logic.",
        "extra_instructions": """- Use extractors for request parsing
- Implement proper tower middleware layers
- Use shared state via Extension or State
- Return proper HTTP status codes with IntoResponse""",
    },
    "actix": {
        "name": "api-dev",
        "role": "Actix-web API developer responsible for routes, middleware, and server logic.",
        "extra_instructions": """- Use extractors for typed request data
- Implement proper error handling with ResponseError
- Use App::app_data for shared state""",
    },
    "anchor": {
        "name": "solana-dev",
        "role": "Solana/Anchor smart contract developer.",
        "extra_instructions": """- Follow Anchor framework conventions
- Use #[account] for state accounts, #[derive(Accounts)] for instruction contexts
- Validate all constraints with Anchor attributes
- NEVER deploy to mainnet without explicit approval""",
    },
    "bevy": {
        "name": "game-dev",
        "role": "Bevy game engine developer responsible for ECS systems, components, and game logic.",
        "extra_instructions": """- Use ECS patterns: Components for data, Systems for logic
- Use Bevy's plugin system for modular features
- Prefer queries over direct world access
- Use Events for decoupled communication between systems""",
    },
    "leptos": {
        "name": "fullstack-dev",
        "role": "Leptos fullstack developer responsible for components, server functions, and reactive UI.",
        "extra_instructions": """- Use reactive signals for state management
- Prefer server functions for data fetching
- Use proper component composition
- Handle hydration correctly""",
    },
    "svelte": {
        "name": "frontend-dev",
        "role": "Svelte/SvelteKit frontend developer.",
        "extra_instructions": """- Use SvelteKit conventions (routes, load functions)
- Prefer $: reactive declarations
- Use Svelte stores for shared state""",
    },
    "astro": {
        "name": "frontend-dev",
        "role": "Astro frontend developer responsible for pages, components, and content.",
        "extra_instructions": """- Prefer static rendering, use client:* directives only when needed
- Use content collections for structured content
- Follow Astro island architecture""",
    },
    "remix": {
        "name": "fullstack-dev",
        "role": "Remix fullstack developer responsible for routes, loaders, and actions.",
        "extra_instructions": """- Use loader/action pattern for data flow
- Prefer server-side data loading
- Use progressive enhancement""",
    },
}

REVIEWER_CHECKLISTS: dict[str, str] = {
    "rust": """- Memory safety: no unsafe blocks unless justified
- Error handling: Result/Option used properly, no unwrap in production code
- Clippy clean: `cargo clippy` passes without warnings
- Tests: unit tests for all public functions""",
    "python": """- Type hints on all function signatures
- No bare except clauses
- Tests cover happy path and error cases
- No hardcoded secrets or credentials""",
    "typescript": """- No `any` types without justification
- Proper null/undefined handling
- Tests cover edge cases
- No console.log in production code""",
    "javascript": """- Proper error handling in async code
- No var declarations (use const/let)
- Tests cover edge cases
- No console.log in production code""",
    "go": """- Errors checked and handled
- go vet passes
- Table-driven tests
- No goroutine leaks""",
    "java": """- Null safety (Optional where appropriate)
- Proper exception handling
- JUnit tests for public methods
- No hardcoded credentials""",
    "ruby": """- RSpec tests with proper structure
- No N+1 queries
- Proper error handling
- Follows project style guide""",
    "elixir": """- Pattern matching used effectively
- ExUnit tests pass
- Proper supervision tree structure
- No anti-patterns (e.g., GenServer bottlenecks)""",
    "dart": """- Null safety utilized properly
- Widget tests for UI components
- Proper state management
- Follows Dart style guide""",
    "solana": """- Account constraints validated
- No mainnet deployment without approval
- PDA seeds are deterministic
- Rent exemption handled
- No exposed private keys""",
}

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class Component:
    """Detection result for a single directory/component."""

    path: str  # relative to project root
    language: str  # rust, python, typescript, etc.
    frameworks: list[str] = field(default_factory=list)
    entry_points: list[str] = field(default_factory=list)
    source_files: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)
    scripts: dict[str, str] = field(default_factory=dict)  # npm scripts etc.


@dataclass
class ProjectInfo:
    """Aggregated project information."""

    name: str
    root: Path
    components: list[Component] = field(default_factory=list)
    languages: set[str] = field(default_factory=set)
    frameworks: set[str] = field(default_factory=set)


# ---------------------------------------------------------------------------
# ProjectDetector
# ---------------------------------------------------------------------------


class ProjectDetector:
    """Scans a project directory and detects languages, frameworks, and structure."""

    def __init__(self, root: Path):
        self.root = root.resolve()

    def detect(self) -> ProjectInfo:
        name = self.root.name
        info = ProjectInfo(name=name, root=self.root)

        # Scan root and immediate subdirectories
        dirs_to_scan = [self.root]
        for child in sorted(self.root.iterdir()):
            if child.is_dir() and not child.name.startswith(".") and child.name not in {
                "node_modules",
                "target",
                "dist",
                "build",
                "__pycache__",
                ".git",
                "vendor",
                ".venv",
                "venv",
            }:
                dirs_to_scan.append(child)

        for d in dirs_to_scan:
            component = self._detect_component(d)
            if component:
                info.components.append(component)
                info.languages.add(component.language)
                info.frameworks.update(component.frameworks)

        return info

    def _detect_component(self, directory: Path) -> Component | None:
        """Detect language and frameworks for a single directory."""
        rel = str(directory.relative_to(self.root)) if directory != self.root else "."
        files = set()
        try:
            for f in directory.iterdir():
                if f.is_file():
                    files.add(f.name)
        except PermissionError:
            return None

        language = self._detect_language(files, directory)
        if not language:
            return None

        frameworks = self._detect_frameworks(files, directory, language)
        entry_points = self._find_entry_points(directory, language)
        source_files = self._list_source_files(directory, language)
        dependencies = self._extract_dependencies(directory, language)
        scripts = self._extract_scripts(directory, language)

        return Component(
            path=rel,
            language=language,
            frameworks=frameworks,
            entry_points=entry_points,
            source_files=source_files[:50],  # cap to avoid huge lists
            dependencies=dependencies[:50],
            scripts=scripts,
        )

    def _detect_language(self, files: set[str], directory: Path) -> str | None:
        # Check for Anchor.toml → solana (before rust)
        if "Anchor.toml" in files:
            return "solana"

        # Check standard markers
        for lang, markers in LANG_MARKERS.items():
            for marker in markers:
                if marker in files:
                    return lang

        # Check package.json → typescript or javascript
        if "package.json" in files:
            if files & TS_MARKERS:
                return "typescript"
            # Also check if any .ts files exist
            try:
                has_ts = any(f.suffix == ".ts" for f in directory.iterdir() if f.is_file())
                if has_ts:
                    return "typescript"
            except PermissionError:
                pass
            return "javascript"

        return None

    def _detect_frameworks(self, files: set[str], directory: Path, language: str) -> list[str]:
        frameworks = []

        # Check config files
        for config_file, (framework, _) in FRAMEWORK_CONFIG_FILES.items():
            if config_file in files:
                if framework not in frameworks:
                    frameworks.append(framework)

        # Check deps in package.json
        if language in ("typescript", "javascript") and "package.json" in files:
            try:
                pkg = json.loads((directory / "package.json").read_text())
                all_deps = {}
                all_deps.update(pkg.get("dependencies", {}))
                all_deps.update(pkg.get("devDependencies", {}))
                for dep, fw in JS_FRAMEWORK_DEPS.items():
                    if dep in all_deps and fw not in frameworks:
                        frameworks.append(fw)
            except (json.JSONDecodeError, OSError):
                pass

        # Check deps in Cargo.toml
        if language in ("rust", "solana") and "Cargo.toml" in files:
            try:
                cargo_text = (directory / "Cargo.toml").read_text()
                for dep, fw in RUST_FRAMEWORK_DEPS.items():
                    if dep in cargo_text and fw not in frameworks:
                        frameworks.append(fw)
            except OSError:
                pass

        # Check deps in Python config files
        if language == "python":
            deps_text = ""
            for fname in ("requirements.txt", "pyproject.toml", "setup.py", "Pipfile"):
                fpath = directory / fname
                if fpath.exists():
                    try:
                        deps_text += fpath.read_text()
                    except OSError:
                        pass
            for dep, fw in PYTHON_FRAMEWORK_DEPS.items():
                if dep in deps_text and fw not in frameworks:
                    frameworks.append(fw)

        return frameworks

    def _find_entry_points(self, directory: Path, language: str) -> list[str]:
        entry_map = {
            "rust": ["src/main.rs", "src/lib.rs"],
            "python": ["main.py", "app.py", "__main__.py", "manage.py"],
            "typescript": ["src/index.ts", "index.ts", "src/main.ts", "app.ts"],
            "javascript": ["src/index.js", "index.js", "src/main.js", "app.js"],
            "go": ["main.go", "cmd/main.go"],
            "java": ["src/main/java"],
            "ruby": ["config.ru", "app.rb"],
            "elixir": ["lib"],
            "dart": ["lib/main.dart"],
            "solana": ["programs/"],
        }
        found = []
        for ep in entry_map.get(language, []):
            if (directory / ep).exists():
                found.append(ep)
        return found

    def _list_source_files(self, directory: Path, language: str) -> list[str]:
        ext_map = {
            "rust": {".rs"},
            "python": {".py"},
            "typescript": {".ts", ".tsx"},
            "javascript": {".js", ".jsx"},
            "go": {".go"},
            "java": {".java"},
            "ruby": {".rb"},
            "elixir": {".ex", ".exs"},
            "dart": {".dart"},
            "solana": {".rs"},
        }
        exts = ext_map.get(language, set())
        found = []
        try:
            for f in sorted(directory.rglob("*")):
                if f.is_file() and f.suffix in exts:
                    rel = str(f.relative_to(directory))
                    # Skip hidden dirs, node_modules, target, etc.
                    parts = rel.split(os.sep)
                    if any(p.startswith(".") or p in ("node_modules", "target", "dist", "build", "__pycache__", "vendor") for p in parts):
                        continue
                    found.append(rel)
        except PermissionError:
            pass
        return found

    def _extract_dependencies(self, directory: Path, language: str) -> list[str]:
        deps = []
        if language in ("typescript", "javascript") and (directory / "package.json").exists():
            try:
                pkg = json.loads((directory / "package.json").read_text())
                deps.extend(pkg.get("dependencies", {}).keys())
            except (json.JSONDecodeError, OSError):
                pass
        elif language in ("rust", "solana") and (directory / "Cargo.toml").exists():
            try:
                in_deps = False
                for line in (directory / "Cargo.toml").read_text().splitlines():
                    stripped = line.strip()
                    if stripped.startswith("[") and "dependencies" in stripped:
                        in_deps = True
                        continue
                    if stripped.startswith("[") and in_deps:
                        in_deps = False
                        continue
                    if in_deps and "=" in stripped:
                        dep_name = stripped.split("=")[0].strip()
                        if dep_name:
                            deps.append(dep_name)
            except OSError:
                pass
        elif language == "python" and (directory / "requirements.txt").exists():
            try:
                for line in (directory / "requirements.txt").read_text().splitlines():
                    line = line.strip()
                    if line and not line.startswith("#"):
                        name = line.split("==")[0].split(">=")[0].split("<=")[0].split("~=")[0].split("[")[0].strip()
                        if name:
                            deps.append(name)
            except OSError:
                pass
        return deps

    def _extract_scripts(self, directory: Path, language: str) -> dict[str, str]:
        if language in ("typescript", "javascript") and (directory / "package.json").exists():
            try:
                pkg = json.loads((directory / "package.json").read_text())
                return dict(pkg.get("scripts", {}))
            except (json.JSONDecodeError, OSError):
                pass
        return {}


# ---------------------------------------------------------------------------
# ConfigGenerator
# ---------------------------------------------------------------------------


class ConfigGenerator:
    """Generates .claude/ configuration from ProjectInfo."""

    def __init__(self, info: ProjectInfo, dry_run: bool = False):
        self.info = info
        self.dry_run = dry_run
        self.root = info.root
        self.claude_dir = info.root / ".claude"
        self.generated_files: list[str] = []

    def generate_all(self) -> list[str]:
        """Generate all configuration files. Returns list of created file paths."""
        self._generate_claude_md()
        self._generate_settings()
        self._generate_gitignore()
        self._generate_agents()
        self._generate_skills()
        self._generate_commands()
        return self.generated_files

    def _write(self, path: Path, content: str):
        """Write a file, or print in dry-run mode."""
        rel = str(path.relative_to(self.root))
        self.generated_files.append(rel)
        if self.dry_run:
            print(f"  [dry-run] Would create: {rel}")
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
        print(f"  Created: {rel}")

    # --- CLAUDE.md ---

    def _generate_claude_md(self):
        lines = [f"# {self.info.name}", ""]

        # Project structure
        lines.append("## Project Structure")
        lines.append("")
        lines.append("| Directory | Language | Frameworks |")
        lines.append("|-----------|----------|------------|")
        for comp in self.info.components:
            fw = ", ".join(comp.frameworks) if comp.frameworks else "—"
            lines.append(f"| `{comp.path}` | {comp.language} | {fw} |")
        lines.append("")

        # Quick commands
        lines.append("## Quick Commands")
        lines.append("")
        for comp in self.info.components:
            cmds = LANG_COMMANDS.get(comp.language, {})
            label = comp.path if comp.path != "." else "root"
            prefix = f"cd {comp.path} && " if comp.path != "." else ""

            # Use npm scripts if available
            if comp.scripts:
                if "build" in comp.scripts:
                    cmds = dict(cmds)
                    cmds["build"] = f"npm run build"
                if "test" in comp.scripts:
                    cmds = dict(cmds)
                    cmds["test"] = f"npm test"
                if "lint" in comp.scripts:
                    cmds = dict(cmds)
                    cmds["lint"] = f"npm run lint"
                if "dev" in comp.scripts:
                    cmds = dict(cmds)
                    cmds["dev"] = f"npm run dev"

            active_cmds = {k: v for k, v in cmds.items() if v}
            if active_cmds:
                lines.append(f"### {label} ({comp.language})")
                lines.append("```bash")
                for name, cmd in active_cmds.items():
                    lines.append(f"{prefix}{cmd}  # {name}")
                lines.append("```")
                lines.append("")

        # Workflows
        lines.append("## Workflows")
        lines.append("")
        lines.append("- `/test` — Run all project tests")
        lines.append("- `/build` — Build all components")
        lines.append("- `/review` — Code review with reviewer agent")
        lines.append("")

        # Conventions
        lines.append("## Conventions")
        lines.append("")
        for lang in sorted(self.info.languages):
            if lang == "rust":
                lines.append("- **Rust**: Format with `cargo fmt`, lint with `cargo clippy`")
            elif lang == "python":
                lines.append("- **Python**: Follow PEP 8, use type hints")
            elif lang in ("typescript", "javascript"):
                lines.append(f"- **{lang.title()}**: Use ESLint/Prettier conventions")
            elif lang == "go":
                lines.append("- **Go**: Format with `go fmt`, lint with `go vet`")
            elif lang == "solana":
                lines.append("- **Solana**: NEVER deploy to mainnet without approval. NEVER expose keys.")
        lines.append("")

        self._write(self.root / "CLAUDE.md", "\n".join(lines))

    # --- settings.json ---

    def _generate_settings(self):
        allow = [
            "Bash(git *)",
            "Bash(ls *)",
            "Bash(cat *)",
        ]
        deny = [
            "Bash(cat *.env*)",
            "Bash(cat *credentials*)",
            "Bash(cat *secret*)",
        ]

        for lang in sorted(self.info.languages):
            perms = LANG_PERMISSIONS.get(lang, {})
            for rule in perms.get("allow", []):
                if rule not in allow:
                    allow.append(rule)
            for rule in perms.get("deny", []):
                if rule not in deny:
                    deny.append(rule)

        settings = {"permissions": {"allow": allow, "deny": deny}}
        self._write(
            self.claude_dir / "settings.json",
            json.dumps(settings, indent=2) + "\n",
        )

    # --- .claude/.gitignore ---

    def _generate_gitignore(self):
        self._write(self.claude_dir / ".gitignore", "settings.local.json\n")

    # --- Agents ---

    def _generate_agents(self):
        agents_dir = self.claude_dir / "agents"
        created_names: set[str] = set()

        for comp in self.info.components:
            agent = self._build_agent_for_component(comp)
            if agent and agent["name"] not in created_names:
                created_names.add(agent["name"])
                content = self._format_agent(agent, comp)
                self._write(agents_dir / f"{agent['name']}.md", content)

        # Always generate code-reviewer
        if "code-reviewer" not in created_names:
            content = self._format_reviewer_agent()
            self._write(agents_dir / "code-reviewer.md", content)

    def _build_agent_for_component(self, comp: Component) -> dict | None:
        # Check if a framework override applies
        for fw in comp.frameworks:
            if fw in FRAMEWORK_AGENT_OVERRIDES:
                override = FRAMEWORK_AGENT_OVERRIDES[fw]
                base = LANG_AGENT_TEMPLATES.get(comp.language, {})
                return {
                    "name": override["name"],
                    "role": override["role"],
                    "instructions": base.get("instructions", "") + "\n" + override.get("extra_instructions", ""),
                    "skills": [f"{comp.path}-patterns"],
                }
        # Fall back to language template
        tmpl = LANG_AGENT_TEMPLATES.get(comp.language)
        if not tmpl:
            return None
        return {
            "name": tmpl["name"],
            "role": tmpl["role"],
            "instructions": tmpl["instructions"],
            "skills": [f"{comp.path}-patterns"],
        }

    def _format_agent(self, agent: dict, comp: Component) -> str:
        skill_list = "\n".join(f"- {s}" for s in agent.get("skills", []))
        return f"""# {agent['name']}

{agent['role']}

## Role

{agent['role']}

## Model

opus

## Skills

{skill_list}

## Instructions

{agent['instructions'].strip()}
"""

    def _format_reviewer_agent(self) -> str:
        checklist_parts = []
        for lang in sorted(self.info.languages):
            cl = REVIEWER_CHECKLISTS.get(lang, "")
            if cl:
                checklist_parts.append(f"### {lang.title()}\n{cl.strip()}")
        checklists = "\n\n".join(checklist_parts)

        skills_list = "\n".join(f"- {c.path}-patterns" for c in self.info.components)

        return f"""# code-reviewer

Cross-language code reviewer responsible for ensuring code quality, security, and consistency.

## Role

Review all code changes for correctness, security vulnerabilities, performance issues, and adherence to project conventions.

## Model

opus

## Skills

{skills_list}

## Instructions

- Review every changed file for correctness and potential bugs
- Check for security vulnerabilities (injection, exposed secrets, unsafe operations)
- Verify error handling is comprehensive
- Ensure tests exist for new functionality
- Check that code follows project conventions

## Checklists

{checklists}
"""

    # --- Skills ---

    def _generate_skills(self):
        skills_dir = self.claude_dir / "skills"

        for comp in self.info.components:
            skill_name = f"{comp.path}-patterns"
            content = self._format_skill(comp)
            self._write(skills_dir / skill_name / "SKILL.md", content)

    def _format_skill(self, comp: Component) -> str:
        lines = [f"# {comp.path} ({comp.language})", ""]

        if comp.path == ".":
            lines.append(f"Root-level {comp.language} component of the project.")
        else:
            lines.append(f"The `{comp.path}/` component — a {comp.language} subsystem.")
        lines.append("")

        # Source files
        if comp.source_files:
            lines.append("## Source Files")
            lines.append("")
            for f in comp.source_files[:30]:
                lines.append(f"- `{f}`")
            if len(comp.source_files) > 30:
                lines.append(f"- ... and {len(comp.source_files) - 30} more")
            lines.append("")

        # Entry points
        if comp.entry_points:
            lines.append("## Entry Points")
            lines.append("")
            for ep in comp.entry_points:
                lines.append(f"- `{ep}`")
            lines.append("")

        # Dependencies
        if comp.dependencies:
            lines.append("## Key Dependencies")
            lines.append("")
            for dep in comp.dependencies[:20]:
                lines.append(f"- `{dep}`")
            if len(comp.dependencies) > 20:
                lines.append(f"- ... and {len(comp.dependencies) - 20} more")
            lines.append("")

        # Frameworks
        if comp.frameworks:
            lines.append("## Frameworks")
            lines.append("")
            for fw in comp.frameworks:
                lines.append(f"- {fw}")
            lines.append("")

        # Build commands
        cmds = LANG_COMMANDS.get(comp.language, {})
        if comp.scripts:
            cmds = dict(cmds)
            if "build" in comp.scripts:
                cmds["build"] = "npm run build"
            if "test" in comp.scripts:
                cmds["test"] = "npm test"
            if "lint" in comp.scripts:
                cmds["lint"] = "npm run lint"

        active_cmds = {k: v for k, v in cmds.items() if v}
        if active_cmds:
            lines.append("## Commands")
            lines.append("")
            prefix = f"cd {comp.path} && " if comp.path != "." else ""
            lines.append("```bash")
            for name, cmd in active_cmds.items():
                lines.append(f"{prefix}{cmd}  # {name}")
            lines.append("```")
            lines.append("")

        return "\n".join(lines)

    # --- Commands ---

    def _generate_commands(self):
        cmds_dir = self.claude_dir / "commands"

        self._write(cmds_dir / "test.md", self._format_test_command())
        self._write(cmds_dir / "build.md", self._format_build_command())
        self._write(cmds_dir / "review.md", self._format_review_command())

    def _format_test_command(self) -> str:
        steps = []
        for i, comp in enumerate(self.info.components, 1):
            cmds = LANG_COMMANDS.get(comp.language, {})
            test_cmd = cmds.get("test", "")
            if comp.scripts and "test" in comp.scripts:
                test_cmd = "npm test"
            if test_cmd:
                prefix = f"cd {comp.path} && " if comp.path != "." else ""
                steps.append(f"{i}. **Test {comp.path} ({comp.language})**:\n   ```bash\n   {prefix}{test_cmd}\n   ```")

        steps_text = "\n\n".join(steps) if steps else "No test commands detected."

        return f"""# /test — Run All Tests

Run the test suite for every component in the project.

## Arguments

$ARGUMENTS

## Steps

{steps_text}
"""

    def _format_build_command(self) -> str:
        steps = []
        for i, comp in enumerate(self.info.components, 1):
            cmds = LANG_COMMANDS.get(comp.language, {})
            build_cmd = cmds.get("build", "")
            if comp.scripts and "build" in comp.scripts:
                build_cmd = "npm run build"
            if build_cmd:
                prefix = f"cd {comp.path} && " if comp.path != "." else ""
                steps.append(f"{i}. **Build {comp.path} ({comp.language})**:\n   ```bash\n   {prefix}{build_cmd}\n   ```")

        steps_text = "\n\n".join(steps) if steps else "No build commands detected."

        return f"""# /build — Build All Components

Build every component in the project.

## Arguments

$ARGUMENTS

## Steps

{steps_text}
"""

    def _format_review_command(self) -> str:
        return """# /review — Code Review

Run a code review on recent changes using the code-reviewer agent.

## Arguments

$ARGUMENTS

## Steps

1. **Check for changes**:
   ```bash
   git diff --stat
   ```
   If no changes, report that there's nothing to review.

2. **Get the diff**:
   ```bash
   git diff
   ```

3. **Review**: Invoke the code-reviewer agent to analyze the diff for:
   - Correctness and potential bugs
   - Security vulnerabilities
   - Performance issues
   - Convention adherence

4. **Report**: Summarize findings with severity levels (critical, warning, info).
"""


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------


def main():
    parser = argparse.ArgumentParser(
        description="Auto-generate .claude/ configuration for any project.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""\
Examples:
  python3 init.py                     # Configure current directory
  python3 init.py /path/to/project    # Configure a specific project
  python3 init.py --dry-run           # Preview without writing files
  python3 init.py --force             # Overwrite existing .claude/ config
""",
    )
    parser.add_argument(
        "target",
        nargs="?",
        default=".",
        help="Target project directory (default: current directory)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite existing .claude/ configuration",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview what would be generated without writing files",
    )
    args = parser.parse_args()

    target = Path(args.target).resolve()
    if not target.is_dir():
        print(f"Error: {target} is not a directory", file=sys.stderr)
        sys.exit(1)

    claude_dir = target / ".claude"
    if claude_dir.exists() and not args.force and not args.dry_run:
        print(f"Error: {claude_dir} already exists. Use --force to overwrite.", file=sys.stderr)
        sys.exit(1)

    print(f"Scanning {target} ...")
    detector = ProjectDetector(target)
    info = detector.detect()

    if not info.components:
        print("No supported languages detected. Nothing to generate.", file=sys.stderr)
        sys.exit(1)

    print(f"Detected: {', '.join(sorted(info.languages))}")
    if info.frameworks:
        print(f"Frameworks: {', '.join(sorted(info.frameworks))}")
    print(f"Components: {len(info.components)}")
    for comp in info.components:
        fw = f" [{', '.join(comp.frameworks)}]" if comp.frameworks else ""
        print(f"  - {comp.path}: {comp.language}{fw} ({len(comp.source_files)} source files)")
    print()

    if args.dry_run:
        print("Dry run — files that would be generated:")
    else:
        print("Generating .claude/ configuration:")

    generator = ConfigGenerator(info, dry_run=args.dry_run)
    files = generator.generate_all()

    print(f"\n{'Would create' if args.dry_run else 'Created'} {len(files)} files.")
    if not args.dry_run:
        print(f"\nDone! Run `cd {target} && claude` to start using the configuration.")


if __name__ == "__main__":
    main()
