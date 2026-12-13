# R1 Feature 02 verification

Verified locally on 13 December 2026. Branch: `feature/r1-workspaces-permissions`, based on unmerged authentication commit `9a6d22c`. Implementation is ready for owner review; release acceptance, real privilege assignment and merge are not self-approved.

| Check | Result |
|---|---|
| PostgreSQL backend suite | 45 passed, including authentication and concurrent last-admin protection |
| SQLite backend suite | 43 passed, two PostgreSQL-only concurrency cases skipped |
| Desktop/mobile browser suite | 16 passed (8 per viewport), actual installed Chrome through Playwright |
| Next.js production build and TypeScript | Passed |
| Python lint/format and git whitespace checks | Passed |
| Migration upgrade/drift/rollback/re-upgrade | Passed in disposable database |
| Legacy account/workspace/membership preservation | Passed; zero automatic platform-admin assignments |
| Configured local secret scan | No configured secret values in reviewable files |
| GitHub CI | Updated, not executed remotely; no push performed |

## Implemented and exercised

Explicit platform-admin bootstrap; authorized workspace creation and initial administrator assignment; retry-safe creation; workspace selection and overview; role-aware profile menu; workspace settings; exact registered-user lookup; add member; role/status changes; revocation/restoration contracts; membership uniqueness and database role/status constraints; structured audit; cross-workspace/admin denials; last active administrator protection under PostgreSQL concurrency.

Browser journeys cover ordinary-user creation/admin-page denial, explicit test-only bootstrap, create/select/open workspace, settings update, membership assignment, failed final-admin revocation, ordinary-member administration denial, successful revocation from another session and immediate subsequent access denial. A platform admin who appoints someone else is able to administer metadata but cannot enter workspace content without membership.

Mobile review found an off-screen accessible label extending document width and disturbing touch coordinates; the label is now anchored inside the document, and tests compare document width to the actual layout viewport. No forced clicks or disabled permission checks are used. Form controls retain a readable mobile size. Screenshots are captured in a resting state at the top of each page.

## Actual browser screenshots

- [Create workspace — desktop](create-workspace-desktop.png), [mobile](create-workspace-mobile.png)
- [Workspace overview — desktop](workspace-overview-desktop.png), [mobile](workspace-overview-mobile.png)
- [Members and roles — desktop](members-and-roles-desktop.png), [mobile](members-and-roles-mobile.png)
- [Revocation confirmation — desktop](revoke-confirmation-desktop.png), [mobile](revoke-confirmation-mobile.png)
- [Workspace settings — desktop](workspace-settings-desktop.png), [mobile](workspace-settings-mobile.png)

Desktop viewport: 1440×1000. Mobile uses iPhone 13 viewport settings in Chromium; this is not a claim of Safari testing. Test names/emails, bootstrap and second-member sessions exist only in the guarded E2E test server and separate `agentops_e2e` database. The production app has no such routes or fallback. No real account has been granted administrative privileges or seeded membership by this task.

## Main changes

- Backend: workspace router and permission policies, platform admin model/CLI, metadata/idempotency fields, structured audit details, new Alembic migration and unit/integration tests.
- Frontend: workspace creation/confirmation, actual workspace shell and switcher, settings, members/roles UI, exact-account picker, protected server routes and responsive styles using existing palette.
- Verification: expanded browser suite, isolated migration runner and CI coverage/artifacts.
- Documentation: WORKSPACES.md, ADR-004, reviewed feature plan and README updates.

## Boundaries and next review step

Email invitations, access-request approval and agent/runtime dashboards remain later increments. The workspace overview shows readiness and actual permissions rather than fake agents/runs. Workspace administration does not imply access to future project data.

To try creation locally, the owner must complete profile onboarding and explicitly appoint the intended existing user UUID using the documented CLI. The coding agent has not run this on the owner's account. Microsoft live sign-in verification remains pending. Remote CI/push is still dependent on GitHub workflow permission. No main merge or next feature is included. Local test servers were stopped after verification; the Compose database remains local.
