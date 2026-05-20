---
name: mongodb-perf
description: >
  MongoDB query optimization and schema review for Node.js applications. Use this skill when
  reviewing MongoDB queries, aggregation pipelines, schema design, or when the user asks about
  index optimization, query performance, or Atlas-related issues. Trigger when code uses
  Mongoose, native MongoDB driver, or when discussing collection design, sharding, or
  query profiler output.
---

# MongoDB Performance Skill

Query optimization and schema review for Node.js + MongoDB applications.

---

## When to Apply

- Reviewing Mongoose models or raw MongoDB driver code
- Analyzing aggregation pipelines
- Discussing index strategy
- Reviewing query profiler output
- Schema design for scale

---

## Query Review Checklist

### 1. Index Coverage

**Check every `find()`, `findOne()`, `aggregate()`:**
- Does a supporting index exist?
- Is the query using the index? (check `executionStats`)
- For compound indexes: is query field order prefix-compatible?

```js
// Index: { userId: 1, createdAt: -1 }

// ✅ Uses index (prefix match)
db.orders.find({ userId: "abc" }).sort({ createdAt: -1 })

// ✅ Uses index
db.orders.find({ userId: "abc", createdAt: { $gte: date } })

// ❌ Cannot use index (skips prefix)
db.orders.find({ createdAt: { $gte: date } })
```

**Common Issues:**
- Missing index on frequently filtered fields
- Index not covering sort order
- Regex queries on non-prefix patterns (`/.*term/`)

### 2. Aggregation Pipeline

**Stage Order Matters:**
1. `$match` first — filter early to reduce documents
2. `$project` to drop unused fields early
3. Expensive stages (`$lookup`, `$unwind`, `$group`) after filtering

```js
// ❌ Bad: $lookup before $match
[
  { $lookup: { from: 'users', ... } },
  { $match: { status: 'active' } }
]

// ✅ Good: $match first
[
  { $match: { status: 'active' } },
  { $lookup: { from: 'users', ... } }
]
```

**$lookup Optimization:**
- Add index on foreign collection's `localField`
- Use `pipeline` variant for filtered lookups
- Consider denormalization if lookup is hot path

**$unwind Concerns:**
- Blows up document count — only unwind when necessary
- Use `preserveNullAndEmptyArrays` if nulls are valid

### 3. Query Patterns

**Avoid:**
- `$where` and `$expr` when simpler operators work
- Unbounded `$in` arrays (>100 elements)
- `$regex` without anchored prefix
- `{ $exists: true }` on large collections (not indexed well)

**Prefer:**
- Equality over range when possible
- Covered queries (projection includes only indexed fields)
- Pagination with `_id` cursor over `skip/limit`

```js
// ❌ Bad: skip/limit pagination
db.orders.find({}).skip(10000).limit(20)

// ✅ Good: cursor-based
db.orders.find({ _id: { $gt: lastId } }).limit(20)
```

### 4. Schema Design

**Embedding vs. Referencing:**
- Embed: 1:few relationships, always read together
- Reference: 1:many/many:many, independent access patterns
- Denormalize read-heavy data (user name on order)

**Partition Field Patterns:**
- Use `_p` / `_sp` for partition keys if sharding
- Ensure partition key is in all queries
- Avoid scatter-gather queries

**Field Naming:**
- Short field names save storage at scale (`uid` vs `userId`)
- Document the mapping in schema comments

### 5. Write Performance

**Bulk Operations:**
- Use `bulkWrite()` for batch inserts/updates
- `ordered: false` for parallel execution when order doesn't matter

**Update Patterns:**
- Prefer atomic operators (`$set`, `$inc`) over replace
- Use `$addToSet` / `$pull` for array modifications
- Avoid large array `$push` — cap or use separate collection

```js
// ❌ Bad: full document replace
const user = await User.findById(id);
user.loginCount++;
await user.save();

// ✅ Good: atomic increment
await User.updateOne({ _id: id }, { $inc: { loginCount: 1 } });
```

---

## Profiler Output Analysis

When reviewing slow query logs or Atlas profiler output:

| Metric | What to Check |
|--------|--------------|
| `millis` | Total execution time — flag >100ms for optimization |
| `docsExamined` | Should be close to `docsReturned` |
| `keysExamined` | High keys with low docs = inefficient index |
| `COLLSCAN` | Collection scan — needs index |
| `IXSCAN` | Index scan — check if correct index |
| `nReturned` | Compare to `docsExamined` ratio |

**Red Flags:**
- `docsExamined >> docsReturned` (scanning too many docs)
- `SORT_KEY_GENERATOR` in plan (in-memory sort, add sort index)
- `hasSortStage: true` with large result set

---

## Index Recommendations

**Basic Template:**
```js
// Frequently filtered field
{ field: 1 }

// Filter + sort pattern
{ filterField: 1, sortField: -1 }

// Compound for covered query
{ userId: 1, status: 1, createdAt: -1 }
```

**Partial Indexes:**
```js
// Only index active documents
db.collection.createIndex(
  { email: 1 },
  { partialFilterExpression: { status: 'active' } }
)
```

**TTL Indexes:**
```js
// Auto-expire documents
db.sessions.createIndex(
  { createdAt: 1 },
  { expireAfterSeconds: 86400 }
)
```

---

## Review Output Format

### 🔴 Performance Blocking
- COLLSCAN on production collection
- N+1 query patterns (loop with DB call inside)
- Missing index on high-cardinality filter field

### 🟡 Performance Suggestions
- Pipeline stage reordering for efficiency
- Consider denormalization for hot read path
- Add compound index for common query pattern

### 🟢 Performance Positives
- Proper index coverage
- Cursor-based pagination
- Atomic update operators

---

## Quick Commands

```bash
# Explain query
db.collection.find({...}).explain("executionStats")

# Current operations
db.currentOp({ "active": true, "secs_running": { "$gt": 1 } })

# Index stats
db.collection.aggregate([{ $indexStats: {} }])

# Collection stats
db.collection.stats()
```
