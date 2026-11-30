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
    STUDENT_PROFILE_READ = "student.profile.read"
    STUDENT_PROFILE_MANAGE = "student.profile.manage"
    STUDENT_HISTORY_READ = "student.history.read"
    STUDENT_HISTORY_EXPORT = "student.history.export"
    STUDENT_CARD_READ = "student.card.read"
    STUDENT_CARD_ISSUE = "student.card.issue"
    STUDENT_CARD_VERIFY = "student.card.verify"
    SECTION_PLACEMENT_READ = "student.placement.read"
    SECTION_PLACEMENT_MANAGE = "student.placement.manage"
    ACADEMIC_READ = "academic.read"
    ACADEMIC_PLAN = "academic.plan"
    ACADEMIC_REGISTER = "academic.register"
    ACADEMIC_SCHEDULE = "academic.schedule"
    ATTENDANCE_READ = "attendance.read"
    ATTENDANCE_RECORD = "attendance.record"
    ATTENDANCE_POLICY = "attendance.policy"
    ASSESSMENT_READ = "assessment.read"
    ASSESSMENT_MANAGE = "assessment.manage"
    ASSESSMENT_MARK = "assessment.mark"
    ASSESSMENT_VERIFY = "assessment.verify"
    ASSESSMENT_PUBLISH = "assessment.publish"
    ASSESSMENT_RESULTS = "assessment.results"
    PROGRESSION_READ = "progression.read"
    PROGRESSION_MANAGE = "progression.manage"
    PROGRESSION_OVERRIDE = "progression.override"
    PROGRESSION_EXECUTE = "progression.execute"
    STANDING_READ = "student.standing.read"
    STANDING_MANAGE = "student.standing.manage"
    GRADUATION_READ = "graduation.read"
    GRADUATION_CONFIGURE = "graduation.configure"
    GRADUATION_SUBMIT = "graduation.submit"
    GRADUATION_AWARD = "graduation.award"
    ALUMNI_READ = "alumni.read"
    ALUMNI_MANAGE = "alumni.manage"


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
    Permission.STUDENT_PROFILE_READ: "View protected student profiles and contact details",
    Permission.STUDENT_PROFILE_MANAGE: "Manage student profiles, guardians and emergency contacts",
    Permission.STUDENT_HISTORY_READ: "View student academic histories and published course outcomes",
    Permission.STUDENT_HISTORY_EXPORT: "Export student academic histories",
    Permission.STUDENT_CARD_READ: "View issued student cards and revocation history",
    Permission.STUDENT_CARD_ISSUE: "Issue and revoke student ID cards",
    Permission.STUDENT_CARD_VERIFY: "Verify student ID cards by card number",
    Permission.SECTION_PLACEMENT_READ: "View individual section placements and transfer history",
    Permission.SECTION_PLACEMENT_MANAGE: "Request and apply reviewed section placement changes",
    Permission.ACADEMIC_READ: "View curriculum and course offerings",
    Permission.ACADEMIC_PLAN: "Publish curricula and manage course offerings",
    Permission.ACADEMIC_REGISTER: "Manage course registrations and view course rosters",
    Permission.ACADEMIC_SCHEDULE: "Schedule and reschedule teaching sessions",
    Permission.ATTENDANCE_READ: "View student attendance and reports",
    Permission.ATTENDANCE_RECORD: "Record and finalize attendance",
    Permission.ATTENDANCE_POLICY: "Set course attendance eligibility rules",
    Permission.ASSESSMENT_READ: "View internal assessments and results",
    Permission.ASSESSMENT_MANAGE: "Configure assessments and submit results for review",
    Permission.ASSESSMENT_MARK: "Enter internal assessment marks",
    Permission.ASSESSMENT_VERIFY: "Independently verify internal assessment marks",
    Permission.ASSESSMENT_PUBLISH: "Publish approved internal assessment results",
    Permission.ASSESSMENT_RESULTS: "View published assessment results",
    Permission.PROGRESSION_READ: "View progression policy and rollover history",
    Permission.PROGRESSION_MANAGE: "Configure progression and prepare rollovers",
    Permission.PROGRESSION_OVERRIDE: "Propose exceptions to progression policy",
    Permission.PROGRESSION_EXECUTE: "Apply approved rollovers and reversals",
    Permission.STANDING_READ: "View student academic standing and decision history",
    Permission.STANDING_MANAGE: "Request and apply approved student standing changes",
    Permission.GRADUATION_READ: "View graduation eligibility, reviews and awards",
    Permission.GRADUATION_CONFIGURE: "Configure curriculum and credit requirements for graduation",
    Permission.GRADUATION_SUBMIT: "Submit graduation for independent approval",
    Permission.GRADUATION_AWARD: "Record graduation after independent approval",
    Permission.ALUMNI_READ: "View alumni records and employment details",
    Permission.ALUMNI_MANAGE: "Convert graduates and maintain alumni records",
}
