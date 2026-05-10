# Salesforce SFDX Project Structure

Standard directory layout for a Salesforce DX (SFDX) project.

## Root Files

```
my-project/
├── sfdx-project.json        # Project config: package directories, API version
├── .forceignore             # Files to exclude from deploy/retrieve (like .gitignore)
├── .gitignore
└── force-app/               # Default package directory (configurable in sfdx-project.json)
```

## force-app/main/default/ Layout

```
force-app/main/default/
├── classes/                 # Apex classes
│   ├── AccountService.cls
│   └── AccountService.cls-meta.xml
├── triggers/                # Apex triggers
│   ├── AccountTrigger.trigger
│   └── AccountTrigger.trigger-meta.xml
├── lwc/                     # Lightning Web Components
│   └── accountCard/
│       ├── accountCard.html
│       ├── accountCard.js
│       ├── accountCard.css
│       └── accountCard.js-meta.xml
├── aura/                    # Aura components (legacy)
├── flows/                   # Flows (automation)
│   ├── Account_Update_Flow.flow-meta.xml
│   └── ...
├── objects/                 # Custom objects and fields
│   └── Account/
│       └── fields/
│           └── Custom_Field__c.field-meta.xml
├── permissionsets/          # Permission sets
├── profiles/                # User profiles (avoid if possible; use perm sets)
├── staticresources/         # Static files (JS, CSS, images, ZIP)
├── contentassets/           # CMS content
├── customMetadata/          # Custom metadata type records
├── featureParameters/
├── labels/                  # Custom labels (i18n)
└── ...
```

## Key File Formats

### Apex Class Metadata (`*.cls-meta.xml`)
```xml
<?xml version="1.0" encoding="UTF-8"?>
<ApexClass xmlns="http://soap.sforce.com/2006/04/metadata">
    <apiVersion>62.0</apiVersion>
    <status>Active</status>
</ApexClass>
```

### LWC Component Metadata (`*.js-meta.xml`)
```xml
<?xml version="1.0" encoding="UTF-8"?>
<LightningComponentBundle xmlns="http://soap.sforce.com/2006/04/metadata">
    <apiVersion>62.0</apiVersion>
    <isExposed>true</isExposed>
    <targets>
        <target>lightning__AppPage</target>
        <target>lightning__RecordPage</target>
    </targets>
</LightningComponentBundle>
```

### sfdx-project.json
```json
{
    "packageDirectories": [
        {
            "path": "force-app",
            "default": true
        }
    ],
    "name": "my-project",
    "namespace": "",
    "sfdcLoginUrl": "https://login.salesforce.com",
    "sourceApiVersion": "62.0"
}
```

## API Version Notes
- Always keep `sourceApiVersion` up to date (Salesforce releases 3 major versions/year: Spring, Summer, Winter).
- As of 2026: API version 62.0+ is recommended.
- Agentforce metadata requires API version 60.0+.

## Serena Language Coverage by Directory

| Directory | Serena Language | Server |
|---|---|---|
| `classes/` | `apex` | apex-jorje-lsp.jar |
| `triggers/` | `apex` | apex-jorje-lsp.jar |
| `lwc/` | `lwc` | @salesforce/lwc-language-server |
| `flows/` | `flow` | custom pygls (flow_lsp_server.py) |
| `*.agent` files | `agent_script` | custom pygls (agentscript_lsp_server.py) |
| `.soql` files | `soql` | @salesforce/soql-language-server |
