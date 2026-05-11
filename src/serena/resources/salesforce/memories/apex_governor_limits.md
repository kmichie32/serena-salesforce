# Apex Governor Limits Reference

Salesforce enforces per-transaction limits to ensure multi-tenant stability.

## Critical Limits (most commonly hit)

| Resource | Limit | Notes |
|---|---|---|
| SOQL queries | 100 per transaction | Includes queries in all Apex code, triggers, flows called from Apex |
| SOQL rows returned | 50,000 total | Across all queries in the transaction |
| DML statements | 150 per transaction | insert/update/delete/upsert/merge/undelete each count as 1 |
| DML rows | 10,000 per transaction | Total records across all DML statements |
| CPU time | 10,000 ms (sync) / 60,000 ms (async) | All code execution time counted |
| Heap size | 6 MB (sync) / 12 MB (async) | Total memory in use at any point |
| Callouts (HTTP) | 100 per transaction | `HttpRequest.send()` and `WebServiceCallout.invoke()` |
| Email invocations | 10 per transaction | `Messaging.sendEmail()` |
| Future methods | 50 per transaction | `@future` method calls |
| Batch Apex | 5 concurrent | Max concurrent batch jobs |

## Async Context Limits (higher)

In `@future`, Batch Apex `execute()`, Queueable Apex, and Scheduled Apex:
- SOQL: 200 queries
- CPU: 60,000 ms
- Heap: 12 MB

## Common Anti-patterns That Hit Limits

```apex
// BAD: SOQL inside loop → hits 100 query limit fast
for (Account acc : accounts) {
    List<Contact> contacts = [SELECT Id FROM Contact WHERE AccountId = :acc.Id];
}

// GOOD: Collect IDs, query once
Set<Id> accountIds = new Map<Id, Account>(accounts).keySet();
Map<Id, List<Contact>> contactsByAccount = new Map<Id, List<Contact>>();
for (Contact c : [SELECT Id, AccountId FROM Contact WHERE AccountId IN :accountIds]) {
    if (!contactsByAccount.containsKey(c.AccountId)) {
        contactsByAccount.put(c.AccountId, new List<Contact>());
    }
    contactsByAccount.get(c.AccountId).add(c);
}
```

```apex
// BAD: DML inside loop → hits 150 DML limit
for (Account acc : accounts) {
    acc.Name = 'Updated';
    update acc;  // DML per iteration!
}

// GOOD: Bulk DML
List<Account> toUpdate = new List<Account>();
for (Account acc : accounts) {
    acc.Name = 'Updated';
    toUpdate.add(acc);
}
update toUpdate;
```

## Checking Limits Programmatically

```apex
// Check remaining limits at runtime
Integer queriesLeft = Limits.getLimitQueries() - Limits.getQueries();
Integer dmlLeft = Limits.getLimitDmlStatements() - Limits.getDmlStatements();
System.debug('Queries remaining: ' + queriesLeft);
```
