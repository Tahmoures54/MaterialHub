# Company administration model

MaterialHub distinguishes tenant-level administration from platform-wide administration.

- **Platform Super Admin** is represented by `User.is_admin`. It is reserved for trusted platform operations and is not granted by ordinary company registration.
- **Company Admin** is represented by `User.is_company_admin` and `CompanyRegistry.admin_user_id`. The first registrant of a new company receives this role for that company only.
- Company Admin accounts remain tenant-scoped. They do not inherit platform-wide data access.
- Existing tenants are migrated by assigning the earliest registered user (lowest user ID) as their initial Company Admin.
- The registry pointer is unique and nullable. Company Admin transfer requires an action by the currently assigned administrator and is recorded in application logs.
- Company Admins can submit a company deletion request. Platform Super Admins can approve or reject it; approval is recorded with reviewer, timestamp, and note. Approval does not erase data automatically. Actual tenant purge remains a separate, explicitly verified operation.

The initial registration flow creates the registry, user, and administrator pointer in one database transaction. A duplicate company-name race therefore cannot create two initial administrators.

Platform administrator bootstrap remains an operational configuration responsibility: set `ADMIN_EMAIL` before registering the trusted platform account. Setting that variable later does not retroactively elevate an existing account; an audited promotion command/workflow is still required before launch.
