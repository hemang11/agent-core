---
name: api-design
description: >
  Review REST API design for consistency, usability, and best practices. Use this skill when
  reviewing API route definitions, request/response schemas, error handling patterns, or
  API documentation. Also trigger when user asks about API versioning, pagination, error
  formats, or wants feedback on endpoint naming and HTTP method usage.
---

# API Design Review Skill

Review REST APIs for consistency, usability, and maintainability.

---

## Scope

- Endpoint naming and URL structure
- HTTP methods and status codes
- Request/response schemas
- Error handling
- Pagination, filtering, sorting
- Versioning
- Documentation

---

## URL Design

### Resource Naming

```
✅ Good: plural nouns, hierarchical
GET    /users
GET    /users/{id}
GET    /users/{id}/orders
POST   /users/{id}/orders
GET    /users/{id}/orders/{orderId}

❌ Bad: verbs, inconsistent pluralization
GET    /getUser/{id}
GET    /user/{id}/order
POST   /createOrder
```

### Hierarchy Guidelines

- Max 2-3 levels deep
- Resource belongs to parent → nest it
- Resource has independent identity → top-level with query param

```
// Nested: order always belongs to user
GET /users/{userId}/orders

// Top-level with filter: orders can be queried independently
GET /orders?userId={userId}
```

### Avoid

- Query params for resource identification: `/users?id=123`
- Verbs in URLs: `/users/create`, `/orders/getAll`
- Inconsistent casing: `/getUserOrders` vs `/user-orders`
- File extensions: `/users.json`

---

## HTTP Methods

| Method | Use Case | Idempotent | Safe |
|--------|----------|------------|------|
| GET | Retrieve resource(s) | ✅ | ✅ |
| POST | Create resource, trigger action | ❌ | ❌ |
| PUT | Full replacement | ✅ | ❌ |
| PATCH | Partial update | ❌* | ❌ |
| DELETE | Remove resource | ✅ | ❌ |

*PATCH can be idempotent depending on implementation

### Common Mistakes

```
// ❌ Bad: GET with side effects
GET /users/{id}/activate

// ✅ Good: POST for actions
POST /users/{id}/activate

// ❌ Bad: POST for retrieval
POST /users/search { "name": "John" }

// ✅ Good: GET with query params
GET /users?name=John

// Exception: Complex search may use POST
POST /users/search { "filters": [...], "facets": [...] }
```

---

## Status Codes

### Success

| Code | When |
|------|------|
| 200 OK | GET success, PUT/PATCH success with body |
| 201 Created | POST created resource |
| 204 No Content | DELETE success, PUT/PATCH success without body |

### Client Errors

| Code | When |
|------|------|
| 400 Bad Request | Malformed request, validation error |
| 401 Unauthorized | Missing or invalid authentication |
| 403 Forbidden | Authenticated but not authorized |
| 404 Not Found | Resource doesn't exist |
| 409 Conflict | Duplicate resource, state conflict |
| 422 Unprocessable Entity | Semantic validation error |
| 429 Too Many Requests | Rate limited |

### Server Errors

| Code | When |
|------|------|
| 500 Internal Server Error | Unexpected server failure |
| 502 Bad Gateway | Upstream service failure |
| 503 Service Unavailable | Temporary overload |
| 504 Gateway Timeout | Upstream timeout |

### Common Mistakes

```
// ❌ Bad: 200 with error body
{ "status": 200, "error": "User not found" }

// ✅ Good: proper status code
HTTP 404
{ "error": { "code": "USER_NOT_FOUND", "message": "User not found" } }

// ❌ Bad: 500 for client errors
HTTP 500 for validation failure

// ✅ Good: 400 or 422
HTTP 400
{ "error": { "code": "VALIDATION_ERROR", "details": [...] } }
```

---

## Error Response Format

### Consistent Structure

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed",
    "details": [
      {
        "field": "email",
        "code": "INVALID_FORMAT",
        "message": "Email must be a valid email address"
      },
      {
        "field": "quantity",
        "code": "OUT_OF_RANGE",
        "message": "Quantity must be between 1 and 100"
      }
    ],
    "requestId": "req_abc123"
  }
}
```

### Requirements

- Machine-readable `code` for client logic
- Human-readable `message` for display/logging
- `requestId` for support/debugging
- `details` array for multi-field errors
- Never expose stack traces in production

---

## Pagination

### Cursor-Based (Preferred)

```json
GET /orders?limit=20&cursor=eyJpZCI6MTIzfQ

{
  "data": [...],
  "pagination": {
    "hasMore": true,
    "nextCursor": "eyJpZCI6MTQzfQ"
  }
}
```

### Offset-Based (When Required)

```json
GET /orders?limit=20&offset=40

{
  "data": [...],
  "pagination": {
    "total": 150,
    "limit": 20,
    "offset": 40
  }
}
```

### Guidelines

- Default limit (e.g., 20)
- Max limit (e.g., 100)
- Cursor-based for real-time data, large datasets
- Offset-based when total count needed, small datasets

---

## Filtering & Sorting

### Query Parameters

```
GET /orders?status=pending&createdAt[gte]=2024-01-01
GET /orders?sort=-createdAt,+total
GET /orders?fields=id,status,total
```

### Complex Filters

```
// Simple: query params
GET /products?category=electronics&price[lte]=1000

// Complex: POST to search endpoint
POST /products/search
{
  "filters": {
    "category": { "in": ["electronics", "computers"] },
    "price": { "range": [100, 1000] }
  },
  "sort": [{ "field": "relevance", "order": "desc" }]
}
```

---

## Versioning

### URL Path (Recommended)

```
GET /v1/users
GET /v2/users
```

**Pros:** Explicit, cacheable, easy to route
**Cons:** URL changes

### Header-Based

```
GET /users
Accept: application/vnd.api+json; version=2
```

**Pros:** Clean URLs
**Cons:** Harder to test, cache, route

### Guidelines

- Document deprecation timeline
- Support N-1 version minimum
- Version changes for breaking changes only

---

## Request/Response Design

### Consistent Field Naming

```json
// ✅ camelCase (JavaScript/JSON convention)
{ "firstName": "John", "createdAt": "2024-01-01T00:00:00Z" }

// ❌ Mixed casing
{ "first_name": "John", "CreatedAt": "2024-01-01" }
```

### Dates

- ISO 8601 format: `2024-01-15T10:30:00Z`
- Include timezone (UTC preferred)
- Consistent across all endpoints

### IDs

- Opaque to clients (don't expose internal structure)
- UUIDs or prefixed IDs: `usr_abc123`, `ord_xyz789`

### Enums

```json
// ✅ String values
{ "status": "PENDING" }

// ❌ Magic numbers
{ "status": 1 }
```

---

## Review Output Format

### 🔴 API Design Issues
- Inconsistent URL structure
- Wrong HTTP methods (GET with side effects)
- Incorrect status codes
- Exposing internal errors

### 🟡 Suggestions
- Missing pagination
- Inconsistent naming convention
- No versioning strategy
- Undocumented endpoints

### 🟢 Positives
- Consistent resource naming
- Proper error structure
- Clear documentation

---

## Quick Checklist

| Aspect | Check |
|--------|-------|
| URLs | Plural nouns, max 3 levels, no verbs |
| Methods | GET=read, POST=create/action, PUT/PATCH=update, DELETE=remove |
| Status codes | 2xx success, 4xx client error, 5xx server error |
| Errors | Consistent structure, machine-readable codes, requestId |
| Pagination | Cursor or offset, default + max limits |
| Dates | ISO 8601 with timezone |
| Naming | camelCase, consistent across endpoints |
