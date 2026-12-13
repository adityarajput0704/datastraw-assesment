from datetime import date, time
import logging
import os

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import Base, engine, session_scope
from app.models.calendar import (
    CalendarProfile,
    CoverageRule,
    PublicHoliday,
    Setting,
)
from app.models.enums import (
    AssignmentType,
    EmployeeRole,
    EntrySource,
    EntryStatus,
    IssueLevel,
    IssueSeverity,
    IssueState,
    LeaveStatus,
    LeaveType,
    PlanStatus,
    ProcessPriority,
)
from app.models.organization import Brand, Employee, Pod, Process, ProcessType
from app.models.roster import Issue, RosterCoverage, RosterEntry, RosterPlan
from app.models.staffing import Assignment, CompOffLedger, Leave
from app.services.audit import DEFAULT_SETTINGS

logger = logging.getLogger(__name__)


def _seed_plan_for_month(db: Session, month: str, name: str, status: PlanStatus) -> RosterPlan:
    from app.engines.solver import solve_roster
    from app.engines.suggestions import auto_cover_gaps
    from app.engines.validator import validate
    from app.repositories.snapshot_repo import build_snapshot

    override_settings = None
    if "SOLVER_TIME_LIMIT_SECONDS" in os.environ:
        from app.config import get_settings

        override_settings = {
            "solver_time_limit_seconds": get_settings().solver_time_limit_seconds,
        }
    snap = build_snapshot(db, month, override_settings=override_settings)
    res = solve_roster(snap)
    covered_entries, covered_cov = auto_cover_gaps(snap, res.entries, list(res.coverage))
    issues = validate(snap, covered_entries, covered_cov)

    plan = RosterPlan(
        month=month,
        version=1,
        name=name,
        status=status,
        input_hash=snap.input_hash,
        solver_stats={**res.stats, "revision": 1},
    )
    db.add(plan)
    db.flush()

    for ent in covered_entries.values():
        db.add(
            RosterEntry(
                plan_id=plan.id,
                employee_id=ent.employee_id,
                date=ent.date,
                status=EntryStatus(ent.status),
                locked=ent.locked,
                call_in=ent.call_in,
                source=EntrySource(ent.source),
                note=ent.note,
            )
        )
    for cov in covered_cov:
        db.add(
            RosterCoverage(
                plan_id=plan.id,
                date=cov.date,
                employee_id=cov.employee_id,
                process_id=cov.process_id,
            )
        )
    for ir in issues:
        db.add(
            Issue(
                plan_id=plan.id,
                code=ir.code,
                severity=IssueSeverity(ir.severity),
                level=IssueLevel(ir.level),
                date=ir.date,
                employee_id=ir.employee_id,
                brand_id=ir.brand_id,
                process_id=ir.process_id,
                message=ir.message,
                details=ir.details,
                details_hash=ir.details_hash,
                fingerprint=ir.fingerprint,
                state=IssueState.OPEN,
            )
        )
    db.flush()
    return plan


