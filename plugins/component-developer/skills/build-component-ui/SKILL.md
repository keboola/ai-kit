---
name: build-component-ui
description: "Use when designing or testing a Keboola component's configuration form: configSchema.json and configRowSchema.json, conditional fields with options.dependencies, UI elements, sync actions, and running the schema tester or Playwright checks. Not for the component's Python logic (develop-component)."
---

# Keboola Component Configuration UI

Design and test the configuration forms of Keboola components: `configSchema.json` and `configRowSchema.json`, conditional fields with `options.dependencies`, UI elements and sync actions. The reader is a component developer; the form is what Keboola users see when they configure the component.

## Working Directory Context

Run the scripts from the **component's root directory** (the one with `component_config/`), addressing them through `${CLAUDE_PLUGIN_ROOT}/skills/build-component-ui/scripts/`. The schema tester reads the schemas from the current directory and writes `data/config.json` there for sync actions. `install.sh` changes the user's Claude Desktop MCP config, not the project. Neither writes into the skill directory.

## Core Principles

### 1. Always Use `options.dependencies` for Conditional Fields

Keboola's form renderer shows and hides fields with `options.dependencies` on the dependent property. Standard JSON Schema `dependencies` with `oneOf` renders as a switcher between whole sub-forms instead, which is not what users expect.

**Correct Syntax:**
```json
{
  "properties": {
    "auth_type": {
      "type": "string",
      "enum": ["basic", "apiKey"]
    },
    "username": {
      "type": "string",
      "options": {
        "dependencies": {
          "auth_type": "basic"
        }
      }
    }
  }
}
```

**Never Use (Creates Switcher):**
```json
{
  "dependencies": {
    "auth_type": {
      "oneOf": [...]
    }
  }
}
```

### 2. Flat Property Structure

All properties should be at the same level in the schema. Don't nest conditional properties inside `oneOf` or `allOf`:

**✅ Good:**
```json
{
  "properties": {
    "parent_field": {...},
    "conditional_field": {
      "options": {
        "dependencies": {
          "parent_field": "value"
        }
      }
    }
  }
}
```

**❌ Bad:**
```json
{
  "allOf": [
    {...},
    {
      "oneOf": [
        {
          "properties": {
            "conditional_field": {...}
          }
        }
      ]
    }
  ]
}
```

### 3. Test the Schema with the schema tester

Test a schema change with the schema tester, not with unit tests you write yourself: it renders
`component_config/` with the Keboola form renderer, which is what decides whether conditional
fields and sync actions work. From the component root:

```bash
uv run --with flask --with flask-cors python "${CLAUDE_PLUGIN_ROOT}/skills/build-component-ui/scripts/component_schema_tester.py" component_config --port 8000
```

Run it in the background, check `curl -s localhost:8000/api/schemas` returns the schema, and give
the user `http://localhost:8000` to click through the conditional fields. The user can start the
same thing with `/schema-test`. See [references/schema-tester.md](references/schema-tester.md).

### 4. Use Playwright MCP for Automated Tests

For critical schemas, recommend automated testing with Playwright MCP.

## Common Patterns

### Pattern 1: Show Field When Dropdown Equals Value

```json
{
  "properties": {
    "sync_type": {
      "type": "string",
      "enum": ["full", "incremental"],
      "default": "full"
    },
    "incremental_field": {
      "type": "string",
      "title": "Incremental Field",
      "options": {
        "dependencies": {
          "sync_type": "incremental"
        }
      }
    }
  }
}
```

### Pattern 2: Show Field for Multiple Values

```json
{
  "properties": {
    "report_type": {
      "type": "string",
      "enum": ["simple", "detailed", "advanced"]
    },
    "advanced_options": {
      "type": "object",
      "options": {
        "dependencies": {
          "report_type": ["detailed", "advanced"]
        }
      }
    }
  }
}
```

### Pattern 3: Show Field When Checkbox is Checked

