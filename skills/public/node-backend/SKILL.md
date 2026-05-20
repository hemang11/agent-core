---
name: node-backend
description: >
  Review Node.js/Express backend code for error handling, async patterns, middleware, and
  production readiness. Use this skill when reviewing server-side JavaScript/TypeScript code,
  API routes, middleware chains, database connection handling, or background job processing.
  Also trigger when user asks about Node.js best practices, async/await patterns, or Express
  middleware issues.
---

# Node.js Backend Review Skill

Production-ready patterns for Node.js/Express applications.

---

## Scope

- Express/Fastify route handlers
- Middleware chains
- Database connection management
- Background jobs and workers
- Error handling and logging
- Process lifecycle and graceful shutdown

---

## Review Checklist

### 1. Error Handling

**Every async route needs error boundaries:**

```js
// ❌ Bad: unhandled rejection crashes process
app.get('/users/:id', async (req, res) => {
  const user = await User.findById(req.params.id);
  res.json(user);
});

// ✅ Good: explicit error handling
app.get('/users/:id', async (req, res, next) => {
  try {
    const user = await User.findById(req.params.id);
    if (!user) return res.status(404).json({ error: 'User not found' });
    res.json(user);
  } catch (err) {
    next(err);
  }
});

// ✅ Better: async wrapper utility
const asyncHandler = (fn) => (req, res, next) =>
  Promise.resolve(fn(req, res, next)).catch(next);

app.get('/users/:id', asyncHandler(async (req, res) => {
  const user = await User.findById(req.params.id);
  if (!user) return res.status(404).json({ error: 'User not found' });
  res.json(user);
}));
```

**Error middleware:**
```js
// Must be last middleware
app.use((err, req, res, next) => {
  logger.error({ err, reqId: req.id, path: req.path });
  
  // Don't leak stack traces in production
  const message = process.env.NODE_ENV === 'production' 
    ? 'Internal server error' 
    : err.message;
    
  res.status(err.status || 500).json({ error: message });
});
```

### 2. Async Patterns

**Promise Handling:**
```js
// ❌ Bad: sequential when parallel is possible
const user = await User.findById(userId);
const orders = await Order.find({ userId });
const notifications = await Notification.find({ userId });

// ✅ Good: parallel
const [user, orders, notifications] = await Promise.all([
  User.findById(userId),
  Order.find({ userId }),
  Notification.find({ userId }),
]);
```

**Avoid floating promises:**
```js
// ❌ Bad: no await, no catch
sendEmail(user.email, template);

// ✅ Good: fire-and-forget with error handling
sendEmail(user.email, template).catch(err => {
  logger.error('Email send failed', { err, userId: user.id });
});

// ✅ Better: queue for background processing
await emailQueue.add({ userId: user.id, template });
```

**Timeout protection:**
```js
// External API calls need timeouts
const response = await axios.get(url, { timeout: 5000 });

// Or use AbortController
const controller = new AbortController();
const timeoutId = setTimeout(() => controller.abort(), 5000);
try {
  const response = await fetch(url, { signal: controller.signal });
} finally {
  clearTimeout(timeoutId);
}
```

### 3. Connection Management

**Database:**
```js
// ❌ Bad: connection per request
app.get('/users', async (req, res) => {
  const db = await MongoClient.connect(uri);
  // ...
  db.close();
});

// ✅ Good: connection pool at startup
let db;
async function initDb() {
  const client = await MongoClient.connect(uri, {
    maxPoolSize: 10,
    minPoolSize: 2,
  });
  db = client.db();
}
```

**Redis/Cache:**
```js
// Connection with reconnection logic
const redis = new Redis({
  retryDelayOnFailover: 100,
  maxRetriesPerRequest: 3,
  reconnectOnError: (err) => err.message.includes('READONLY'),
});

redis.on('error', (err) => logger.error('Redis error', { err }));
```

### 4. Request Lifecycle

**Input Validation:**
```js
// Validate early, fail fast
import { z } from 'zod';

const CreateOrderSchema = z.object({
  productId: z.string().uuid(),
  quantity: z.number().int().positive().max(100),
  shippingAddress: z.object({
    street: z.string().min(1),
    city: z.string().min(1),
    zip: z.string().regex(/^\d{6}$/),
  }),
});

app.post('/orders', asyncHandler(async (req, res) => {
  const data = CreateOrderSchema.parse(req.body); // throws on invalid
  // ...
}));
```

**Request Context:**
```js
// Propagate request ID for tracing
app.use((req, res, next) => {
  req.id = req.headers['x-request-id'] || crypto.randomUUID();
  res.setHeader('x-request-id', req.id);
  next();
});
```

### 5. Process Management

**Graceful Shutdown:**
```js
const server = app.listen(PORT);

const shutdown = async (signal) => {
  logger.info(`${signal} received, shutting down gracefully`);
  
  // Stop accepting new requests
  server.close(async () => {
    // Close database connections
    await mongoose.connection.close();
    await redis.quit();
    
    logger.info('Graceful shutdown complete');
    process.exit(0);
  });
  
  // Force exit if graceful fails
  setTimeout(() => {
    logger.error('Forced shutdown after timeout');
    process.exit(1);
  }, 30000);
};

process.on('SIGTERM', () => shutdown('SIGTERM'));
process.on('SIGINT', () => shutdown('SIGINT'));
```

**Unhandled Rejection:**
```js
process.on('unhandledRejection', (reason, promise) => {
  logger.error('Unhandled Rejection', { reason });
  // In production, consider graceful shutdown
});

process.on('uncaughtException', (err) => {
  logger.error('Uncaught Exception', { err });
  // Always exit on uncaught exception
  process.exit(1);
});
```

### 6. Middleware Order

**Correct ordering:**
1. Request ID / tracing
2. Security headers (helmet)
3. CORS
4. Body parsing
5. Authentication
6. Rate limiting
7. Route handlers
8. 404 handler
9. Error handler

```js
app.use(requestId);
app.use(helmet());
app.use(cors(corsOptions));
app.use(express.json({ limit: '1mb' }));
app.use(authenticate);
app.use(rateLimit);

// Routes
app.use('/api/v1', apiRouter);

// 404 - must be after routes
app.use((req, res) => res.status(404).json({ error: 'Not found' }));

// Error handler - must be last
app.use(errorHandler);
```

---

## Review Output Format

### 🔴 Blocking Issues
- Unhandled promise rejections
- Missing error middleware
- No request timeout on external calls
- Connection leaks

### 🟡 Suggestions
- Sequential queries that could be parallel
- Missing graceful shutdown
- Verbose error responses in production

### 🟢 Positives
- Proper async/await patterns
- Input validation
- Structured logging

---

## Quick Checks

| Pattern | ✅ Good | ❌ Bad |
|---------|---------|--------|
| Async routes | try/catch or asyncHandler | bare async |
| External calls | timeout + retry | fire and forget |
| Connections | pool + startup init | per-request |
| Errors | logged + sanitized response | stack trace in response |
| Shutdown | SIGTERM handler | none |
