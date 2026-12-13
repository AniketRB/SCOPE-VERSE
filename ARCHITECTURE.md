# SCOPE platform architecture

Status: target design and development notes. A React/Django local rebuild now exists alongside the original Flask/SQLite prototype; it is incomplete and has not been deployed. The Flask data has not been migrated. The React rebuild includes a preliminary quiz flow, points, challenge-based Momentum and apples, and basic admin export. The production infrastructure and remaining features below are still target design.

Current product decisions: SCOPE is the sole administrator for the first release. Institution names are labels for hosted events, and participating students may come from different institutions. Institution universes are future work. NEUTON Momentum counts completed challenge rounds, regardless of correctness; a missed eligible round resets it. A day with no eligible challenge does not itself reset it. Current calculation does not yet handle audience eligibility or overlapping schedule changes. One apple is proposed per day when all eligible challenges have been attempted; eligibility, time-window changes, and edge cases still need implementation and verification. Students sign in with a username and password; phone is required without registration verification and email is optional. Both SMS and email recovery remain to be implemented.

## Product direction

SCOPE is an independent learning and activity platform for individuals and, later, schools. People discover a public catalog, create a persistent learner profile, complete quizzes or games, receive points according to published rules, and view their activity history and progress. A learner can browse all public activities or filter by suggested level. Suggested level is a discovery aid, not permission to access content. School-private activities and records require explicit memberships and authorization.

The existing visual identity, layout, color palette, and approved interactions are design constraints throughout migration. The result of a game or quiz is feedback on that activity; it is not an IQ or ability diagnosis. Measuring intelligence would require validated instruments and appropriate expert oversight.

## Target stack

- **Web:** React with TypeScript and React Router framework mode on Vite. Render the public landing page for discovery and route the authenticated portal and admin interface within the same design system. Lazy-load games and activity editors to keep the initial app small. The previous minimal Vite build checked tool compatibility only, not scalability.
- **Backend:** Django with a versioned JSON API (Django REST Framework), domain services, a supported long-term-support release, and PostgreSQL. Django provides established authentication primitives, migrations, and administration building blocks; implement SCOPE-specific authoring and permissions explicitly. Use OpenAPI to define and check contracts.
- **Data:** managed PostgreSQL is the source of truth. Use object storage and a CDN for activity assets; use Redis for caching and queue support, never as the sole durable record of points, tasks, or results. Use a worker system such as Celery for email and background jobs. Introduce Redis and workers as required; no microservices initially.
- **Operations:** containers, a managed app platform, HTTPS, secrets management, automated migrations, CI, error reporting, metrics, structured logs, database backups and tested restores. Use separate staging and production environments. Do not use Flask's development server for public traffic.

React Router and Vite address the interface and build; they do not automatically provide secure auth, persistence, score validation, or scalability. A modular monolith is the default: one backend deployable with well-defined modules, a separate worker process, and a database. Split services only when measured load or team needs justify it.

## Main components

```mermaid
flowchart LR
    U[Student or admin browser] --> C[CDN and HTTPS]
    C --> W[React web app]
    W --> API[SCOPE API: modular backend]
    API --> DB[(PostgreSQL)]
    API --> OBJ[(Object storage)]
    API --> REDIS[(Redis: cache and queue)]
    WORK[Background worker] --> REDIS
    WORK --> DB
    WORK --> EMAIL[Email provider]
    C --> OBJ
```

Backend modules: identity and sessions; profiles and organizations; activity catalog and versions; quiz authoring and grading; game adapters and validation; daily challenges; attempts and results; points rules and ledger; admin permissions and audit; notifications. Each module owns its rules and exposes service interfaces; keep database operations within a single transaction where consistency requires it.

## Users, organizations and access

- Individual learner: owns a profile and can browse public activities, view their own results and points. Level is optional.
- SCOPE content editor: drafts quizzes, game configurations, schedules and rewards. Publishing, reward changes, and account management require separately assigned permissions.
- Platform administrator: manages platform operations, roles and content. Use individual accounts, MFA, least privilege and an audit trail; avoid shared credentials.
- Future school administrator and teacher: act only within an explicit organization and assigned role. A membership links a person to an organization; learners can have an individual account and memberships. A school may publish assignments to authorized members, while public catalog items remain visible independently. Do not implement school isolation by filtering a free-text school name or level.

Use secure, server-managed or revocable sessions, HTTPS-only cookies, CSRF protection, authorization on every API operation, login rate limiting, email verification and account recovery. Session lifetimes, recovery, and account linking need product decisions. Young learners and school accounts require age-appropriate design, guardian/school involvement where appropriate, and jurisdiction-specific review before launch; do not assume an email/password signup alone is suitable for first-grade students.

## Activity model and life cycle

- **Activity** is a catalog entry: title, description, type, subject/tags, suggested levels, visibility, status, assets and author. Activities have immutable **published versions** so editing cannot change past results. An activity type has a versioned validation and scoring adapter.
- **Quiz version** contains questions, answer options, correct answers, timing and rules. Keep answers server-side; serve only what the learner is allowed to see. Save progress and grade server-side. Explicitly define timeout, late delivery and recovery before release.
- **Game version** contains a chosen game type and bounded configuration. Sudoku and chess puzzles can submit moves or solutions for server validation. A real-time reflex game requires a different adapter; a browser-submitted final score alone cannot establish a trustworthy outcome. Choose whether to accept casual unverified results, or build replay/event validation with fraud controls. Do not claim cheating is eliminated.
- **Attempt** ties learner, activity and immutable version to start, progress, submission, verification status and result. Attempts follow explicit states (started, submitted, verified/rejected, expired). Per-type tables hold data specific to quiz answers or game moves. Define retries, expiry, limits and accessibility per activity.
- **Daily challenge** is a schedule with a specified time zone, publication window, activity version, goal, reward-rule version and retry policy. Create durable assigned instances or define reproducible global schedules. A daily completion is unique for learner + challenge instance; use database constraints and transactions for concurrent submissions. Display dates and reset times clearly, including missed days and daylight-saving changes. Rules for historical changes, missed days, per-school schedules, and time zones remain product decisions.

