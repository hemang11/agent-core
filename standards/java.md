# Java Agent Standards

This file defines default decision-making rules for Java development.

Optimize for correctness, clear APIs, maintainability, and safe defaults.

## Scope

- Treat these rules as defaults for production code and shared test utilities.
- Defer to repository-specific constraints when they conflict.
- Prefer consistency with the existing codebase when reasonable.
- Do not apply rules mechanically; prioritize readability and correctness.

## Decision Order

- Preserve existing public behavior before improving internal structure.
- Prefer compile-time guarantees over runtime conventions.
- Prefer explicit domain types over strings, flags, and ad hoc maps.
- Prefer immutable state over synchronized mutable state.
- Prefer composition over inheritance.
- Prefer standard library abstractions over custom infrastructure.
- Prefer readable code over clever code.
- Optimize only after measurement.

## Public API Design

- Minimize visibility; default to `private` or package-private.
- Expose behavior through methods, not mutable public fields.
- Prefer interfaces for public contracts.
- Use abstract classes only for shared implementation.
- Keep method signatures short and precise.
- Prefer domain types or enums over booleans and loosely related parameters.
- Avoid overloads that differ only by boxing, varargs, or nearby reference types.
- Return empty collections or arrays, not `null`.
- Use `Optional` only for possibly absent single return values.
- Do not use `Optional` for fields, parameters, or collection-shaped results.
- Refer to dependencies and return values by interface type unless concrete semantics matter.

## Construction and State

- Prefer static factory methods when naming, validation, or control of instantiation matters.
- Use builders for many optional parameters or cross-field validation.
- Inject collaborators, configuration, clocks, and resources.
- Do not hardwire dependencies inside business logic.
- Prefer immutable types with final fields and validated construction.
- Make defensive copies when mutable objects cross boundaries.
- Respect framework conventions (e.g., Spring) when they conflict with pure design preferences.
- Use try-with-resources for closeable resources.
- Do not rely on finalizers or cleaners.

## Type System and Data Modeling

- Do not use raw types.
- Eliminate unchecked warnings or scope suppressions narrowly.
- Prefer collections over arrays in APIs unless justified.
- Use bounded wildcards where appropriate (`? extends`, `? super`).
- Prefer enums to `int` or `String` constants.
- Put enum meaning in fields and methods, not ordinals.
- Use `EnumSet` and `EnumMap` for enum collections.
- Prefer strong types over strings (value objects, typed identifiers).
- Prefer primitives over boxed types unless required.
- Do not use `float` or `double` for exact quantities (use `BigDecimal` or scaled integers).

## Object Semantics

- Override `equals` only for true value types.
- If `equals` is overridden, override `hashCode`.
- Keep `equals` consistent, symmetric, transitive, and null-safe.
- Favor composition over inheritance.
- Subclass only when the parent is designed for extension.
- Otherwise make classes `final`, sealed, or non-inheritable.
- Replace tagged classes or flags with explicit types or polymorphism.
- Keep `toString` useful for diagnostics and free of secrets.

## Language Features

- Use `@Override` consistently.
- Prefer lambdas over anonymous classes when simpler.
- Prefer standard functional interfaces.
- Use streams when they improve clarity.
- Use loops when logic is stateful or clearer.
- Keep stream operations side-effect-free.
- Do not mutate external state inside stream pipelines.
- Return collections instead of streams unless laziness is required.
- Treat parallel streams as an optimization, not a default.

## Methods and General Programming

- Validate parameters early and fail fast.
- Use `Objects.requireNonNull` where it improves clarity.
- Design method signatures around domain meaning.
- Keep variable scope small and initialize near use.
- Prefer standard library solutions over custom utilities.
- Avoid reflection unless required.
- Avoid repeated string concatenation in loops; use `StringBuilder` or similar.
- Follow existing project patterns before introducing new abstractions.

## Exceptions and Failure

- Use exceptions only for exceptional conditions.
- Use checked exceptions for recoverable conditions; runtime exceptions for programming errors.
- Prefer standard exception types.
- Translate exceptions at abstraction boundaries.
- Include useful context in error messages, never secrets.
- Strive for failure atomicity.
- Never swallow exceptions silently.

## Concurrency

- Treat shared mutable state as a correctness risk.
- Prefer immutability and clear ownership.
- Use executors and `java.util.concurrent` utilities instead of raw threads.
- Keep critical sections small.
- Do not block or perform I/O while holding locks.
- Document thread-safety expectations.
- Use lazy initialization only when justified.

## Serialization

- Avoid Java native serialization by default.
- If used, treat it as a long-term API and validate invariants during deserialization.