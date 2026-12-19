# Revert point before Mission Control

## Before the Signal Hunt release

The version live before merging PR #1 is commit `471f0399b9c9f15cc859d436bc6c30b4e4c13323`, preserved by tag `revert/pre-signal-hunt-2026-12-19`.

Migration 0008 adds the Signal Hunt records and an enable switch. For a code rollback, deploy commit `471f039` in Render and leave that additive migration in place. Existing quiz, student, and points records are retained. This tag is an application revert point; it does not create a new database snapshot. The older database copy below remains the earlier Mission Control snapshot.

---

The release previously live at `https://myscope.in` is preserved at:

- Git commit: `7d480ac7bd73222b9cb46b88b69e35417bdf7fb6`
- GitHub tag: `revert/pre-mission-control-2026-12-15`
- Repository: https://github.com/AniketRB/SCOPE-VERSE
- Neon project: `ancient-union-15880722`
- Production database branch: `br-mute-salad-bifir0uc`
- Preserved database branch: `br-lucky-art-biqbc75j`
- Database branch name: `revert-before-mission-control-2026-12-15`
- Database copy time: `2026-12-14T20:47:13Z` (15 December in India)

The preserved database branch has no compute endpoint. Production continues on its existing branch. This release adds tables/columns through migrations 0006 and 0007 and does not reset student data.

## Revert the application

In Render, open the service's deployment history, find the successful deployment for commit `7d480ac`, and use **Rollback**. If that deployment is unavailable, deploy the preserved Git tag/commit as a new deployment. Pause automatic deployments while investigating so a subsequent push does not overwrite the rollback. Keep the existing environment variables and production DATABASE_URL.

The old application can run with the additive database changes left in place. Do not reverse migrations or restore the database for a code-only rollback. Students may have submitted new work after this revert point.

To make a rollback permanent in Git, revert the new release commit and push the resulting revert commit rather than resetting or force-pushing main.

## Database recovery

The preserved Neon branch holds the pre-release database state. Restoring it over production would discard later registrations, submissions, and other changes. First inspect a separate branch, compare records, and obtain explicit approval for the exact recovery action. Do not change the production branch or restore its data merely to roll back the UI.

The tag preserves source code, not Render secrets or service configuration. Retain the current environment settings in Render.
