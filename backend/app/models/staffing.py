import datetime as dt

from sqlalchemy import Date, Enum, ForeignKey, Integer, String, Time
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.enums import AssignmentType, LeaveStatus, LeaveType


class Assignment(Base):
    __tablename__ = "assignments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(Integer, ForeignKey("employees.id"), nullable=False)
    process_id: Mapped[int] = mapped_column(Integer, ForeignKey("processes.id"), nullable=False)
    type: Mapped[AssignmentType] = mapped_column(
        Enum(AssignmentType, native_enum=False), nullable=False
    )
    allocation_pct: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    shift_start: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    shift_end: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    start_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    end_date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)


class Leave(Base):
    __tablename__ = "leaves"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(Integer, ForeignKey("employees.id"), nullable=False)
    start_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    end_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    type: Mapped[LeaveType] = mapped_column(Enum(LeaveType, native_enum=False), nullable=False)
    status: Mapped[LeaveStatus] = mapped_column(
        Enum(LeaveStatus, native_enum=False), default=LeaveStatus.PENDING, nullable=False
    )
    reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class CompOffLedger(Base):
    __tablename__ = "comp_off_ledger"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    employee_id: Mapped[int] = mapped_column(Integer, ForeignKey("employees.id"), nullable=False)
    date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    delta: Mapped[int] = mapped_column(Integer, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    plan_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("roster_plans.id"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
