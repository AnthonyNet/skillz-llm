# BE review checklist (CyberScore Symfony API)

Sources of truth — read only what the diff touches; this file only adds the review questions:
- `.claude/skills/cyberscore-code-quality/SKILL.md` — patterns reviews repeatedly flag, § PR Checklist.
- `docs/architecture/backend.md` § API pattern, § Multi-tenancy, § Auth, § Doctrine & migrations, § Worker-mode safety (§ CSV import/export, § Rate limiting when touched).
- `.claude/CLAUDE.md` § Non-negotiable rules.

The preflight already reported tests by name, PHPStan baseline growth, migration `down()`, new dependencies and leftovers — don't redo them. Answer each question for the changed files; skip what doesn't apply; cite `file:line` at HEAD.

1. **Tenant isolation (security)** — every query on tenant data takes `Tenant $tenant` and builds on `createQueryBuilderForNonDeletedWithTenant()`; no `find()` / `findBy([])` / `findAll()` on a tenant entity; a cross-tenant read only through an explicitly named method; the Provider enforces the scope.
2. **Authorization** — every new or changed operation checks a permission through the `Shared/Api` base classes; the only documented exception is the tenant logo GET.
3. **API shape** — DTO + Provider + Processor on the `Shared/Api` abstract bases, never FormType; thin Provider/Processor, logic in a Service, response via a Mapper; errors via `ApiShowErrorMessageException`; every operation documented in OpenAPI.
4. **Worker mode** — no per-request state on a service property; memoization only behind `ResetInterface` and keyed by tenant/user; no mutable `static`; no `spl_object_id` keys across a flush.
5. **Doctrine** — every partial unique index on a soft-deletable table has `WHERE deleted_at IS NULL`; bulk lookup before entity loops (no N+1); list filters pushed into the query; a migration is safe on existing rows (backfill before NOT NULL, triggers) and its `down()` rolls back, or says why it can't.
6. **Validation** — explicit guard before `tryFrom()`; `Assert\Expression` clauses parenthesized; boundary values clamped, not null; required vs nullable matches the OpenAPI contract the FE client is generated from.
7. **Contract ripple** — a changed DTO, enum or endpoint: orval client regenerated and committed, FE consumers updated (`git grep` the generated hook or type), new messages translated in cs + en.
8. **Errors and logs** — exception and log messages carry entity UUIDs; 404 / 403 / 422 semantics match the base classes; no caught exception that should roll the transaction back.
9. **Tests** — tests mirror `src/src/` under `src/tests/`; integration tests cover tenant scoping and permissions of new endpoints (MR CI runs unit tests only — say when integration tests were not run). Unit tests mock only boundaries (repositories, `ClockInterface`, HTTP clients), never the class under test; each test fails when the behaviour it names breaks.
10. **Dead code** — unused code outside the MR's scope is reported, never proposed for deletion; new code never calls it.
11. **Shared-code ripple** — a changed base class, trait, interface, shared service or mapper: list every subclass and user (`git grep -n <Name> <head> -- src/src`) and state the effect on each: status codes (404 vs 422), validation, events, serialized shape.
12. **Nearest pattern** — name the closest sibling of each new provider, mapper, service, repository method or migration in another module and compare its conventions: value objects, not associative arrays, across class boundaries; injected `ClockInterface`, not `new \DateTimeImmutable()`; `Webmozart\Assert\Assert`, not `\assert()`; query parameters through `FilterParser`; a timestamp converted to the app time zone (`AppTimeZone`) before it reaches DQL. A deviation has a stated reason; code copied from a sibling has every detail adapted.
