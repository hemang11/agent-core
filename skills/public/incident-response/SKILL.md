---
name: incident-response
description: >
  Guide incident response for production issues and outages.
  Trigger on: "production issue", "site down", "incident", "outage", "on-call",
  "postmortem", "RCA", "root cause analysis", "service degraded", "error spike",
  or when discussing incident management, runbooks, or escalation procedures.
  Also use when asked to write or review postmortems. Critical for fintech
  applications where downtime impacts transactions and compliance.
---

# Incident Response

Structured approach to handling production incidents. Priority: restore service, then investigate.

---

## Severity Levels

| Level | Definition | Response Time | Examples |
|-------|------------|---------------|----------|
| SEV1 | Complete outage, data loss risk | Immediate, all-hands | Payment processing down, data breach |
| SEV2 | Major degradation, many users affected | <15 min | Slow transactions, partial outage |
| SEV3 | Minor degradation, workaround exists | <1 hour | Non-critical feature broken |
| SEV4 | Low impact, cosmetic | Next business day | UI glitch, minor bug |

---

## Incident Commander Checklist

### Phase 1: Assess (0-5 min)
- [ ] Confirm the incident (not false alarm)
- [ ] Assign severity level
- [ ] Open incident channel (Slack/Teams)
- [ ] Notify stakeholders based on severity
- [ ] Start incident timeline document

### Phase 2: Triage (5-15 min)
- [ ] Identify affected services/regions
- [ ] Check recent deployments (rollback candidate?)
- [ ] Review error logs, metrics, alerts
- [ ] Assign investigation tracks to team members
- [ ] Communicate status externally if user-facing

### Phase 3: Mitigate (ongoing)
- [ ] Apply immediate fix or workaround
- [ ] Validate fix in production
- [ ] Monitor for regression
- [ ] Update stakeholders on resolution
- [ ] Scale down response if stabilized

### Phase 4: Close (after resolution)
- [ ] Confirm all systems normal
- [ ] Document timeline and actions
- [ ] Schedule postmortem (within 48h for SEV1-2)
- [ ] Close incident channel
- [ ] Update status page

---

## Quick Diagnostic Commands

### Node.js/Express
```bash
# Check application logs
kubectl logs -l app=api-service --tail=100 -f

# Recent errors in logs
kubectl logs -l app=api-service | grep -i error | tail -50

# Check pod status
kubectl get pods -l app=api-service

# Restart pods (if needed)
kubectl rollout restart deployment/api-service
```

### MongoDB
```javascript
// Current operations (look for long-running)
db.currentOp({ "active": true, "secs_running": { "$gt": 5 } })

// Recent slow queries
db.system.profile.find().sort({ ts: -1 }).limit(10)

// Connection count
db.serverStatus().connections

// Lock status
db.serverStatus().globalLock
```

### AWS
```bash
# Recent Lambda errors
aws logs filter-log-events --log-group-name /aws/lambda/my-function \
  --filter-pattern "ERROR" --start-time $(date -d '1 hour ago' +%s000)

# ECS service status
aws ecs describe-services --cluster my-cluster --services my-service

# Check ALB target health
aws elbv2 describe-target-health --target-group-arn <arn>
```

### General
```bash
# DNS resolution
dig api.incredmoney.com

# SSL certificate check
echo | openssl s_client -connect api.incredmoney.com:443 2>/dev/null | openssl x509 -noout -dates

# HTTP health check
curl -I https://api.incredmoney.com/health
```

---

## Common Incident Patterns

### Error Rate Spike
1. Check recent deployments → rollback if correlated
2. Review error logs for specific exception
3. Check downstream dependencies (third-party APIs, DB)
4. Verify rate limits not exceeded
5. Check for traffic spike (DDoS, viral load)

### Latency Increase
1. Check database query times
2. Review connection pool usage
3. Check CPU/memory on application servers
4. Verify cache hit rates
5. Check network latency to dependencies

### Memory/CPU Exhaustion
1. Identify the process consuming resources
2. Check for memory leaks (heap dump if needed)
3. Review recent code changes for loops, large allocations
4. Scale horizontally if immediate relief needed
5. Restart affected instances

### Database Connection Issues
1. Check connection pool exhaustion
2. Verify database server health
3. Check for long-running transactions blocking connections
4. Review connection timeout settings
5. Check network between app and database

---

## Communication Templates

### Internal Update (Slack)
```
🔴 **INCIDENT UPDATE** - SEV{n} - {service}

**Status**: Investigating | Identified | Mitigating | Resolved
**Impact**: {what's broken, who's affected}
**Current action**: {what we're doing now}
**ETA**: {if known}

Next update in {time} or sooner if status changes.
```

### External Update (Status Page)
```
**Investigating: {Service} Performance Issues**

We are currently investigating {brief description of impact}.

Some users may experience {symptoms}.

We will provide updates as we learn more.
```

---

## Rollback Decision Tree

```
Is the incident correlated with a recent deployment?
├─ YES
│   ├─ Was the deployment <4 hours ago?
│   │   ├─ YES → Rollback immediately
│   │   └─ NO → Rollback if root cause unclear after 15 min
│   └─ Is rollback safe (no irreversible migrations)?
│       ├─ YES → Rollback
│       └─ NO → Forward-fix or manual data remediation
└─ NO → Continue investigation
```

---

## Postmortem Template

```markdown
# Incident Postmortem: {Title}

**Date**: YYYY-MM-DD
**Duration**: X hours Y minutes
**Severity**: SEV{n}
**Authors**: {names}

## Summary
One paragraph describing what happened and impact.

## Impact
- Users affected: {number or percentage}
- Revenue impact: {if applicable}
- Data impact: {if applicable}
- SLA impact: {if applicable}

## Timeline
| Time (UTC) | Event |
|------------|-------|
| HH:MM | First alert triggered |
| HH:MM | Incident declared |
| HH:MM | Root cause identified |
| HH:MM | Mitigation applied |
| HH:MM | Service restored |
| HH:MM | Incident closed |

## Root Cause
What was the underlying cause?

## Resolution
What fixed the immediate problem?

## Lessons Learned
### What went well
- 

### What went poorly
- 

### Where we got lucky
- 

## Action Items
| Action | Owner | Due Date | Status |
|--------|-------|----------|--------|
| {action} | {name} | YYYY-MM-DD | Open |

## Detection
How was the incident detected? Could we detect it faster?

## Prevention
How do we prevent this class of incident in the future?
```

---

## Fintech-Specific Considerations

### Transaction Safety
- Pause problematic transaction types if needed
- Ensure idempotency prevents duplicate charges
- Document any manual intervention for audit

### Regulatory
- Log all incident actions for compliance
- Report outages per regulatory requirements
- Preserve evidence if fraud suspected

### Customer Communication
- Proactive notification for transaction failures
- Clear guidance on retry timing
- Compensation process if warranted
