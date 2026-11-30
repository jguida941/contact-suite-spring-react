# CI/CD Documentation

Continuous Integration and Deployment planning and tooling.

[Pipeline jobs and runners](pipeline.md) · [Test strategy, quality gates, and reports](quality-reports.md)

## Contents

| Document | Purpose |
|----------|---------|
| [ci_cd_plan.md](ci_cd_plan.md) | CI/CD pipeline phases (1-11) - all complete |
| [badges.md](badges.md) | Badge generation helper documentation |

## Pipeline Status

**All 11 CI/CD phases are COMPLETE** ✅

See [ci_cd_plan.md](ci_cd_plan.md) for full details on:
- Quality gates (JaCoCo, PITest, SpotBugs, Checkstyle)
- Security testing (ZAP, Schemathesis, CodeQL, OWASP)
- Docker packaging and deployment
- Auth/role integration tests

## Related

- [GitHub Workflows](../../.github/workflows/) - Actual CI/CD workflow files
- [Future Roadmap](../roadmaps/FUTURE_ROADMAP.md) - Future CI/CD enhancements
