import enum


class EmployeeRole(str, enum.Enum):
    AGENT = "AGENT"
    LEAD = "LEAD"
    FLOATER = "FLOATER"


class ProcessPriority(str, enum.Enum):
    NORMAL = "NORMAL"
    HIGH = "HIGH"


class AssignmentType(str, enum.Enum):
    PRIMARY = "PRIMARY"
    SHARED = "SHARED"
    BACKUP = "BACKUP"


class LeaveType(str, enum.Enum):
    PLANNED_LEAVE = "PLANNED_LEAVE"
    SICK = "SICK"
    COMP_OFF = "COMP_OFF"
    UNPAID = "UNPAID"


class LeaveStatus(str, enum.Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"


class PlanStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    REVIEW = "REVIEW"
    READY = "READY"
    PUBLISHED = "PUBLISHED"
    ARCHIVED = "ARCHIVED"


class EntryStatus(str, enum.Enum):
    WORK = "WORK"
    WEEKLY_OFF = "WEEKLY_OFF"
    LEAVE = "LEAVE"
    COMP_OFF = "COMP_OFF"
    HOLIDAY_OFF = "HOLIDAY_OFF"
    NON_OPERATING_OFF = "NON_OPERATING_OFF"


class EntrySource(str, enum.Enum):
    AUTO = "AUTO"
    MANUAL = "MANUAL"


class IssueSeverity(str, enum.Enum):
    BLOCKER = "BLOCKER"
    WARNING = "WARNING"
    INFO = "INFO"


class IssueLevel(str, enum.Enum):
    FIXED = "FIXED"
    REST = "REST"
    COVERAGE = "COVERAGE"
    SOFT = "SOFT"
    PLAN = "PLAN"


class IssueState(str, enum.Enum):
    OPEN = "OPEN"
    ACKNOWLEDGED = "ACKNOWLEDGED"
    RESOLVED = "RESOLVED"


class JobStatus(str, enum.Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    DONE = "DONE"
    FAILED = "FAILED"
