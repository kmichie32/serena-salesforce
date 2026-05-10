# Agentforce Patterns and Agent Script Reference

## Agent Script Language Overview (Salesforce Spring 2026+)

Agent Script is a whitespace-sensitive DSL for defining Agentforce agents.

### Syntax Reference

```agentscript
# This is a comment

agent MyAgent:
    description: |
        A multi-line description
        of what this agent does.

    topic CustomerSupport:
        description: Handle customer service inquiries

        instruction:
            When the user asks about their order, always ask for the order number first.
            If the order is more than 30 days old, escalate to a human agent.

        action GetOrderStatus:
            input:
                orderId: String
            output:
                status: String
                estimatedDelivery: Date

        action EscalateToHuman -> CreateCase:
            if status == "DELAYED":
                -> CreateCase
            else:
                -> SendStatusEmail
```

### Block Keywords

| Keyword | Purpose |
|---|---|
| `agent` | Top-level agent definition |
| `topic` | Group of related actions (job-to-be-done) |
| `action` | A callable capability (wraps a Flow, Apex, or API) |
| `instruction` | Natural language prompt for the LLM reasoner |
| `input` | Action input parameter definition |
| `output` | Action output parameter definition |

### Arrow Syntax

`->` invokes an action or routes to a target:
```agentscript
# Unconditional
-> SendConfirmationEmail

# Conditional
if orderTotal > 1000:
    -> ApplyBulkDiscount
else:
    -> ProcessStandardOrder
```

## Agentforce Metadata Types

| Metadata Type | Description |
|---|---|
| `Bot` | Top-level agent representation |
| `BotVersion` | Specific version of a Bot |
| `GenAiPlannerBundle` | Agent Script + metadata bundle |
| `GenAiPlugin` | Topic (category of actions for a job) |
| `GenAiAction` | Callable action definition (Flow, Apex, API) |
| `AiAuthoringBundle` | Container for AI authoring content |

## File Structure for Agentforce Projects

```
force-app/main/default/
├── bots/
│   └── MyAgent/
│       └── MyAgent.bot-meta.xml
├── genAiPlannerBundles/
│   └── MyAgent/
│       ├── MyAgent.bundle-meta.xml    # metadata
│       └── MyAgent.agent              # Agent Script
├── genAiPlugins/
│   └── CustomerSupport.genAiPlugin-meta.xml
└── genAiActions/
    └── GetOrderStatus.genAiAction-meta.xml
```

## Connecting Actions to Apex and Flows

```apex
// Apex class exposed as an Agentforce action
public class GetOrderStatusAction {
    @InvocableMethod(label='Get Order Status' description='Retrieves the current status of an order')
    public static List<Result> execute(List<Request> requests) {
        // ... implementation
    }

    public class Request {
        @InvocableVariable(required=true) public String orderId;
    }

    public class Result {
        @InvocableVariable public String status;
        @InvocableVariable public Date estimatedDelivery;
    }
}
```

## Testing Agentforce Agents

```bash
# Deploy agent metadata
sf project deploy start --metadata GenAiPlannerBundle:MyAgent

# Use Testing Center via UI or CLI to generate and run test conversations

# Monitor with Interaction Explorer (UI-based in Setup > Agentforce > Agents)
```

## Best Practices

1. **Single-purpose topics**: Each topic handles one job-to-be-done.
2. **Fallback instructions**: Always include a graceful "I can't help with that" path.
3. **Test with adversarial inputs**: Try edge cases that might confuse the LLM.
4. **Log everything**: Use Interaction Explorer to understand reasoning chains.
5. **Limit sensitive data exposure**: Use FLS-aware Apex, not unrestricted SOQL.
