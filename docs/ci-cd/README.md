# CI/CD Documentation

Current workflow behavior, report definitions, and the archived coursework implementation plan.

## Contents

| Document | Purpose |
|----------|---------|
| [pipeline.md](pipeline.md) | Current jobs, triggers, test scopes, required gates, and publication rules |
| [quality-reports.md](quality-reports.md) | Current metric definitions, report states, and artifact inspection |
| [badges.md](badges.md) | Badge units, generation, and publication after required checks pass |
| [ci_cd_plan.md](ci_cd_plan.md) | Archived implementation checklist; not current validation evidence |

## Current results

Use the [Java CI runs](https://github.com/jguida941/contact-suite-spring-react/actions/workflows/java-ci.yml) and their artifacts to assess a specific revision. Workflow configuration describes which checks are required; a completed planning checklist does not establish that those checks passed.

The compatibility matrix declares its full PostgreSQL or portable H2 test scope. Mutation testing and Maven dependency scanning run once in the canonical Ubuntu / JDK 21 job, with explicit skip reasons elsewhere. Both frontend dependency trees are audited separately. See [the pipeline](pipeline.md) for the complete schedule, including separate CodeQL, ZAP, API fuzzing, and opt-in container validation.

## Related

- [GitHub Workflows](../../.github/workflows/) - Actual CI/CD workflow files
- [Future Roadmap](../roadmaps/FUTURE_ROADMAP.md) - Future CI/CD enhancements
