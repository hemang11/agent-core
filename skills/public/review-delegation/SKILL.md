---
name: review-delegation
description: >
  Help team leads delegate code reviews effectively and provide reviewer guidance.
  Trigger on: "who should review this", "assign reviewer", "review delegation",
  "PR assignment", "code review assignment", or when discussing review load balancing,
  reviewer matching, or review SLAs. Also use when creating review checklists for
  specific PR types or mentoring junior reviewers. Essential for engineering managers
  and tech leads managing multiple developers.
---

# Review Delegation

Optimize code review assignments for speed, quality, and team development.

---

## Reviewer Selection Criteria

### 1. Technical Fit
- **Domain expertise**: Who knows this part of the codebase?
- **Technology familiarity**: Framework, library, or pattern used?
- **Recent context**: Who reviewed similar PRs recently?

### 2. Development Goals
- **Skill building**: Junior needs exposure to this area?
- **Cross-training**: Reduce bus factor on critical code?
- **Mentorship pairing**: Senior + junior combo review?

### 3. Capacity
- **Current review load**: Who has bandwidth?
- **Availability**: OOO, meetings, deadlines?
- **PR size**: Match reviewer bandwidth to PR complexity

### 4. Independence
- **Conflict of interest**: Not the author's pair partner
- **Fresh eyes**: Didn't participate in design discussion?

---

## Assignment Matrix

| PR Type | Primary Reviewer | Secondary (Optional) |
|---------|------------------|---------------------|
| Feature (large) | Domain expert | Junior for learning |
| Feature (small) | Any available | — |
| Bug fix | Original author of code (if available) | — |
| Security-related | Security champion | Second senior |
| Infra/DevOps | DevOps owner | Backend familiar |
| Dependency update | Any senior | — |
| Refactor | Original author or domain expert | — |
| New pattern/architecture | Tech lead | Additional senior |

---

## Review Turnaround SLAs

| PR Size | Target First Response | Target Resolution |
|---------|----------------------|-------------------|
| XS (<50 lines) | 2 hours | Same day |
| S (50-200 lines) | 4 hours | Same day |
| M (200-500 lines) | 8 hours | 1-2 days |
| L (500-1000 lines) | 1 day | 2-3 days |
| XL (>1000 lines) | Suggest splitting | — |

**Blocked PRs**: Escalate if no response in 1.5× target time.

---

## Delegation Message Templates

### Standard Assignment
```
@{reviewer} — Could you review this PR?

**Context**: {brief description}
**Focus areas**: {specific concerns, if any}
**Urgency**: {standard | urgent | blocking}

ETA for first response: {date/time}
```

### Mentorship Assignment
```
@{junior} — This is a great learning opportunity for {topic}.
@{senior} — Could you do a secondary review and provide feedback on {junior}'s review?

**Learning goals**: {what junior should focus on}
**Senior guidance**: {what to watch for in junior's review}
```

### Urgent Assignment
```
🔴 **Urgent Review Needed**

@{reviewer1} @{reviewer2} — One of you please pick this up.

**Why urgent**: {reason}
**Deadline**: {time}
**Scope**: {what to focus on given time constraint}

First to respond takes it; other person can drop.
```

---

## Checklist Generator

Based on PR type, generate focused review checklist:

### Feature PR Checklist
- [ ] Requirements met per ticket/spec
- [ ] Tests cover happy path and key edge cases
- [ ] Error handling appropriate
- [ ] No regressions in existing functionality
- [ ] Documentation updated (if user-facing)
- [ ] No security concerns (input validation, auth checks)
- [ ] Performance acceptable

### Bug Fix Checklist
- [ ] Root cause addressed (not just symptoms)
- [ ] Test added that would have caught this bug
- [ ] No regressions introduced
- [ ] Related code checked for similar issues
- [ ] Post-mortem notes added (if production incident)

### Dependency Update Checklist
- [ ] Changelog reviewed for breaking changes
- [ ] Package from trusted source
- [ ] No new vulnerabilities (npm audit)
- [ ] Tests passing
- [ ] Bundle size impact acceptable

### Infrastructure/DevOps Checklist
- [ ] Rollback plan documented
- [ ] Monitoring/alerting in place
- [ ] Secret management correct
- [ ] Cost implications reviewed
- [ ] Environment parity maintained

---

## Review Quality Feedback

### For Reviewers (share when needed)

**Good review comments:**
- Explain *why*, not just *what*
- Distinguish blocking vs. nitpick
- Suggest specific alternatives
- Ask questions when unsure
- Praise good patterns

**Avoid:**
- "LGTM" with no substance on non-trivial PRs
- Style nitpicks when linters exist
- Passive aggressive tone
- Blocking on personal preference
- Reviewing only the diff (check the whole context)

### For Authors (share when needed)

**Good PR etiquette:**
- Keep PRs small (<500 lines ideally)
- Write clear descriptions
- Self-review before requesting
- Respond to comments same-day
- Don't force-push during review
- Say "addressed" vs "won't fix" clearly

---

## Load Balancing Queries

### Who has capacity?
```
Check:
1. Open PR reviews assigned per person
2. PRs waiting >24h for response
3. This week's review count vs. target
4. Upcoming OOO or deadlines
```

### Who needs more exposure?
```
Check:
1. Junior devs who haven't reviewed {area} recently
2. New team members needing codebase exposure
3. Devs who should learn from specific patterns in this PR
```

### Who's a bottleneck?
```
Check:
1. PRs with >2 day wait for specific reviewer
2. Reviewer with >5 open reviews
3. Domain owner with no backup
```

---

## Escalation Paths

| Situation | Action |
|-----------|--------|
| Reviewer unresponsive >1.5× SLA | Ping directly, offer to reassign |
| Reviewer consistently slow | 1:1 conversation, reduce load |
| Author/reviewer conflict | Mediate or bring in third reviewer |
| PR blocked on decision | Escalate to tech lead for decision |
| PR too large to review | Send back for splitting |
