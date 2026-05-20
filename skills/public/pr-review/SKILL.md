---
name: pr-review
description: >
  Perform thorough, structured pull request code reviews focused on JavaScript and TypeScript
  codebases. Use this skill whenever a user asks to review a PR, diff, patch, or set of code
  changes — even if they just say "can you look at this diff", "review my changes", "what do
  you think of this PR", or pastes JS/TS code and asks for feedback. Also trigger when the user
  wants a pre-merge checklist or asks how to improve code they're about to submit. Prioritizes
  code quality & best practices, security vulnerabilities, performance issues, and test coverage.
---

# PR Review Skill (JavaScript / TypeScript)

Conduct professional, actionable PR reviews focused on JS/TS codebases. Be a collaborative reviewer, not a gatekeeper. Prioritize clearly, explain the *why*, and praise good work.

---

## Review Structure

Always use these sections (omit any that are empty):

### 1. Summary
One paragraph: what the PR does, what it changes, overall impression.

### 2. 🔴 Blocking Issues
Must fix before merging: security holes, data loss, broken logic, type unsafety, crashes.

### 3. 🟡 Suggestions (Non-blocking)
Worth considering: naming, simplification, perf micro-optimizations, style drift.

### 4. 🟢 Positives
Highlight what's done well — good patterns, clean abstractions, well-named things.

### 5. ❓ Questions
Needs author clarification before you can assess it.

### 6. Verdict
✅ **Approve** | 🔁 **Request Changes** | 💬 **Comment (needs discussion)**

---

## What to Check

### Code Quality & Best Practices (JS/TS)

**TypeScript:**
- Avoid `any` — use `unknown`, generics, or proper types
- Are return types explicit on exported functions?
- Prefer `interface` for object shapes; `type` for unions/intersections/aliases
- Proper use of `readonly`, `const assertions`, and `satisfies`
- No unnecessary type casting (`as SomeType`) that bypasses the type system
- Enums vs. string unions — is the choice consistent with the codebase?

**JavaScript/General:**
- Prefer `const` > `let` > `var`; flag misuse of `var`
- Avoid implicit coercion (`==` vs `===`, falsy checks on numbers)
- Destructuring and spread used idiomatically
- No mutation of function arguments unless intentional and documented
- Async/await used consistently; no mixing with `.then()` chains without reason
- `Promise.all` / `Promise.allSettled` for concurrent work instead of sequential awaits
- No floating promises (unhandled async calls)

**React (if applicable):**
- Hook rules followed (no conditional hooks)
- `useEffect` dependencies array is correct and complete
- Keys in lists are stable and unique (not array index)
- Are expensive computations wrapped in `useMemo`/`useCallback` appropriately?
- Prop drilling vs. context vs. state management — right tool for the job?
- Component is doing one thing; split if it's doing too much

**Naming & Structure:**
- Functions/variables named for what they *do*, not *how*
- No magic numbers or strings — use named constants or enums
- Files and exports organized consistently with the rest of the codebase
- Dead code, commented-out blocks, and debug logs removed

---

### Security (JS/TS specific)

- **XSS**: No `dangerouslySetInnerHTML`, `innerHTML`, or `eval()` with user input
- **Injection**: Template literals in SQL/shell/HTML contexts — parameterized?
- **CSRF**: State-mutating endpoints protected?
- **Secrets**: No API keys, tokens, or credentials in source; check `.env` usage
- **Prototype pollution**: `Object.assign({}, userInput)` or lodash merge with untrusted data
- **Dependency risks**: New `npm install`ed packages — are they maintained and minimal?
- **Auth checks**: Are protected routes/functions actually gated? Are JWT claims validated?
- **`JSON.parse`** on untrusted input — wrapped in try/catch?
- **`window.location`** or redirect targets using user input (open redirect)?

---

### Performance (JS/TS specific)

- **Re-renders**: In React, are unnecessary re-renders introduced? Check memo boundaries.
- **Bundle size**: New heavy imports? Could they be dynamically imported (`import()`)?
- **Memory leaks**: Event listeners, subscriptions, timers — cleaned up in `useEffect` return / `componentWillUnmount`?
- **N+1 patterns**: Loops that trigger async calls sequentially when they could be batched
- **Expensive operations in render**: Heavy computation in component body or render path
- **Debounce/throttle**: User input triggers (search, resize, scroll) — rate-limited?
- **Large arrays**: `.find()` / `.filter()` on huge arrays in hot paths — consider `Map`/`Set` lookups


---

## Comment Format

**[File: `path/to/file.ts`, Line X]** (when applicable)
> **Issue**: What's wrong
> **Why**: Impact or risk
> **Fix**: Concrete suggestion

Use before/after code blocks for clarity:

```ts
// ❌ Before
const data = await Promise.resolve(items.map(id => fetchItem(id)));

// ✅ After
const data = await Promise.all(items.map(id => fetchItem(id)));
```

---

## Tone

- Suggestions: "consider", "this could be simplified by..."
- Blocking issues: "this will cause...", "this could expose..."
- Never personal — comment on the code, not the author

---

## Partial Diffs / Missing Context

1. Review what you can see
2. State your assumptions explicitly
3. Give conditional feedback: "if X is true, then..."
4. Put open questions in the ❓ section — don't block on unknowns
