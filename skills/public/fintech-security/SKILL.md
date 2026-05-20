---
name: fintech-security
description: >
  Security-focused review for fintech codebases handling payments, KYC, banking integrations,
  and sensitive financial data. Use this skill when reviewing code that touches payment gateways,
  bank APIs, user financial data, transaction processing, or compliance-sensitive flows. Also
  trigger when the user mentions PCI-DSS, KYC, AML, RBI guidelines, or asks about securing
  financial APIs or handling sensitive user data.
---

# Fintech Security Skill

Security review checklist for fintech code handling payments, banking integrations, and user financial data.

---

## Scope

Apply when code involves:
- Payment gateway integrations (Razorpay, PayU, HDFC, etc.)
- Bank account / UPI / NEFT / RTGS flows
- KYC provider integrations
- User financial data (PAN, Aadhaar, bank details)
- Transaction processing and settlement
- Partner/broker API integrations
- Investment and trading operations

---

## Security Checklist

### 1. Data Handling

**PII & Financial Data:**
- No PAN, Aadhaar, bank account numbers logged in plaintext
- Mask sensitive fields in logs: show only last 4 digits
- Encrypt at rest: user financial documents, KYC data
- Encrypt in transit: TLS 1.2+ for all external APIs

**Database:**
- No raw financial data in query logs (MongoDB profiler)
- Sensitive fields encrypted at application layer before storage
- Audit trail for who accessed/modified financial records

```js
// ❌ Bad
logger.info(`Processing payment for PAN: ${user.pan}`);

// ✅ Good
logger.info(`Processing payment for PAN: ****${user.pan.slice(-4)}`);
```

### 2. Payment Gateway Integration

**Request Integrity:**
- Verify webhook signatures — never trust unsigned callbacks
- Validate callback source IPs if gateway provides whitelist
- Idempotency keys on all payment creation requests
- Validate amount in callback matches original request

**Common Vulnerabilities:**
- Double-spend: Check if order already fulfilled before crediting
- Race conditions: Use DB transactions or distributed locks
- Replay attacks: One-time-use tokens, timestamp validation

```js
// ❌ Bad: No idempotency
const payment = await razorpay.orders.create({ amount, currency });

// ✅ Good: Idempotent
const payment = await razorpay.orders.create({
  amount,
  currency,
  receipt: `order_${orderId}`, // idempotency key
});
```

### 3. API Security

**Authentication:**
- API keys rotated periodically, not hardcoded
- Partner credentials in secrets manager (AWS Secrets Manager, Vault)
- Separate credentials for staging vs production
- JWT validation: check `exp`, `iss`, `aud` claims

**Authorization:**
- Verify user owns the resource (userId matches session)
- No IDOR: Can't access another user's transactions by guessing ID
- Rate limit sensitive endpoints (OTP, login, payment initiation)

**Input Validation:**
- Validate amount is positive, within allowed range
- Validate currency codes against allowed list
- Sanitize UPI IDs, account numbers format

### 4. Transaction Integrity

**Atomicity:**
- Use database transactions for multi-step operations
- Compensation/rollback logic for failed partial operations
- Saga pattern for distributed transactions (order service → payment service → settlement)

**Reconciliation:**
- Log transaction IDs from both sides (internal + gateway)
- Support for manual reconciliation when discrepancies occur
- Audit logs immutable and retained per compliance requirements

```js
// ❌ Bad: Non-atomic
await Order.updateOne({ _id: orderId }, { status: 'paid' });
await Wallet.updateOne({ userId }, { $inc: { balance: amount } });

// ✅ Good: Atomic with session
const session = await mongoose.startSession();
session.startTransaction();
try {
  await Order.updateOne({ _id: orderId }, { status: 'paid' }, { session });
  await Wallet.updateOne({ userId }, { $inc: { balance: amount } }, { session });
  await session.commitTransaction();
} catch (e) {
  await session.abortTransaction();
  throw e;
} finally {
  session.endSession();
}
```

### 5. Compliance (India-specific)

**RBI Guidelines:**
- No storage of full card numbers (PCI-DSS)
- Two-factor authentication for transactions above threshold
- Cooling-off period for new beneficiaries where required
- Transaction limits enforced server-side

**KYC/AML:**
- KYC status checked before allowing transactions
- Suspicious activity flagging and reporting
- Audit trail for compliance reviews

**Data Localization:**
- Payment data stored in India (AWS Mumbai, etc.)
- Cross-border data transfer only with proper consent and compliance

---

## Review Output Format

### 🔴 Security Blocking
Must fix: secrets exposure, missing auth checks, SQL/NoSQL injection, unvalidated callbacks.

### 🟡 Security Concerns
Should fix: missing rate limits, weak input validation, verbose error messages, logging sensitive data.

### 🟢 Security Positives
Well-implemented: proper encryption, idempotency, webhook verification, audit logging.

---

## Quick Reference

| Risk | Check |
|------|-------|
| Secrets | Not in code, environment/vault only |
| Webhooks | Signature verified, IP checked |
| Idempotency | Receipt/key on payment creation |
| Double-spend | Order state checked before fulfillment |
| IDOR | userId verified on resource access |
| Logging | Sensitive fields masked |
| Transactions | Atomic operations with rollback |
| Rate limits | Sensitive endpoints protected |
