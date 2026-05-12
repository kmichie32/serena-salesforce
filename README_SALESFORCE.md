# Serena × Salesforce

A fork of [Serena](https://github.com/oraios/serena) extended with native support for the Salesforce developer stack: **Apex**, **LWC**, **Aura**, **Flows**, **SOQL**, **Agentforce**, and **Experience Cloud**.

Claude (or any MCP client) drives Serena to understand and semantically edit real Salesforce SFDX projects — navigating symbols, renaming elements across files, finding all references, running Apex tests, deploying metadata, and publishing Experience Cloud sites.

> For general Serena documentation (MCP setup, tool reference, project config, all non-Salesforce languages) see the [upstream Serena README](README.md).

---

## What's included

| Language / Feature | Server | Files handled |
|---|---|---|
| Apex | `apex-jorje-lsp.jar` (Java) | `.cls`, `.trigger`, `.apex` |
| SOQL / SOSL | `@salesforce/soql-language-server` (Node) | `.soql`, `.sosl` |
| LWC | `@salesforce/lwc-language-server` (Node) | `.html`, `.js`, `.css` inside `lwc/` |
| Aura | `@salesforce/aura-language-server` (Node) | `.cmp`, `.design`, `.app`, `.intf`, `.evt`, `.auradoc` |
| Flow metadata | Custom Python/pygls server | `.flow-meta.xml` |
| Agent Script | Custom Python/pygls server | `.agent` |
| ExperienceBundle | JSON schema validation (existing JSON LS) | `experiencebundle/**/*.json` |

**Salesforce MCP tools** (activated via mode, not on by default):

| Tool | What it does |
|---|---|
| `sf_run_apex_tests` | Run Apex tests, return pass/fail + coverage |
| `sf_check_coverage` | Query per-class coverage from org |
| `sf_execute_soql` | Run a SOQL query, return JSON records |
| `sf_execute_anonymous` | Run anonymous Apex |
| `sf_describe_object` | Get object/field schema |
| `sf_deploy` | Deploy metadata to org |
| `sf_retrieve` | Retrieve metadata from org |
| `sf_list_orgs` | List authenticated orgs |
| `sf_community_list_templates` | List Experience Cloud site templates |
| `sf_community_create` | Scaffold a new Experience Cloud site |
| `sf_community_publish` | Publish a site to make changes live |

**Bundled modes** (activate via `added_modes` in `.serena/project_config.yml`):

| Mode | Activates |
|---|---|
| `apex_review` | Governor limit checks, bulkification, test coverage rules + test/deploy tools |
| `lwc_review` | Component patterns, lifecycle, accessibility + deploy tools |
| `agentforce_build` | Agent Script syntax, topic/action design, metadata rules |
| `experience_cloud_review` | ExperienceBundle, guest user security, component targeting + community tools |

---

## Prerequisites

### 1. Java 11+

Required for the Apex language server (`apex-jorje-lsp.jar`).

```bash
# macOS
brew install openjdk@17

# Ubuntu / Debian
sudo apt install openjdk-17-jdk

# Verify
java -version   # must be 11+
```

### 2. Node.js 18+ and npm

Required for the LWC, Aura, and SOQL language servers.

```bash
# macOS
brew install node

# Ubuntu / Debian
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install nodejs

# Verify
node --version   # v18+
npm --version
```

### 3. Salesforce CLI (`sf`)

Required for all `sf_*` MCP tools.

```bash
npm install -g @salesforce/cli

# Verify
sf version

# Authenticate to your org
sf org login web
```

### 4. Python 3.11+

Required for Serena itself and the custom Flow / Agent Script language servers.

```bash
python3 --version   # 3.11+
```

---

## Installation

```bash
# Clone this fork
git clone https://github.com/YOUR_ORG/serena-salesforce.git
cd serena-salesforce

# Install in development mode
pip install -e ".[dev]"

# Verify Serena CLI is available
serena --help
```

---

## Project setup

Point Serena at your SFDX project. It auto-detects `sfdx-project.json` and enables all Salesforce language servers.

```bash
# One-time: generate project config
serena project add /path/to/your/salesforce-project

# This creates .serena/project_config.yml with all SF languages pre-configured
```

To activate Salesforce modes, add them to `.serena/project_config.yml`:

```yaml
# .serena/project_config.yml
languages:
  - apex
  - lwc
  - aura
  - soql
  - flow
  - agent_script
added_modes:
  - apex_review
  - lwc_review
  - experience_cloud_review
  - agentforce_build
ignored_paths:
  - .sfdx/**
  - .sf/**
  - __sfdc_temp__/**
  - node_modules/**
```

---

## Claude / MCP configuration

Add to your `claude_desktop_config.json` (Claude Desktop) or `.claude/settings.json` (Claude Code):

```json
{
  "mcpServers": {
    "serena-salesforce": {
      "command": "serena",
      "args": ["--project", "/absolute/path/to/your/salesforce-project"],
      "env": {}
    }
  }
}
```

Claude will then have access to all Serena semantic tools plus the Salesforce-specific tools activated by your modes.

---

## Usage examples

Once connected via MCP, Claude can:

```
# Navigate Apex symbols
find_symbol AccountService
find_referencing_symbols "AccountService"

# Rename a Flow element and all its connectors atomically
rename_symbol "Check_Account_Type" "Validate_Account_Type"

# Navigate Agentforce Agent Script
get_symbols_overview genAiPlannerBundles/MyAgent/MyAgent.agent

# Run tests and check coverage
sf_run_apex_tests test_level=RunLocalTests
sf_check_coverage min_coverage=75

# Deploy and publish
sf_deploy metadata=ApexClass:AccountService
sf_community_publish name=My_Community
```

---

## Architecture

```
Claude (MCP client)
        │
        ▼
Serena MCP Server (this fork)
        │
        ├─ Apex LSP          apex-jorje-lsp.jar via java (auto-installed via npm)
        ├─ LWC LSP           @salesforce/lwc-language-server (Node)
        ├─ Aura LSP          @salesforce/aura-language-server (Node)
        ├─ SOQL LSP          @salesforce/soql-language-server (Node)
        ├─ Flow LSP          src/solidlsp/language_servers/flow_lsp_server.py (pygls)
        ├─ Agent Script LSP  src/solidlsp/language_servers/agentscript_lsp_server.py (pygls)
        ├─ ExperienceBundle  vscode-json-languageserver + bundled JSON schemas
        └─ SF Tools          sf CLI wrappers (optional, activated via modes)
```

Language servers are installed on first use into a local cache directory — no manual npm install needed.

---

## Differences from upstream Serena

| Area | This fork |
|---|---|
| New language enum values | `APEX`, `SOQL`, `LWC`, `AURA`, `FLOW`, `AGENT_SCRIPT` |
| New language servers | `apex_language_server.py`, `lwc_language_server.py`, `aura_language_server.py`, `soql_language_server.py`, `flow_language_server.py` + `flow_lsp_server.py`, `agentscript_language_server.py` + `agentscript_lsp_server.py` |
| SFDX auto-detection | `sfdx-project.json` → auto-enables all SF languages + ignore paths |
| New MCP tools | `src/serena/tools/salesforce_tools.py` (11 tools, all `ToolMarkerOptional`) |
| JSON schema injection | ExperienceBundle schemas injected into JSON LS on SFDX projects |
| Bundled resources | `src/serena/resources/salesforce/` — modes, memories, ExperienceBundle JSON schemas |

---

## Contributing

This fork is maintained independently of upstream Serena. PRs welcome for:
- Improved Apex LSP startup / cross-file indexing
- Flow element type coverage
- Agent Script parser improvements
- Additional sf CLI tool wrappers

For generic Serena improvements (non-Salesforce), please contribute to [oraios/serena](https://github.com/oraios/serena) directly.
