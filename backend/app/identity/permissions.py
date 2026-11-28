from enum import StrEnum


class Permission(StrEnum):
    DIRECTORY_READ = "directory.read"
    DIRECTORY_WRITE = "directory.write"
    ACCESS_MANAGE = "access.manage"
    AUDIT_READ = "audit.read"
    APPROVAL_READ = "approval.read"
    APPROVAL_SUBMIT = "approval.submit"
    APPROVAL_DECIDE = "approval.decide"
    APPROVAL_CONFIGURE = "approval.configure"
    ADMISSIONS_READ = "admissions.read"
    ADMISSIONS_WRITE = "admissions.write"
    STUDENT_READ = "student.read"


LABELS = {
    Permission.DIRECTORY_READ: "View the organization directory",
    Permission.DIRECTORY_WRITE: "Manage the organization directory",
    Permission.ACCESS_MANAGE: "Manage users and permissions",
    Permission.AUDIT_READ: "View and verify the audit ledger",
    Permission.APPROVAL_READ: "View approval requests",
    Permission.APPROVAL_SUBMIT: "Submit approval requests",
    Permission.APPROVAL_DECIDE: "Decide approval requests",
    Permission.APPROVAL_CONFIGURE: "Configure approval templates",
    Permission.ADMISSIONS_READ: "View admissions records",
    Permission.ADMISSIONS_WRITE: "Manage applications and enrolment",
    Permission.STUDENT_READ: "View student records",
}
