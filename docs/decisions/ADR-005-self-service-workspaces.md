# ADR-005 — Self-service workspace creation

Status: directed by the engineering owner's explicit onboarding correction after trying Feature 02. Supersedes ADR-004's requirement to appoint a global platform administrator before ordinary workspace creation. No provider, persistence, runtime or paid-service change.

## Intended journey

Allowed provider sign-in → profile → create workspace → creator is that workspace's administrator → assign members and roles. An existing member can open their assigned workspaces instead, and can create a separate workspace without gaining access to another person's projects.

## Implementation

- Any authenticated active user with a completed profile can explicitly create a workspace. Login alone still grants no membership and no administrative role.
- POST /api/workspaces defaults initial administrator to the trusted authenticated user, atomically recording workspace, creator membership, and audit. It remains CSRF/Origin protected and retry-safe.
- Ordinary users cannot nominate another administrator at creation, pass a platform-role field, discover all users/workspaces or enter another workspace. The existing optional delegated administrator field is allowed only for an explicitly appointed global platform administrator.
- The frontend shows Create workspace after profile completion, explains the scoped administrator role, and removes administrator selection and the operator-command prerequisite from ordinary creation. Manage workspaces remains a global-only administrative view.
- Subsequent workspace administrator/member assignments remain scoped, explicit and audited; last-administrator protection and immediate revocation remain unchanged. A creation retry returns current effective permissions, not hardcoded administrative flags.
- Platform administration remains separate and requires explicit owner/operator appointment. No global privileges are granted to the current user or first person who signs in.

## Boundary and follow-up

Current roles remain Workspace admin, Agent developer, Approver and Viewer. A distinct Member or Editor role needs a defined capability mapping before adding it; existing creation permissions do not imply access to agent or approval operations in other workspaces.

Google/Microsoft sign-in authenticates a person. Membership or a future accepted invitation authorizes workspace entry. Email invitation delivery/links are the next increment; email/password or OTP authentication is not introduced by this correction. Microsoft live verification remains pending.

## Validation

Backend tests verify default creator membership, zero global assignments, denial of nominating another administrator by an ordinary user, no access to another person's workspace, creation retry behavior and incomplete-profile denial. Browser journeys exercise creation and member administration using a normal account without test bootstrap; operational global-admin checks remain separate tests.