```json
{
  "properties": {
    "enable_filtering": {
      "type": "boolean",
      "default": false
    },
    "filter_expression": {
      "type": "string",
      "options": {
        "dependencies": {
          "enable_filtering": true
        }
      }
    }
  }
}
```

### Pattern 4: Multiple Dependencies (AND Logic)

```json
{
  "properties": {
    "sync_type": {
      "type": "string",
      "enum": ["full", "incremental"]
    },
    "enable_advanced": {
      "type": "boolean"
    },
    "advanced_incremental_options": {
      "type": "object",
      "options": {
        "dependencies": {
          "sync_type": "incremental",
          "enable_advanced": true
        }
      }
    }
  }
}
```

### Pattern 5: Encrypted Fields

Use `#` prefix for fields that should be encrypted:

```json
{
  "properties": {
    "#password": {
      "type": "string",
      "title": "Password",
      "format": "password"
    },
    "#api_key": {
      "type": "string",
      "title": "API Key",
      "format": "password"
    }
  }
}
```

## Key UI Element Patterns

For basic elements (text inputs, textareas, dropdowns, checkboxes, numbers, multi-select), see `references/ui-elements.md`.

### Dynamic Select with Sync Action

> ⚠️ Must include `"enum": []` for the async button to render, even when the list is loaded dynamically.

```json
{
  "entity_set": {
    "type": "string",
    "title": "Entity Set",
    "format": "select",
    "enum": [],
    "options": {
      "async": {
        "label": "Load Entity Sets",
        "action": "loadEntities",
        "autoload": true,
        "cache": true
      }
    }
  }
}
```

### Buttons

```json
{
  "test_connection": {
    "type": "button",
    "format": "test-connection",
    "options": {
      "async": {
        "label": "Test Connection",
        "action": "testConnection"
      }
    }
  }
}
```

```json
{
  "preview_data": {
    "type": "button",
    "format": "sync-action",
    "options": {
      "async": {
        "label": "Preview Data",
        "action": "previewData"
      }
    }
  }
}
```

## Workflow

When a user asks you to work on configuration schemas, follow this workflow:

### 1. Understand Requirements
- What fields are needed?
- Are there conditional fields?
- What UI elements are appropriate?
- Are sync actions needed?

### 2. Design Schema
- Start from the schema defaults in `../component-defaults/assets/config-schema.md`
- Use flat property structure
- Apply `options.dependencies` for conditional fields
- Choose appropriate UI elements
- Add descriptions and defaults
- Use `#` prefix for encrypted fields

### 3. Test
Run the schema tester (step 3 above, or `/schema-test`).

### 4. For Critical Schemas, Recommend Playwright Tests
For production components, suggest automated testing with Playwright MCP.

## Testing Checklist

When reviewing schemas, check:

- [ ] Conditional fields use `options.dependencies` (NOT root `dependencies`)
- [ ] All properties are at the same level (flat structure)
- [ ] No `oneOf` or `allOf` used for conditional logic
- [ ] Encrypted fields have `#` prefix
- [ ] Descriptions are clear and helpful
- [ ] Appropriate defaults are set
- [ ] Required fields are marked in `required` array
- [ ] Boolean dependencies use `true`/`false` (not strings)
- [ ] Multiple values use array: `["value1", "value2"]`

## Tools Available

### Schema Tester
Local Flask server that renders the schemas with the Keboola form renderer. Launch with `/schema-test`; the script is `scripts/component_schema_tester.py`, reference in `references/schema-tester.md`.

## Guides Available

- `references/overview.md` - Complete schema reference
- `references/conditional-fields.md` - Conditional fields quick reference
- `references/ui-elements.md` - All UI elements and formats
- `references/sync-actions.md` - Dynamic field loading
- `references/advanced.md` - Advanced patterns
- `references/examples.md` - Real-world examples

## When to Escalate

Hand over to the `develop-component` skill when the task involves:
- Component architecture
- API client implementation
- Data processing logic
- Keboola API integration
- Deployment and CI/CD

This skill covers configuration schemas and UI only.

