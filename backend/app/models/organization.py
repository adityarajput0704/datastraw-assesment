from datetime import date

from sqlalchemy import Boolean, Date, Enum, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base
from app.models.enums import EmployeeRole, ProcessPriority


class Pod(Base):
    __tablename__ = "pods"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    lead_employee_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("employees.id", use_alter=True, name="fk_pods_lead_employee_id"),
        nullable=True,
    )

    employees: Mapped[list["Employee"]] = relationship(
        "Employee",
        back_populates="pod",
        foreign_keys="Employee.pod_id",
    )


class Employee(Base):
    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    pod_id: Mapped[int] = mapped_column(Integer, ForeignKey("pods.id"), nullable=False)
    role: Mapped[EmployeeRole] = mapped_column(
        Enum(EmployeeRole, native_enum=False), default=EmployeeRole.AGENT, nullable=False
    )
    skills: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    weekly_off_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_consecutive_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    preferred_off_weekdays: Mapped[list[int]] = mapped_column(JSON, default=list, nullable=False)
    max_backup_concurrency: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    joined_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    left_on: Mapped[date | None] = mapped_column(Date, nullable=True)

    pod: Mapped["Pod"] = relationship("Pod", back_populates="employees", foreign_keys=[pod_id])


class Brand(Base):
    __tablename__ = "brands"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    pod_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("pods.id"), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    processes: Mapped[list["Process"]] = relationship("Process", back_populates="brand")


class ProcessType(Base):
    __tablename__ = "process_types"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)


class Process(Base):
    __tablename__ = "processes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    brand_id: Mapped[int] = mapped_column(Integer, ForeignKey("brands.id"), nullable=False)
    process_type_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("process_types.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    calendar_profile_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("calendar_profiles.id"), nullable=False
    )
    min_staff_default: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    priority: Mapped[ProcessPriority] = mapped_column(
        Enum(ProcessPriority, native_enum=False),
        default=ProcessPriority.NORMAL,
        nullable=False,
    )
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    brand: Mapped["Brand"] = relationship("Brand", back_populates="processes")
    process_type: Mapped["ProcessType"] = relationship("ProcessType")
    calendar_profile: Mapped["CalendarProfile"] = relationship("CalendarProfile")
