# Salesforce Setup Guide for Serena

This guide covers how to configure Serena for Salesforce development projects
targeting Apex, LWC, Flows, and Agentforce.

## Prerequisites

| Dependency | Required for | Install |
|---|---|---|
| Java 11+ | Apex language server | https://adoptium.net/ |
| Node.js + npm | Apex LSP install, LWC LSP, SOQL LSP | https://nodejs.org/ |
| Salesforce CLI (`sf`) | Deploy/retrieve/test tools | `npm install -g @salesforce/cli` |
| Python 3.11+ | Flow + AgentScript LSP (bundled) | Already required by Serena |

## Quick Start for SFDX Projects

Point Serena at an SFDX project root (directory containing `sfdx-project.json`):

```bash
serena --project /path/to/my-salesforce-project
```

Serena auto-detects the SFDX project and enables all Salesforce languages automatically
(`apex`, `soql`, `lwc`, `flow`, `agent_script`).

A `.serena/project.yml` is created with:
```yaml
project_name: my-salesforce-project
languages:
  - apex
  - soql
  - lwc
  - flow
  - agent_script
ignored_paths:
  - .sfdx/**
  - .sf/**
  - __sfdc_temp__/**
```

## Language Server Details

### Apex (`apex`)

Uses `apex-jorje-lsp.jar` bundled inside the `@salesforce/salesforcedx-vscode-apex`
npm package. Serena installs this automatically on first use.

**File types:** `.cls`, `.trigger`, `.apex`

**Requirements:** Java 11+ on PATH, npm on PATH

**First-run time:** ~2 minutes (downloads ~150 MB npm package, then indexes your org's
Apex classes). Subsequent runs use the cached JAR.

**Troubleshooting:**
- If indexing hangs, ensure Java 11+ is on PATH: `java -version`
- To use a specific version: set `apex_vscode_ext_version` in `.serena/project.yml`
  under `ls_specific_settings.apex`

### SOQL (`soql`)

Uses `@salesforce/soql-language-server`. Auto-installed via npm.

**File types:** `.soql`, `.sosl`

### LWC (`lwc`)

Uses `@salesforce/lwc-language-server`. Auto-installed via npm.

**File types:** `.html`, `.js`, `.css` inside `*/lwc/*` directories only

**Important:** Do NOT also enable `typescript` or `html` languages when using LWC —
the LWC language server supersedes both for component files.

### Flows (`flow`)

Custom Python/pygls server, bundled with Serena. **No external dependencies.**

**File types:** `.flow-meta.xml`

**Capabilities:**
- `get_symbols_overview` → lists all flow elements (decisions, screens, actions, etc.)
- `find_symbol` → find a flow element by name
- `find_referencing_symbols` → find all connectors pointing to an element
- `rename_symbol` → rename an element + all its `targetReference` values atomically

### Agentforce Agent Script (`agent_script`)

Custom Python/pygls server, bundled with Serena. **No external dependencies.**

**File types:** `.agent`

**Capabilities:**
- `get_symbols_overview` → lists agent/topic/action/instruction blocks
- `find_declaration` → go-to-definition for `->` action references
- `find_referencing_symbols` → find all usages of a topic or action
- `rename_symbol` → rename a block + all `->` references atomically

## MCP Tools for Salesforce

When using Claude with this Serena instance, the following additional MCP tools
are available:

| Tool | Description |
|---|---|
| `sf_run_apex_tests` | Run Apex tests, get pass/fail/coverage |
| `sf_deploy` | Deploy metadata to org |
| `sf_retrieve` | Retrieve metadata from org |
| `sf_execute_soql` | Run SOQL queries, get records |
| `sf_execute_anonymous` | Execute anonymous Apex |
| `sf_describe_object` | Get SObject field/relationship schema |
| `sf_check_coverage` | Check per-class test coverage percentages |
| `sf_list_orgs` | List all authenticated orgs |

## Recommended Modes

Add these to your `.serena/project.yml` to load Salesforce-specific guidance:

```yaml
added_modes:
  - salesforce/apex-review
  - salesforce/lwc-review
  - salesforce/agentforce-build
```

## Typical Workflow

```
# 1. Start Serena MCP server pointing at your SFDX project
serena --project ~/projects/my-org

# 2. Connect Claude (MCP client config):
# {
#   "mcpServers": {
#     "serena-salesforce": {
#       "command": "serena",
#       "args": ["--project", "~/projects/my-org"]
#     }
#   }
# }

# 3. Ask Claude to review Apex code:
# "Review AccountService.cls for governor limit violations"

# 4. Ask Claude to run tests:
# "Run AccountServiceTest and show me the coverage"

# 5. Ask Claude to create an LWC component:
# "Create an LWC component accountCard that displays Account Name and Industry"
```
