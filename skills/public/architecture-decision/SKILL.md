---
name: architecture-decision
description: >
  Help make and document architecture decisions using ADR format and trade-off analysis.
  Trigger on: "should we use X or Y", "architecture decision", "ADR", "design decision",
  "trade-offs between", "which approach should we take", "system design", or when discussing
  technology choices, infrastructure decisions, or comparing implementation approaches.
  Also use when asked to document decisions or create technical RFCs. Essential for team
  leads making decisions that affect multiple developers or long-term maintainability.
---

# Architecture Decision

Guide architecture decisions with structured analysis. Document decisions for future reference.

---

## Decision Framework

### 1. Problem Statement
- What problem are we solving?
- Why is a decision needed now?
- What are the constraints (time, budget, team skills)?

### 2. Options Analysis
For each option, evaluate:
- **Pros**: Benefits, strengths
- **Cons**: Risks, weaknesses, costs
- **Fit**: How well does it match constraints?
- **Reversibility**: How hard to change later?

### 3. Recommendation
- Clear recommendation with rationale
- Conditions that would change the decision
- Migration path if applicable

### 4. ADR (Architecture Decision Record)
Document for posterity.

---

## ADR Template

```markdown
# ADR-{number}: {Title}

**Status**: Proposed | Accepted | Deprecated | Superseded by ADR-{n}
**Date**: YYYY-MM-DD
**Decision Makers**: Names

## Context
What is the issue that we're seeing that is motivating this decision?

## Decision
What is the change that we're proposing and/or doing?

## Consequences
What becomes easier or more difficult because of this change?

### Positive
- Benefit 1
- Benefit 2

### Negative
- Trade-off 1
- Trade-off 2

### Risks
- Risk 1 → Mitigation
- Risk 2 → Mitigation
```

---

## Common Decision Categories

### Database Selection
| Criteria | MongoDB | PostgreSQL | DynamoDB |
|----------|---------|------------|----------|
| Schema flexibility | ✅ High | ⚠️ Medium | ✅ High |
| ACID transactions | ⚠️ Limited | ✅ Full | ⚠️ Limited |
| Horizontal scale | ✅ Native | ⚠️ Complex | ✅ Native |
| Query flexibility | ✅ High | ✅ High | ❌ Limited |
| Ops complexity | ⚠️ Medium | ⚠️ Medium | ✅ Low |
| Cost at scale | ⚠️ Medium | ✅ Low | ❌ High |

### Queue/Message Broker
| Criteria | SQS | RabbitMQ | Kafka |
|----------|-----|----------|-------|
| Setup complexity | ✅ Low | ⚠️ Medium | ❌ High |
| Ordering guarantee | ⚠️ FIFO queues | ✅ Per queue | ✅ Per partition |
| Replay capability | ❌ No | ❌ No | ✅ Yes |
| Throughput | ⚠️ Medium | ⚠️ Medium | ✅ High |
| AWS integration | ✅ Native | ⚠️ Manual | ⚠️ MSK |

### Caching Strategy
| Criteria | Redis | Memcached | Application Cache |
|----------|-------|-----------|-------------------|
| Data structures | ✅ Rich | ❌ K/V only | ⚠️ Varies |
| Persistence | ✅ Optional | ❌ No | ⚠️ Process-bound |
| Cluster support | ✅ Native | ⚠️ Manual | N/A |
| Memory efficiency | ⚠️ Medium | ✅ High | ✅ High |
| Ops overhead | ⚠️ Medium | ✅ Low | ✅ None |

---

## Trade-off Analysis Framework

### CAP Theorem
- **Consistency**: Every read receives the most recent write
- **Availability**: Every request receives a response
- **Partition Tolerance**: System continues despite network failures

In distributed systems, you get 2 of 3:
- **CP**: MongoDB, Redis (with replication)
- **AP**: Cassandra, DynamoDB (eventual consistency)
- **CA**: Traditional RDBMS (single node)

### Build vs Buy
| Build | Buy |
|-------|-----|
| Full control | Faster to start |
| Custom fit | Proven at scale |
| Ongoing maintenance | Vendor lock-in |
| Team learning | Support available |

**Decision heuristic**: Build if core to competitive advantage; buy if commodity.

### Monolith vs Microservices
| Monolith | Microservices |
|----------|---------------|
| Simple deployment | Independent scaling |
| Easier debugging | Team autonomy |
| Lower latency | Fault isolation |
| Shared data model | Technology flexibility |

**Decision heuristic**: Start monolith, extract services when pain points emerge.

---

## MERN Stack Specific Decisions

### State Management (React)
| Option | When to Use |
|--------|-------------|
| useState/useReducer | Component-local state |
| Context | Theme, auth, small global state |
| Zustand/Jotai | Medium apps, simple global state |
| Redux Toolkit | Large apps, complex state, time-travel debugging |
| React Query/SWR | Server state (caching, sync, refetching) |

### API Layer
| Option | When to Use |
|--------|-------------|
| Express | Simple APIs, rapid prototyping |
| Fastify | Performance-critical, schema validation |
| NestJS | Enterprise patterns, large teams |
| tRPC | Type-safe, React-only frontend |

### Authentication
| Option | When to Use |
|--------|-------------|
| Session + cookies | Traditional web apps, same-domain |
| JWT | Mobile apps, microservices |
| OAuth2/OIDC | Third-party login, enterprise SSO |
| Passport.js | Multi-strategy, existing Express app |

---

## Decision Anti-Patterns

### ❌ Resume-Driven Development
Choosing tech because it looks good on a resume, not because it fits the problem.

### ❌ Hype-Driven Development
Adopting the latest framework without understanding trade-offs.

### ❌ Premature Optimization
Choosing complex solutions for hypothetical scale.

### ❌ Analysis Paralysis
Endless evaluation without shipping.

### ✅ Better Approach
- Start with boring, proven technology
- Document constraints and requirements first
- Set a decision deadline
- Plan for reversibility

---

## Questions to Ask

1. **What's the simplest solution that works?**
2. **What happens if this choice is wrong?**
3. **Can we reverse this decision in 6 months?**
4. **Does our team have the skills for this?**
5. **What's the operational burden?**
6. **How does this scale to 10x our current load?**
7. **What's the vendor/community support like?**
8. **Are we optimizing for the right thing?**

---

## AWS Service Selection (Quick Reference)

| Need | Service |
|------|---------|
| Compute (containers) | ECS Fargate, EKS |
| Compute (serverless) | Lambda |
| Database (relational) | RDS (PostgreSQL/MySQL), Aurora |
| Database (document) | DocumentDB, MongoDB Atlas |
| Cache | ElastiCache (Redis) |
| Queue | SQS, SNS |
| Event streaming | Kinesis, MSK (Kafka) |
| Object storage | S3 |
| CDN | CloudFront |
| Secrets | Secrets Manager, Parameter Store |
| Monitoring | CloudWatch, X-Ray |
