---
name: component-defaults
description: "Use when creating or changing a Keboola Python component's non-source files (Dockerfile, pyproject.toml, push.yml, build_n_test.sh, docker-compose.yml, pre-commit-config.yaml, config-schema.md) or checking them against the official cookiecutter template; any deviation needs an explicit reason. Loaded by develop-component and migrate-to-uv. Not for the component's Python code (develop-component)."
---

# Component Defaults

Canonical default files for Keboola components. Read the ones for the files you are creating or changing from this skill's `assets/` directory, and start from them; any deviation needs a stated reason, because the build and deploy pipeline assumes these shapes.

- `assets/Dockerfile`
- `assets/push.yml`
- `assets/build_n_test.sh`
- `assets/docker-compose.yml`
- `assets/pre-commit-config.yaml`
- `assets/pyproject.toml`
- `assets/config-schema.md`
- `assets/test_functional.py`
