# Company administration model

MaterialHub distinguishes tenant-level administration from platform-wide administration.

- **Platform Super Admin** is represented by `User.is_admin`. It is reserved for trusted platform operations and is not granted by ordinary company registration.
- **Company Admin** and **Supply Manager** are the two public organization-administrator account types. Both are tenant-scoped and represented by `User.is_company_admin` plus `CompanyRegistry.admin_user_id`; their organization type is stored independently in `CompanyRegistry.company_type` (`execution_company` or `supplier`). The first registrant receives the appropriate administrator workspace for that company only.
- Both administrator types remain tenant-scoped. They do not inherit platform-wide data access. Company Admins use the execution-company workspace; Supply Managers use the supplier workspace.
- Existing tenants are migrated by assigning the earliest registered user (lowest user ID) as their initial Company Admin.
- The registry pointer is unique and nullable. Initial assignment and every Company Admin transfer are written to the durable `company_admin_audit_event` table.
- Company Admins can submit a company deletion request. Platform Super Admins can approve or reject it; approval is recorded with reviewer, timestamp, and note. Approval does not erase data automatically. Actual tenant purge remains a separate, explicitly verified operation.

The initial registration flow creates the registry (including its organization type), user, and administrator pointer in one database transaction. A duplicate company-name race therefore cannot create two initial administrators.

Platform administrator bootstrap is controlled by the deployment operator through the Vercel Production environment variable `PLATFORM_ADMIN_EMAIL` (legacy `ADMIN_EMAIL` is accepted). The matching account is promoted on its next authenticated request, including if it was registered earlier. Never expose this setting in public signup forms or client-side code.