## Points and progress

An admin configures a versioned reward rule per activity or challenge, for example: complete Sudoku +20; score at least 100 in a reflex game +30; quiz reward based on defined score thresholds. Completion, score, and points are separate values. Define allowed rule types, rounding, attempts that qualify, daily caps, and rule effective dates in the admin interface. Do not allow arbitrary executable code in a rule.

On completion: (1) authenticate and authorize; (2) validate the attempt using its activity adapter and fixed version; (3) evaluate the applicable reward-rule version; (4) persist completion and an append-only points ledger entry in one PostgreSQL transaction, using a unique idempotency key for the qualifying event; (5) return result and balance. Duplicate requests or worker retries must not award twice. A cached balance is a derived projection; the ledger is authoritative. Corrections are compensating entries with actor, reason and audit trail, not silent overwrites. Notify asynchronously through a transactional outbox or equivalent; delivery may be retried independently. Rule edits affect future qualifying events by default; retroactive recalculation must be an explicit audited operation.

Profile shows total points, recent activity, completed challenges, and activity-specific statistics such as quiz accuracy, Sudoku completion, and best game score. Make clear whether an unverified game score is eligible for points. Avoid implying that raw scores from unlike activities are directly comparable. Leaderboards, if later introduced, require privacy, age and opt-in decisions.

## Admin experience

A custom React admin workspace shares the same design system but has role-aware navigation:

1. Dashboard: activity, completion, points, delivery and operational indicators.
2. Quiz studio: question bank, validation, previews, versions, publish/unpublish and schedules.
3. Game studio: select supported game type, set bounded parameters, preview and publish; adding an entirely new game type requires a software release and validation adapter, not an arbitrary admin upload.
4. Challenges: select activity version, objective, time zone, schedule, reward, retries and preview.
5. Rewards: rule editor, effective dates, test cases, approval/publish and ledger adjustments with reasons.
6. People and organizations: role-scoped records and support tools; learner-specific data access is authorized and auditable.
7. Audit and operations: content and permission changes, jobs, failures and restricted support actions.

All content starts as a draft. Publish immutable versions; keep past attempts tied to the original version. Authorization must be enforced by the backend, even if React hides the control.

## Capacity, resilience and testing

No traffic volume has been supplied, so no numerical capacity or cost claim is possible. Establish expected daily/monthly active users, peak concurrent attempts, attempt and game event rates, geography, file sizes, availability target and budget. Model peak requests and database writes, then load-test login, catalog, simultaneous submissions, points transactions and challenge resets. Set response-time and error budgets based on measured usage. Scale stateless API and worker replicas independently, use database connection pooling and read replicas only when measured need warrants them, CDN-cache public assets, paginate catalog/history, and monitor slow queries and queue lag.

Test unit rules, property/idempotency and concurrent submissions, authorization across accounts and schools, migration reconciliation, contract and browser flows, game validation, clock/time-zone boundaries, accessibility and mobile behavior, security, backup restore, and load/failure recovery. Monitor uptime, latency, errors, queue age, failed awards, database capacity and abuse with alerts that avoid exposing student data.

## Migration from the current prototype

1. Inventory and back up the current SQLite database, assets and secret handling; record counts and preserve the current application until migration succeeds. Separate public test data from real learner data.
2. Create the target backend schema and versioned migrations; introduce API contracts and build React screens matching the current UI. Ship identity, portal, catalog, quizzes and profile first, with parallel testing in staging.
3. Map legacy students, quizzes, questions, attempts and answers to new records with stable IDs or mapping tables; migrate hashes only after verifying compatibility. Legacy accounts without passwords require verified recovery. Reconcile counts, relationships, scores and samples; rehearse rollback. Stop writes during cutover or use a tested synchronization and reconciliation plan; do not run two independent writable sources of truth.
4. Add points ledger and versioned rules, then daily scheduling, then one game adapter at a time. Test data conversion and reward idempotency before adding additional activity types.
5. Add multi-organization access and school tooling when requirements are defined, before offering private school data or assignments. Complete production readiness and independent security review before public access.

## Open decisions

First launch audience and age/guardian policy; organization ownership and school onboarding; assessment and game types in the first release; daily challenge time zone and reset; scoring and retry policy; whether game scores need validation for meaningful rewards; retention and deletion; public/private catalog rules; capacity targets and budget; account migration and recovery; and who may publish or adjust points.

## References

- [React: creating a React app](https://react.dev/learn/creating-a-react-app)
- [Django deployment checklist](https://docs.djangoproject.com/en/6.0/howto/deployment/checklist/)
- [OWASP authentication](https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html)
- [OWASP transaction authorization](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html)
- [PostgreSQL transaction isolation](https://www.postgresql.org/docs/current/sql-set-transaction.html)
