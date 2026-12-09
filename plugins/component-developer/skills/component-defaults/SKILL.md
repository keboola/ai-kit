---
name: component-defaults
description: >
  Canonical template files for Keboola Python components — Dockerfile, pyproject.toml,
  push.yml, build_n_test.sh, docker-compose.yml, pre-commit-config.yaml, and
  config-schema.md. Load this whenever creating or modifying any of these files in a
  component, or when checking whether non-source files are aligned with the official
  cookiecutter template. Any deviation from these templates must have an explicit reason.
  Loaded by develop-component and migrate-to-uv, and any time one of these files is
  being touched.
metadata:
  tools: "Read, Glob"
  color: purple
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