def seed_database(db: Session, with_initial_rosters: bool = False) -> dict[str, int]:
    """Idempotently populate the database with Section 12 sample data."""
    if db.execute(select(func.count(Pod.id))).scalar_one() > 0:
        return {"skipped": 1}

    # 1. Settings
    for key, value in DEFAULT_SETTINGS.items():
        if not db.get(Setting, key):
            db.add(Setting(key=key, value=value))

    # 2. Process types
    pt_defs = [
        ("CS", "Customer Support"),
        ("ACC", "Abandoned Cart Conversions"),
        ("RET", "Retention"),
        ("NDR", "Non-Delivery Reports"),
        ("OTHER", "Other Operations"),
    ]
    process_types: dict[str, ProcessType] = {}
    for code, name in pt_defs:
        pt = ProcessType(code=code, name=name)
        db.add(pt)
        db.flush()
        process_types[code] = pt

    # 3. Calendar profiles
    cp_365 = CalendarProfile(
        name="ALWAYS_365",
        operating_weekdays=[0, 1, 2, 3, 4, 5, 6],
        observe_public_holidays=False,
    )
    cp_daily_ex_hol = CalendarProfile(
        name="DAILY_EXCEPT_HOLIDAYS",
        operating_weekdays=[0, 1, 2, 3, 4, 5, 6],
        observe_public_holidays=True,
    )
    cp_mon_sat = CalendarProfile(
        name="MON_SAT_EXCEPT_HOLIDAYS",
        operating_weekdays=[0, 1, 2, 3, 4, 5],
        observe_public_holidays=True,
    )
    db.add_all([cp_365, cp_daily_ex_hol, cp_mon_sat])
    db.flush()

    # 4. Public holidays (~14 across 2026-2027, including weekday and Sunday in 2026-12)
    holiday_defs = [
        (date(2026, 1, 26), "Republic Day"),
        (date(2026, 3, 4), "Holi"),
        (date(2026, 5, 1), "Labour Day"),
        (date(2026, 8, 15), "Independence Day"),
        (date(2026, 9, 14), "Ganesh Chaturthi"),
        (date(2026, 10, 2), "Gandhi Jayanti"),
        (date(2026, 10, 20), "Dussehra"),
        (date(2026, 11, 8), "Diwali"),
        (date(2026, 11, 24), "Guru Nanak Jayanti"),
        (date(2026, 12, 25), "Christmas Day"),  # Friday in current demo month
        (date(2027, 1, 1), "New Year Day"),
        (date(2027, 1, 26), "Republic Day 2027"),
    ]
    for h_date, h_name in holiday_defs:
        db.add(PublicHoliday(date=h_date, name=h_name, region="IN"))

    # 5. Pods (4)
    pod_names = ["Alpha", "Bravo", "Charlie", "Delta"]
    pods: dict[str, Pod] = {}
    for pname in pod_names:
        pod = Pod(name=pname)
        db.add(pod)
        db.flush()
        pods[pname] = pod

    # 6. Employees (36: 4 leads, 28 agents, 4 floaters; 9 per pod)
    employee_specs = [
        # Pod Alpha (9)
        ("E001", "Neha", "Alpha", EmployeeRole.LEAD, ["CS", "ACC", "RET", "NDR"], [6], None, None),
        ("E002", "Aarav", "Alpha", EmployeeRole.AGENT, ["CS", "ACC", "NDR"], [6], None, None),
        ("E003", "Rohan", "Alpha", EmployeeRole.AGENT, ["CS", "RET"], [1], None, None),
        ("E004", "Meera", "Alpha", EmployeeRole.AGENT, ["CS", "RET"], [6], None, None),
        ("E005", "Kabir", "Alpha", EmployeeRole.AGENT, ["CS", "ACC"], [3], None, None),
        ("E006", "Zoya", "Alpha", EmployeeRole.AGENT, ["OTHER"], [6], None, None),
        ("E007", "Dev", "Alpha", EmployeeRole.AGENT, ["CS", "ACC", "NDR"], [1], None, None),
        ("E008", "Sana", "Alpha", EmployeeRole.AGENT, ["CS", "ACC", "RET"], [0], None, None),
        ("E009", "Isha", "Alpha", EmployeeRole.FLOATER, ["CS", "ACC", "RET", "NDR", "OTHER"], [2], None, None),
        ("E037", "Kavya", "Alpha", EmployeeRole.FLOATER, ["CS", "ACC", "RET", "NDR"], [4], None, None),
        # Pod Bravo (9)
        ("E010", "Arjun", "Bravo", EmployeeRole.LEAD, ["CS", "ACC", "RET", "NDR"], [3], None, None),
        ("E011", "Priya", "Bravo", EmployeeRole.AGENT, ["CS", "ACC", "NDR"], [4], None, None),
        ("E012", "Kiran", "Bravo", EmployeeRole.AGENT, ["CS", "RET"], [4], None, None),
        ("E013", "Ananya", "Bravo", EmployeeRole.AGENT, ["CS", "ACC"], [2], None, None),
        ("E014", "Tara", "Bravo", EmployeeRole.AGENT, ["CS", "RET", "NDR"], [6], None, None),
        ("E015", "Vivaan", "Bravo", EmployeeRole.AGENT, ["CS", "ACC"], [5], None, None),
        ("E016", "Diya", "Bravo", EmployeeRole.AGENT, ["CS", "RET"], [6], None, None),
        ("E017", "Om", "Bravo", EmployeeRole.AGENT, ["CS", "NDR"], [0], date(2026, 12, 16), None),
        ("E018", "Vikram", "Bravo", EmployeeRole.FLOATER, ["CS", "ACC", "RET", "NDR", "OTHER"], [1], None, None),
        ("E038", "Arjun", "Bravo", EmployeeRole.FLOATER, ["CS", "ACC", "RET", "NDR"], [5], None, None),
        # Pod Charlie (9)
        ("E019", "Sneha", "Charlie", EmployeeRole.LEAD, ["CS", "ACC", "RET", "NDR"], [6], None, None),
        ("E020", "Riya", "Charlie", EmployeeRole.AGENT, ["CS", "ACC"], [6], None, None),
        ("E021", "Aditya", "Charlie", EmployeeRole.AGENT, ["CS", "ACC"], [], None, date(2026, 12, 18)),
        ("E022", "Naina", "Charlie", EmployeeRole.AGENT, ["CS", "RET"], [6], None, None),
        ("E023", "Karan", "Charlie", EmployeeRole.AGENT, ["CS", "ACC", "NDR"], [0], None, None),
        ("E024", "Pooja", "Charlie", EmployeeRole.AGENT, ["CS", "RET"], [6], None, None),
        ("E025", "Siddharth", "Charlie", EmployeeRole.AGENT, ["CS", "ACC"], [3], None, None),
        ("E026", "Maya", "Charlie", EmployeeRole.AGENT, ["CS", "RET", "NDR"], [6], None, None),
        ("E027", "Reyansh", "Charlie", EmployeeRole.FLOATER, ["CS", "ACC", "RET", "NDR"], [4], None, None),
        # Pod Delta (9)
        ("E028", "Tanvi", "Delta", EmployeeRole.LEAD, ["CS", "ACC", "RET", "NDR"], [1], None, None),
        ("E029", "Ishaan", "Delta", EmployeeRole.AGENT, ["CS", "ACC"], [6], None, None),
        ("E030", "Kavya", "Delta", EmployeeRole.AGENT, ["CS", "RET"], [0], None, None),
        ("E031", "Manav", "Delta", EmployeeRole.AGENT, ["CS", "ACC", "NDR"], [5], None, None),
        ("E032", "Ira", "Delta", EmployeeRole.AGENT, ["CS", "RET"], [2], None, None),
        ("E033", "Nikhil", "Delta", EmployeeRole.AGENT, ["CS", "ACC"], [1], None, None),
        ("E034", "Aanya", "Delta", EmployeeRole.AGENT, ["CS", "RET"], [4], None, None),
        ("E035", "Varun", "Delta", EmployeeRole.AGENT, ["CS", "NDR"], [5], None, None),
        ("E036", "Simran", "Delta", EmployeeRole.FLOATER, ["CS", "ACC", "RET", "NDR"], [3], None, None),
    ]

    emp_by_code: dict[str, Employee] = {}
    for code, name, pod_name, role, skills, pref_off, joined_on, left_on in employee_specs:
        # Floaters can cover a single-resource brand's multiple processes (up to 3) on an off day;
        # Vikram stays at 2 so NovaCare (2 procs) uses his full capacity on 22 Dec vs PureLeaf.
        backup_conc = 1
        if role == EmployeeRole.FLOATER:
            backup_conc = 2 if code == "E018" else 3
        elif role == EmployeeRole.LEAD:
            backup_conc = 2
        emp = Employee(
            code=code,
            name=name,
            pod_id=pods[pod_name].id,
            role=role,
            skills=skills,
            preferred_off_weekdays=pref_off,
            max_backup_concurrency=backup_conc,
            active=True,
            joined_on=joined_on or date(2025, 1, 1),
            left_on=left_on,
        )
        db.add(emp)
        db.flush()
        emp_by_code[code] = emp
        if role == EmployeeRole.LEAD:
            pods[pod_name].lead_employee_id = emp.id

    # 7. Brands (30: 24 single-resource, 6 multi-resource) & Processes (~62)
    def add_brand_and_procs(
        name: str,
        code: str,
        pod_name: str,
        proc_specs: list[tuple[str, CalendarProfile, ProcessPriority]],
    ) -> tuple[Brand, dict[str, Process]]:
        brand = Brand(name=name, code=code, pod_id=pods[pod_name].id, active=True)
        db.add(brand)
        db.flush()
        procs: dict[str, Process] = {}
        for pt_code, cal_prof, prio in proc_specs:
            p = Process(
                brand_id=brand.id,
                process_type_id=process_types[pt_code].id,
                name=f"{name} {pt_code}",
                calendar_profile_id=cal_prof.id,
                min_staff_default=1,
                priority=prio,
                active=True,
            )
            db.add(p)
            db.flush()
            procs[pt_code] = p
        return brand, procs

    def assign(
        emp_code: str,
        proc: Process,
        atype: AssignmentType,
        start: date = date(2025, 1, 1),
        shift_start: time | None = None,
        shift_end: time | None = None,
    ):
        db.add(
            Assignment(
                employee_id=emp_by_code[emp_code].id,
                process_id=proc.id,
                type=atype,
                allocation_pct=100,
                shift_start=shift_start,
                shift_end=shift_end,
                start_date=start,
            )
        )

    all_brands: dict[str, tuple[Brand, dict[str, Process]]] = {}

    # Pattern A: 6 Single-resource, all processes, ALWAYS_365 (13 processes)
    b, ps = add_brand_and_procs(
        "Glowbar",
        "GLOW",
        "Alpha",
        [
            ("CS", cp_365, ProcessPriority.HIGH),
            ("ACC", cp_365, ProcessPriority.NORMAL),
            ("NDR", cp_365, ProcessPriority.NORMAL),
        ],
    )
    all_brands["GLOW"] = (b, ps)
    for p in ps.values():
        assign("E002", p, AssignmentType.PRIMARY)  # Aarav sole owner
        assign("E009", p, AssignmentType.BACKUP)  # Isha backup

    single_365_specs = [
        ("Veloce", "VELO", "Alpha", "E005", "E009", ProcessPriority.NORMAL),
        ("Kinetix", "KINE", "Alpha", "E006", None, ProcessPriority.NORMAL),  # Unavoidable gap (OTHER, no backup)
        ("NovaCare", "NOVA", "Bravo", "E011", "E018", ProcessPriority.HIGH),
        ("PureLeaf", "PURE", "Bravo", "E013", "E018", ProcessPriority.NORMAL),
        ("Skyline", "SKYL", "Charlie", "E021", None, ProcessPriority.NORMAL),  # Aditya leaves Dec 18 -> unstaffed after
    ]
    for bname, bcode, pname, owner_code, backup_code, prio in single_365_specs:
        if bcode == "KINE":
            pts = [("OTHER", cp_365, prio)]
        elif bcode == "VELO":
            pts = [("CS", cp_365, prio)]
        elif bcode == "PURE":
            pts = [("CS", cp_365, prio)]
        else:
            # NovaCare CS+ACC; Skyline CS+ACC (Aditya leaves 18 Dec, no backup)
            pts = [("CS", cp_365, prio), ("ACC", cp_365, ProcessPriority.NORMAL)]
        b, ps = add_brand_and_procs(bname, bcode, pname, pts)
        all_brands[bcode] = (b, ps)
        for p in ps.values():
            assign(owner_code, p, AssignmentType.PRIMARY)
            if backup_code:
                assign(backup_code, p, AssignmentType.BACKUP)
        # Pod lead also provides secondary backup on Veloce so Pod Alpha floaters aren't overloaded
        if bcode == "VELO":
            for p in ps.values():
                assign("E001", p, AssignmentType.BACKUP)

    # Pattern B: 10 Single-resource, Sundays & holidays off (MON_SAT_EXCEPT_HOLIDAYS) (20 processes)
    mon_sat_specs = [
        ("Urbanloop", "URBN", "Alpha", "E004", "E009", ["CS", "RET"]),
        ("Mintly", "MINT", "Alpha", "E001", "E009", ["CS", "ACC"]),
        ("LoomCraft", "LOOM", "Bravo", "E012", "E018", ["CS", "RET"]),
        ("CedarHome", "CEDR", "Bravo", "E010", "E018", ["CS", "ACC"]),
        ("BreezeCo", "BREZ", "Charlie", "E022", "E027", ["CS", "RET"]),
        ("Oakwood", "OAKW", "Charlie", "E019", "E027", ["CS", "ACC"]),
        ("Sunridge", "SUNR", "Delta", "E030", "E036", ["CS", "RET"]),
        ("AmberBox", "AMBR", "Delta", "E028", "E036", ["CS", "ACC"]),
        ("VelvetCo", "VELV", "Delta", "E032", "E036", ["CS", "RET"]),
        ("CloudNine", "CLD9", "Delta", "E034", "E036", ["CS", "RET"]),
    ]
    for bname, bcode, pname, owner_code, backup_code, pt_list in mon_sat_specs:
        b, ps = add_brand_and_procs(
            bname,
            bcode,
            pname,
            [(pt, cp_mon_sat, ProcessPriority.NORMAL) for pt in pt_list],
        )
        all_brands[bcode] = (b, ps)
        for p in ps.values():
            assign(owner_code, p, AssignmentType.PRIMARY)
            assign(backup_code, p, AssignmentType.BACKUP)
            if bcode == "LOOM":
                assign("E010", p, AssignmentType.BACKUP)
            elif bcode == "VELV":
                assign("E028", p, AssignmentType.BACKUP)

    # Pattern C: 8 Single-resource, DAILY_EXCEPT_HOLIDAYS (with Pod Lead / peer backups so routine offs stay covered)
    daily_ex_specs = [
        ("Zenith", "ZENI", "Alpha", "E003", "E009", "E001", ["CS", "RET"]),
        ("PulseFit", "PULS", "Alpha", "E001", "E009", "E007", ["CS", "NDR"]),
        ("AuraSkin", "AURA", "Bravo", "E015", "E018", "E010", ["CS", "ACC"]),
        ("FrostBite", "FRST", "Bravo", "E016", "E018", "E010", ["CS", "RET"]),
        ("TerraWear", "TERA", "Charlie", "E024", "E027", "E019", ["CS", "RET"]),
        ("BloomCo", "BLOM", "Charlie", "E025", "E027", "E019", ["CS", "ACC"]),
        ("DriftGoods", "DRFT", "Delta", "E033", "E036", "E028", ["CS", "ACC"]),
        ("PixelMart", "PIXL", "Delta", "E035", "E036", "E028", ["CS", "NDR"]),
    ]
    for bname, bcode, pname, owner_code, backup_code, lead_backup, pt_list in daily_ex_specs:
        b, ps = add_brand_and_procs(
            bname,
            bcode,
            pname,
            [(pt, cp_daily_ex_hol, ProcessPriority.NORMAL) for pt in pt_list],
        )
        all_brands[bcode] = (b, ps)
        for p in ps.values():
            assign(owner_code, p, AssignmentType.PRIMARY)
            assign(backup_code, p, AssignmentType.BACKUP)
            assign(lead_backup, p, AssignmentType.BACKUP)

    # Pattern D: 3 Two-employee split-process brands (2 with mixed calendars!) -> 8 processes
    # Brand 25: NorthStar (Mixed: CS=365, ACC=Mon-Sat)
    b, ps = add_brand_and_procs(
        "NorthStar",
        "NRTH",
        "Alpha",
        [("CS", cp_365, ProcessPriority.HIGH), ("ACC", cp_mon_sat, ProcessPriority.NORMAL)],
    )
    all_brands["NRTH"] = (b, ps)
    assign("E007", ps["CS"], AssignmentType.PRIMARY)
    assign("E008", ps["ACC"], AssignmentType.PRIMARY)
    assign("E009", ps["CS"], AssignmentType.BACKUP)
    assign("E007", ps["ACC"], AssignmentType.BACKUP)
    assign("E001", ps["ACC"], AssignmentType.BACKUP)

    # Brand 26: Crestline (Mixed: CS=365, ACC=Mon-Sat unassigned setup problem, NDR=Mon-Sat joiner Om)
    b, ps = add_brand_and_procs(
        "Crestline",
        "CRST",
        "Bravo",
        [
            ("CS", cp_365, ProcessPriority.HIGH),
            ("ACC", cp_mon_sat, ProcessPriority.NORMAL),
            ("NDR", cp_mon_sat, ProcessPriority.NORMAL),
        ],
    )
    all_brands["CRST"] = (b, ps)
    assign("E014", ps["CS"], AssignmentType.PRIMARY)
    # Deliberate SETUP problem: Crestline ACC has nobody assigned.
    assign("E014", ps["NDR"], AssignmentType.PRIMARY)  # Tara covers NDR so the joiner does not create extra gaps
    assign("E017", ps["NDR"], AssignmentType.PRIMARY, start=date(2026, 12, 16))  # Om joins mid-month
    assign("E010", ps["CS"], AssignmentType.BACKUP)
    assign("E010", ps["NDR"], AssignmentType.BACKUP)
    assign("E018", ps["NDR"], AssignmentType.BACKUP)
    assign("E011", ps["NDR"], AssignmentType.BACKUP)

    # Brand 27: MapleRun (CS + ACC + RET, daily ex hol)
    b, ps = add_brand_and_procs(
        "MapleRun",
        "MAPL",
        "Charlie",
        [
            ("CS", cp_daily_ex_hol, ProcessPriority.NORMAL),
            ("ACC", cp_daily_ex_hol, ProcessPriority.NORMAL),
            ("RET", cp_daily_ex_hol, ProcessPriority.NORMAL),
        ],
    )
    all_brands["MAPL"] = (b, ps)
    assign("E020", ps["CS"], AssignmentType.PRIMARY)
    assign("E023", ps["ACC"], AssignmentType.PRIMARY)
    assign("E026", ps["RET"], AssignmentType.PRIMARY)
    assign("E027", ps["CS"], AssignmentType.BACKUP)
    assign("E027", ps["ACC"], AssignmentType.BACKUP)
    assign("E027", ps["RET"], AssignmentType.BACKUP)
    assign("E024", ps["RET"], AssignmentType.BACKUP)

    # Pattern E: 1 Three-employee split-process brand -> 3 processes
    # Brand 28: AtlasGoods (CS, ACC, NDR each with dedicated owner)
    b, ps = add_brand_and_procs(
        "AtlasGoods",
        "ATLS",
        "Delta",
        [
            ("CS", cp_365, ProcessPriority.HIGH),
            ("ACC", cp_daily_ex_hol, ProcessPriority.NORMAL),
            ("NDR", cp_mon_sat, ProcessPriority.NORMAL),
        ],
    )
    all_brands["ATLS"] = (b, ps)
    assign("E029", ps["CS"], AssignmentType.PRIMARY)
    assign("E031", ps["ACC"], AssignmentType.PRIMARY)
    assign("E035", ps["NDR"], AssignmentType.PRIMARY)
    assign("E036", ps["CS"], AssignmentType.BACKUP)
    assign("E028", ps["ACC"], AssignmentType.BACKUP)
    assign("E036", ps["ACC"], AssignmentType.BACKUP)
    assign("E028", ps["NDR"], AssignmentType.BACKUP)
    assign("E036", ps["NDR"], AssignmentType.BACKUP)

    # Pattern F: 2 Multiple-employees-on-one-shared-process brands -> 5 processes (total = 62)
    # Brand 29: ApexGear (CS shared by Rohan & Sana with Monday min 2 & Friday min 2; ACC, RET)
    b, ps = add_brand_and_procs(
        "ApexGear",
        "APEX",
        "Alpha",
        [
            ("CS", cp_365, ProcessPriority.HIGH),
            ("ACC", cp_mon_sat, ProcessPriority.NORMAL),
            ("RET", cp_mon_sat, ProcessPriority.NORMAL),
        ],
    )
    all_brands["APEX"] = (b, ps)
    assign("E003", ps["CS"], AssignmentType.PRIMARY)  # Rohan
    assign("E008", ps["CS"], AssignmentType.PRIMARY)  # Sana (prefers Monday off)
    assign("E001", ps["CS"], AssignmentType.BACKUP)
    assign("E009", ps["CS"], AssignmentType.BACKUP)
    assign("E008", ps["ACC"], AssignmentType.PRIMARY)
    assign("E007", ps["ACC"], AssignmentType.BACKUP)
    assign("E001", ps["ACC"], AssignmentType.BACKUP)
    assign("E003", ps["RET"], AssignmentType.PRIMARY)
    assign("E008", ps["RET"], AssignmentType.BACKUP)
    assign("E009", ps["RET"], AssignmentType.BACKUP)
    assign("E001", ps["RET"], AssignmentType.BACKUP)
    assign("E005", ps["RET"], AssignmentType.BACKUP)
    db.add(CoverageRule(process_id=ps["CS"].id, weekday=0, min_staff=2, note="Monday peak"))
    db.add(CoverageRule(process_id=ps["CS"].id, weekday=4, min_staff=2, note="Friday peak"))

    # Brand 30: PeakShop (CS shared by Kavya & Nikhil with Monday min 2; RET)
    b, ps = add_brand_and_procs(
        "PeakShop",
        "PEAK",
        "Delta",
        [
            ("CS", cp_daily_ex_hol, ProcessPriority.NORMAL),
            ("RET", cp_mon_sat, ProcessPriority.NORMAL),
        ],
    )
    all_brands["PEAK"] = (b, ps)
    assign("E030", ps["CS"], AssignmentType.PRIMARY)
    assign("E033", ps["CS"], AssignmentType.PRIMARY)
    assign("E028", ps["CS"], AssignmentType.BACKUP)
    assign("E036", ps["CS"], AssignmentType.BACKUP)
    assign("E032", ps["RET"], AssignmentType.PRIMARY)
    assign("E034", ps["RET"], AssignmentType.BACKUP)
    assign("E028", ps["RET"], AssignmentType.BACKUP)
    assign("E036", ps["RET"], AssignmentType.BACKUP)
    db.add(CoverageRule(process_id=ps["CS"].id, weekday=0, min_staff=2, note="Monday min 2"))

    # 8. Comp-off ledger balance for one employee so COMP_OFF leave is backed by balance
    db.add(
        CompOffLedger(
            employee_id=emp_by_code["E014"].id,
            date=date(2026, 11, 24),
            delta=1,
            source="HOLIDAY_WORK",
            note="Carry-over holiday work credit",
        )
    )

    # 9. Leaves for 2026-12 demonstrating Section 12.3 conditions:
    leave_defs = [
        # Sole 365 resource Kabir (Veloce) planned leave -> gap filled by floater Isha
        ("E005", date(2026, 12, 10), date(2026, 12, 11), LeaveType.PLANNED_LEAVE, LeaveStatus.APPROVED, "Family trip"),
        # Sole 365 resource Aarav (Glowbar) PENDING leave -> what-if preview & demo approval
        ("E002", date(2026, 12, 14), date(2026, 12, 16), LeaveType.PLANNED_LEAVE, LeaveStatus.PENDING, "Wedding travel"),
        # Unavoidable gap: Zoya (Kinetix, OTHER, no backup) approved leave
        ("E006", date(2026, 12, 18), date(2026, 12, 18), LeaveType.SICK, LeaveStatus.APPROVED, "Medical appointment"),
        # Two brands needing same backup Vikram on 2026-12-22 (NovaCare HIGH vs PureLeaf NORMAL)
        ("E011", date(2026, 12, 22), date(2026, 12, 22), LeaveType.PLANNED_LEAVE, LeaveStatus.APPROVED, "Personal day"),
        ("E013", date(2026, 12, 22), date(2026, 12, 22), LeaveType.PLANNED_LEAVE, LeaveStatus.APPROVED, "Personal day"),
        # Approved COMP_OFF leave for Tara (backed by comp_off_ledger +1)
        ("E014", date(2026, 12, 21), date(2026, 12, 21), LeaveType.COMP_OFF, LeaveStatus.APPROVED, "Comp-off for holiday work"),
        # Regular planned leave on multi-resource/Mon-Sat brand
        ("E024", date(2026, 12, 28), date(2026, 12, 29), LeaveType.PLANNED_LEAVE, LeaveStatus.APPROVED, "Year-end break"),
    ]
    for ecode, s_d, e_d, ltype, lstatus, reason in leave_defs:
        db.add(
            Leave(
                employee_id=emp_by_code[ecode].id,
                start_date=s_d,
                end_date=e_d,
                type=ltype,
                status=lstatus,
                reason=reason,
            )
        )

    db.commit()

    if with_initial_rosters:
        _seed_plan_for_month(db, "2026-11", "November 2026 Published", PlanStatus.PUBLISHED)
        _seed_plan_for_month(db, "2026-12", "December 2026 Draft v1", PlanStatus.DRAFT)
        db.commit()

    return {
        "pods": len(pods),
        "employees": len(emp_by_code),
        "brands": len(all_brands),
        "processes": db.execute(select(func.count(Process.id))).scalar_one(),
        "holidays": len(holiday_defs),
        "leaves": len(leave_defs),
    }


def seed_if_empty() -> dict[str, int] | None:
    Base.metadata.create_all(bind=engine)
    with session_scope() as db:
        return seed_database(db, with_initial_rosters=False)


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    with session_scope() as db:
        summary = seed_database(db, with_initial_rosters=True)
        print("Seed summary:", summary)
