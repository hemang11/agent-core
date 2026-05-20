---
name: mongodb-query-review
description: >
  Review and optimize MongoDB queries, aggregation pipelines, and index strategies.
  Trigger on: "review this query", "optimize this aggregation", "why is this query slow",
  "check my MongoDB query", any code containing $match/$lookup/$aggregate, or when
  pasting MongoDB profiler output. Also use when discussing collection schema design,
  index creation, or analyzing slow query logs. Particularly relevant for MERN stacks
  and fintech applications with high-throughput requirements.
---

# MongoDB Query Review

Review MongoDB queries for correctness, performance, and security. Focus on production-ready patterns.

---

## Review Structure

### 1. Query Analysis
- What does this query intend to do?
- Which collection(s) are touched?
- Estimated cardinality (if inferable)

### 2. 🔴 Blocking Issues
- Missing indexes on filter/sort fields
- Unbounded queries (no limit, no pagination)
- `$lookup` without indexes on foreign field
- Unsharded collection queries without shard key
- Injection vulnerabilities (user input in operators)

### 3. 🟡 Suggestions
- Index recommendations (compound vs single field)
- Pipeline stage reordering ($match early, $project late)
- Covered query opportunities
- Aggregation alternatives (e.g., `$facet` for parallel pipelines)

### 4. 🟢 What's Good
- Efficient patterns worth highlighting

### 5. Recommended Index
Provide the exact `createIndex` command:
```javascript
db.collection.createIndex({ field1: 1, field2: -1 }, { name: "idx_descriptive_name" })
```

---

## Common Anti-Patterns

### N+1 Lookups
```javascript
// ❌ Bad: Loop with individual queries
for (const userId of userIds) {
  const user = await db.users.findOne({ _id: userId });
}

// ✅ Good: Single query with $in
const users = await db.users.find({ _id: { $in: userIds } }).toArray();
```

### Unbounded Aggregations
```javascript
// ❌ Bad: No limit on $lookup results
{ $lookup: { from: "orders", localField: "userId", foreignField: "userId", as: "orders" } }

// ✅ Good: Use pipeline with $limit
{ $lookup: {
    from: "orders",
    let: { uid: "$userId" },
    pipeline: [
      { $match: { $expr: { $eq: ["$userId", "$$uid"] } } },
      { $sort: { createdAt: -1 } },
      { $limit: 10 }
    ],
    as: "recentOrders"
} }
```

### Missing Equality Before Range
```javascript
// ❌ Bad: Range before equality
db.orders.find({ amount: { $gte: 1000 }, status: "pending" })
// Index { amount: 1, status: 1 } scans too many docs

// ✅ Good: Equality first in index
// Index { status: 1, amount: 1 } uses equality prefix
```

---

## Performance Checklist

- [ ] Filter fields have indexes
- [ ] Sort fields are in the index (ESR: Equality → Sort → Range)
- [ ] $match appears before $lookup/$unwind
- [ ] $project reduces document size early (if not using index-only)
- [ ] $limit is present or query is bounded by date/cursor
- [ ] allowDiskUse only if necessary (indicates memory issues)
- [ ] explain("executionStats") shows IXSCAN, not COLLSCAN

---

## Fintech-Specific Concerns

### Decimal Handling
```javascript
// ❌ Bad: Native JS numbers for money
{ amount: 1234.56 }

// ✅ Good: Decimal128 or integer cents
{ amount: NumberDecimal("1234.56") }
// or
{ amountCents: 123456 }
```

### Audit Trail Queries
- Ensure time-range queries have compound index with timestamp
- Use `hint()` to force correct index when optimizer chooses wrong plan
- Consider TTL indexes for compliance data retention

### High-Write Collections
- Write concern: verify `{ w: "majority" }` for critical transactions
- Read concern: `"majority"` or `"snapshot"` for consistency
- Avoid `$inc` hotspots on single documents (distributed counters)

---

## Index Recommendation Format

When suggesting indexes, provide:

1. The command
2. Expected impact
3. Storage estimate (rough)

```javascript
// For query: db.orders.find({ userId: "x", status: "pending" }).sort({ createdAt: -1 })
db.orders.createIndex(
  { userId: 1, status: 1, createdAt: -1 },
  { name: "idx_user_status_date", background: true }
)
// Impact: Converts COLLSCAN → IXSCAN, expected query time <10ms
// Storage: ~100 bytes/doc × N docs
```
