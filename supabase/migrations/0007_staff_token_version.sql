-- A staff session was authorized purely from the decoded JWT: role and
-- store_id off the token, never a look at the staff row. Tokens live 1440
-- minutes and there was no deny-list, so firing an employee through the
-- product's own controls (PATCH is_active:false, or DELETE) left their cookie
-- working for up to a day. Role demotion likewise did not take effect, and a
-- leaked token could not be revoked by any action the operator had.
--
-- token_version is the revocation counter. The backend now compares the claim
-- in the token against this column on every authenticated staff request and
-- refuses the session when they diverge. Deactivating a staff member, changing
-- their role, or changing their password bumps it. Deletion needs no bump: the
-- row is gone, and a missing row already fails the check.
--
-- Default 0 on both sides, so sessions issued before this migration keep
-- working until one of those events happens. That is deliberate: the fix is
-- about making revocation possible, not about logging everyone out on deploy.

alter table staff
    add column if not exists token_version integer not null default 0;

comment on column staff.token_version is
    'Session revocation counter. Bumped on deactivate, role change, and '
    'password change; compared against the token_version claim on every '
    'authenticated staff request.';
