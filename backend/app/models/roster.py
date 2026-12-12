import datetime as dt

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.enums import (
    EntrySource,
    EntryStatus,
    IssueLevel,
    IssueSeverity,
    IssueState,
    JobStatus,
    PlanStatus,
)


def _utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


class RosterPlan(Base):
    __tablename__ = "roster_plans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[PlanStatus] = mapped_column(
        Enum(PlanStatus, native_enum=False), default=PlanStatus.DRAFT, nullable=False
    )
    parent_plan_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("roster_plans.id"), nullable=True
    )
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    solver_stats: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    published_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RosterEntry(Base):
    __tablename__ = "roster_entries"
    __table_args__ = (Index("ix_roster_entries_plan_emp_date", "plan_id", "employee_id", "date"),)

    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("roster_plans.id", ondelete="CASCADE"), primary_key=True
    )
    employee_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("employees.id"), primary_key=True
    )
    date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    status: Mapped[EntryStatus] = mapped_column(
        Enum(EntryStatus, native_enum=False), nullable=False
    )
    locked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    call_in: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    source: Mapped[EntrySource] = mapped_column(
        Enum(EntrySource, native_enum=False), default=EntrySource.AUTO, nullable=False
    )
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class RosterCoverage(Base):
    __tablename__ = "roster_coverage"
    __table_args__ = (
        Index("ix_roster_coverage_plan_proc_date", "plan_id", "process_id", "date"),
        UniqueConstraint(
            "plan_id", "date", "employee_id", "process_id", name="uq_roster_coverage_cell"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("roster_plans.id", ondelete="CASCADE"), nullable=False
    )
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    employee_id: Mapped[int] = mapped_column(Integer, ForeignKey("employees.id"), nullable=False)
    process_id: Mapped[int] = mapped_column(Integer, ForeignKey("processes.id"), nullable=False)


class Issue(Base):
    __tablename__ = "issues"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("roster_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[IssueSeverity] = mapped_column(
        Enum(IssueSeverity, native_enum=False), nullable=False
    )
    level: Mapped[IssueLevel] = mapped_column(Enum(IssueLevel, native_enum=False), nullable=False)
    date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    employee_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("employees.id"), nullable=True
    )
    brand_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("brands.id"), nullable=True)
    process_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("processes.id"), nullable=True
    )
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    details_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    state: Mapped[IssueState] = mapped_column(
        Enum(IssueState, native_enum=False), default=IssueState.OPEN, nullable=False
    )
    ack_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    ack_by: Mapped[str | None] = mapped_column(String(100), nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("roster_plans.id", ondelete="SET NULL"), nullable=True
    )
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    ts: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class SolverJob(Base):
    __tablename__ = "solver_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("roster_plans.id", ondelete="SET NULL"), nullable=True
    )
    month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)
    status: Mapped[JobStatus] = mapped_column(
        Enum(JobStatus, native_enum=False), default=JobStatus.QUEUED, nullable=False
    )
    params: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    started_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    recipient_role: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    pod_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("pods.id", ondelete="CASCADE"), nullable=True)
    employee_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    action_url: Mapped[str | None] = mapped_column(String(200), nullable=True)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class PodApproval(Base):
    __tablename__ = "pod_approvals"
    __table_args__ = (
        UniqueConstraint("plan_id", "pod_id", name="uq_pod_approval_plan_pod"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    plan_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("roster_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    pod_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("pods.id", ondelete="CASCADE"), nullable=False
    )
    approved_by: Mapped[str] = mapped_column(String(64), nullable=False)
    approved_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
