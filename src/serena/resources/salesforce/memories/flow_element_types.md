# Salesforce Flow Element Types

Reference for all Flow element types in `.flow-meta.xml` files.

## Element Type → SymbolKind Mapping (Serena)

| XML Tag | Purpose | Serena SymbolKind |
|---|---|---|
| `decisions` | Conditional branching (if/else) | Function |
| `screens` | User-facing input/output screens | Interface |
| `actionCalls` | Call external actions (Apex, Flow, quick actions) | Method |
| `recordCreates` | Create Salesforce records | Event |
| `recordUpdates` | Update Salesforce records | Event |
| `recordLookups` | Query Salesforce records | Event |
| `recordDeletes` | Delete Salesforce records | Event |
| `loops` | Iterate over a collection | Module |
| `subflows` | Call another flow | Class |
| `assignments` | Set variable values | Variable |
| `waits` | Pause flow until condition met | Operator |
| `collectionProcessors` | Filter, sort, or map collections | Array |
| `transforms` | Transform data between elements | TypeParameter |
| `customErrors` | Throw custom error messages | Struct |
| `start` | Flow entry point | Namespace |

## Connector Tags (targetReference)

These XML tags contain `<targetReference>` values pointing to other elements:
- `<connector>` — default path from an element
- `<defaultConnector>` — default path from a Decision (no conditions match)
- `<faultConnector>` — error path from a Record element or action call
- `<noMoreValuesConnector>` — Loop exit when collection is exhausted
- `<nextValueConnector>` — Loop iteration path

## Common Flow Patterns

### Decision Element
```xml
<decisions>
    <name>Check_Account_Type</name>
    <label>Check Account Type</label>
    <rules>
        <name>Is_Customer</name>
        <conditionLogic>and</conditionLogic>
        <conditions>
            <leftValueReference>accountRecord.Type</leftValueReference>
            <operator>EqualTo</operator>
            <rightValue><stringValue>Customer</stringValue></rightValue>
        </conditions>
        <connector><targetReference>Send_Welcome_Email</targetReference></connector>
        <label>Is Customer</label>
    </rules>
    <defaultConnector><targetReference>End_Flow</targetReference></defaultConnector>
</decisions>
```

### Record Lookup
```xml
<recordLookups>
    <name>Get_Account</name>
    <label>Get Account</label>
    <object>Account</object>
    <filters>
        <field>Id</field>
        <operator>EqualTo</operator>
        <value><elementReference>recordId</elementReference></value>
    </filters>
    <outputReference>accountRecord</outputReference>
    <queriedFields>Id</queriedFields>
    <queriedFields>Name</queriedFields>
    <queriedFields>Type</queriedFields>
    <connector><targetReference>Check_Account_Type</targetReference></connector>
</recordLookups>
```

## Serena Tools for Flows

```
# List all elements in a flow
get_symbols_overview flows/My_Flow.flow-meta.xml

# Find all connectors pointing to a Decision element
find_referencing_symbols "Check_Account_Type"

# Rename an element and all connectors atomically
rename_symbol "Check_Account_Type" "Validate_Account_Type"
```
