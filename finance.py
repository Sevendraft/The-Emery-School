"""Fee records and clearance. Payments are recorded by staff, not collected online.
Amounts are stored in pesewas to avoid rounding errors."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for

from models import db, Student, record_audit
from review import login_required, now

finance = Blueprint("finance", __name__, url_prefix="/staff/fees")

class FeeEntry(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.ForeignKey("student.id"), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    academic_year_id = db.Column(db.ForeignKey("academic_year.id"), nullable=True, index=True)
    term_id = db.Column(db.ForeignKey("academic_term.id"), nullable=True, index=True)
    kind = db.Column(db.String(10), nullable=False)  # charge, payment or waiver
    pesewas = db.Column(db.Integer, nullable=False, default=0)
    note = db.Column(db.String(200), nullable=False)  # description or reason
    payment_channel = db.Column(db.String(40))  # e.g. Bank deposit, Cash, Mobile Money
    receipt_number = db.Column(db.String(80))
    recorded_by = db.Column(db.String(254), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

class ProgrammeFee(db.Model):
    """Default semester fee billed per programme; amounts may differ per programme."""
    __tablename__ = "programme_fee"
    id = db.Column(db.Integer, primary_key=True)
    programme_id = db.Column(db.ForeignKey("programme.id"), nullable=False)
    semester = db.Column(db.Integer, nullable=False)
    amount_pesewas = db.Column(db.Integer, nullable=False, default=0)


def _account_rows(student_id, semester, term_id=None):
    """Raw ledger rows and pesewas totals for one account scope."""
    query = FeeEntry.query.filter_by(student_id=student_id, semester=semester)
    if term_id is not None:
        term_rows = query.filter_by(term_id=term_id).order_by(FeeEntry.id).all()
        # Only map legacy entries automatically when this semester exists once in the
        # database. If multiple academic years exist, their destination is ambiguous
        # and Finance must assign each entry explicitly before it can affect clearance.
        if term_rows:
            rows = term_rows
        else:
            from college_academics import AcademicTerm
            semester_term_count = AcademicTerm.query.filter_by(semester=semester).count()
            rows = (query.filter(FeeEntry.term_id.is_(None), FeeEntry.academic_year_id.is_(None))
                    .order_by(FeeEntry.id).all() if semester_term_count <= 1 else [])
    else:
        rows = query.order_by(FeeEntry.id).all()
    total = lambda kind: sum(r.pesewas for r in rows if r.kind == kind)
    return {"rows": rows, "charged": total("charge"), "paid": total("payment"),
            "waived": any(r.kind == "waiver" for r in rows)}


def _credit_pesewas(student_id, term_id):
    """Prepayment credit carried into a term.

    Overpayments on earlier terms accumulate as credit and are consumed by
    later charges in date order — so a student who pays GHS 500 extra in
    Semester 1 owes GHS 500 less in Semester 2.
    """
    from college_academics import AcademicTerm
    term = db.session.get(AcademicTerm, term_id)
    if not term:
        return 0
    earlier = (AcademicTerm.query.join(AcademicTerm.year)
               .filter(AcademicTerm.start_date < term.start_date)
               .order_by(AcademicTerm.start_date, AcademicTerm.id).all())
    carry = 0
    for earlier_term in earlier:
        raw = _account_rows(student_id, earlier_term.semester, earlier_term.id)
        carry += 0 if raw["waived"] else raw["charged"] - raw["paid"]
    return max(0, -carry)


def account(student_id, semester, term_id=None):
    raw = _account_rows(student_id, semester, term_id)
    charged, paid = raw["charged"], raw["paid"]
    waived = raw["waived"]
    credit = _credit_pesewas(student_id, term_id) if term_id is not None else 0
    balance = 0 if waived else max(0, charged - paid - credit)
    cleared = waived or (charged > 0 and paid + credit >= charged)
    return {"rows": raw["rows"], "balance": balance / 100, "cleared": cleared,
            "charged": charged / 100, "paid": paid / 100, "waived": waived,
            "credit": credit / 100}


def overall_position(student_id):
    """Signed overall fee position in GHS across all academic terms.

    Negative = amount still owed, 0 = cleared, positive = credit carried
    forward (overpayments reduce the next semester's bill automatically).
    """
    from college_academics import AcademicTerm
    charged = paid = 0.0
    for term in AcademicTerm.query.all():
        a = account(student_id, term.semester, term.id)
        paid += a["paid"]
        if not a["waived"]:
            charged += a["charged"]
    return paid - charged


def fee_positions(student_ids=None):
    """Aggregate fee positions per student per term without loading ledger rows.

    One GROUP BY query feeds the balance math, so directory pages stay fast at
    thousands of students. Applies the same rules as account(): unlinked legacy
    entries map into a term only when the term has no entries of its own and the
    semester exists once; surplus payments on earlier terms become credit.

    Returns {student_id: {term_id: {charged, paid, waived, credit, balance,
    cleared}}} with amounts in GHS.
    """
    from sqlalchemy import func
    from college_academics import AcademicTerm
    terms = (AcademicTerm.query.join(AcademicTerm.year)
             .order_by(AcademicTerm.start_date, AcademicTerm.id).all())
    semester_counts = {}
    for t in terms:
        semester_counts[t.semester] = semester_counts.get(t.semester, 0) + 1
    query = (db.session.query(FeeEntry.student_id, FeeEntry.term_id,
                              FeeEntry.academic_year_id, FeeEntry.semester,
                              FeeEntry.kind, func.sum(FeeEntry.pesewas))
             .group_by(FeeEntry.student_id, FeeEntry.term_id,
                       FeeEntry.academic_year_id, FeeEntry.semester,
                       FeeEntry.kind))
    if student_ids is not None:
        query = query.filter(FeeEntry.student_id.in_(list(student_ids)))
    term_buckets, legacy_buckets = {}, {}
    for sid, term_id, year_id, sem, kind, total in query.all():
        if term_id is None:
            if year_id is not None:
                continue
            bucket = legacy_buckets.setdefault(
                (sid, sem), {"charged": 0, "paid": 0, "waived": False})
        else:
            bucket = term_buckets.setdefault(
                (sid, term_id), {"charged": 0, "paid": 0, "waived": False})
        if kind == "charge":
            bucket["charged"] += total
        elif kind == "payment":
            bucket["paid"] += total
        elif kind == "waiver":
            bucket["waived"] = True
    nets = {}
    for t in terms:
        sids = {sid for (sid, tid) in term_buckets if tid == t.id}
        if semester_counts[t.semester] <= 1:
            sids |= {sid for (sid, sem) in legacy_buckets if sem == t.semester}
        for sid in sids:
            bucket = term_buckets.get((sid, t.id))
            if bucket is None and semester_counts[t.semester] <= 1:
                bucket = legacy_buckets.get((sid, t.semester))
            if bucket is not None:
                nets.setdefault(sid, []).append((t, bucket))
    positions = {}
    for sid, items in nets.items():
        carry, pos = 0, {}
        for t, b in items:  # items are already in chronological term order
            charged, paid, waived = b["charged"], b["paid"], b["waived"]
            credit = max(0, -carry)
            net = 0 if waived else charged - paid
            pos[t.id] = {
                "charged": charged / 100, "paid": paid / 100, "waived": waived,
                "credit": credit / 100,
                "balance": (0 if waived else max(0, net - credit)) / 100,
                "cleared": waived or (charged > 0 and paid + credit >= charged),
            }
            carry += net
        positions[sid] = pos
    return positions

@finance.before_request
@login_required
def only_finance():
    if g.staff.role != "finance":
        abort(403)

@finance.get("/search")
def search_students():
    """Type-ahead student lookup for the fee desk."""
    from sqlalchemy import or_
    q = request.args.get("q", "").strip()[:80]
    if not q:
        return jsonify([])
    students = (Student.query.filter(or_(
        Student.index_number.ilike(f"%{q}%"),
        Student.full_name.ilike(f"%{q}%")))
        .order_by(Student.index_number).limit(8).all())
    positions = fee_positions([s.id for s in students])
    results = []
    for s in students:
        pos = positions.get(s.id, {})
        results.append({
            "id": s.id, "index_number": s.index_number, "full_name": s.full_name,
            "owing": round(sum(a["balance"] for a in pos.values()), 2),
            "billed": any(a["charged"] > 0 for a in pos.values()),
        })
    return jsonify(results)


@finance.get("/")
def students():
    from college_academics import AcademicTerm
    from sqlalchemy import or_
    terms = (AcademicTerm.query.join(AcademicTerm.year)
             .order_by(AcademicTerm.start_date.desc()).all())
    q = request.args.get("q", "").strip()[:80]
    matched = Student.query.order_by(Student.index_number)
    if q:
        matched = matched.filter(or_(
            Student.index_number.ilike(f"%{q}%"),
            Student.full_name.ilike(f"%{q}%")))
    matched_students = matched.all()
    positions = fee_positions([s.id for s in matched_students])
    rows = []
    for s in matched_students:
        pos = positions.get(s.id, {})
        accounts = [(t, pos.get(t.id, {})) for t in terms]
        owing_terms = [(t, a) for t, a in accounts if a.get("balance", 0) > 0]
        billed = [a for _, a in accounts if a.get("charged", 0) > 0]
        rows.append({
            "student": s,
            "charged": sum(a.get("charged", 0) for _, a in accounts),
            "paid": sum(a.get("paid", 0) for _, a in accounts),
            "owing": sum(a["balance"] for _, a in owing_terms),
            "owing_terms": owing_terms,
            "billed": bool(billed),
            "cleared": bool(billed) and all(a.get("cleared") for a in billed),
        })
    only_owing = request.args.get("owing") == "1"
    visible = [r for r in rows if r["owing"] > 0] if only_owing else rows
    owing_rows = [r for r in rows if r["owing"] > 0]
    per_page = 100
    total = len(visible)
    pages = max(1, -(-total // per_page))
    page = min(max(1, request.args.get("page", 1, type=int)), pages)
    page_rows = visible[(page - 1) * per_page: page * per_page]
    totals = {
        "charged": sum(r["charged"] for r in rows),
        "paid": sum(r["paid"] for r in rows),
        "owing": sum(r["owing"] for r in rows),
        "owing_students": len(owing_rows),
    }
    return render_template("learning/fee_students.html",
                           rows=page_rows, owing_rows=owing_rows, totals=totals,
                           terms=terms, only_owing=only_owing, q=q,
                           page=page, pages=pages, total=total)

@finance.route("/<int:student_id>", methods=["GET", "POST"])
def student(student_id):
    found = db.get_or_404(Student, student_id)
    if request.method == "POST":
        try:
            kind = request.form["kind"]
            note = request.form["note"].strip()[:200]
            term_id = request.form.get("term_id", type=int)
            term = None
            if term_id:
                from college_academics import AcademicTerm
                term = db.get_or_404(AcademicTerm, term_id)
                semester = term.semester
                if term.year.is_closed:
                    abort(400)
            else:
                semester = int(request.form["semester"])
            channel = request.form.get("payment_channel", "").strip()[:40] or None
            receipt = request.form.get("receipt_number", "").strip()[:80] or None
            amount = Decimal("0") if kind == "waiver" else Decimal(request.form.get("amount") or "0")
            if (semester not in (1, 2) or kind not in ("charge", "payment", "waiver") or not note
                    or not amount.is_finite() or amount > 1_000_000
                    or (kind != "waiver" and amount <= 0)
                    or (kind == "payment" and (not channel or not receipt))):
                raise ValueError
        except (KeyError, ValueError, InvalidOperation):
            flash("Check the entry. A description is required, and payments need "
                  "a channel and receipt number.")
        else:
            entry = FeeEntry(student_id=student_id, semester=semester,
                             academic_year_id=term.academic_year_id if term else None,
                             term_id=term.id if term else None, kind=kind,
                             pesewas=int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
                             note=note,
                             payment_channel=channel if kind == "payment" else None,
                             receipt_number=receipt if kind == "payment" else None,
                             recorded_by=g.staff.email)
            db.session.add(entry)
            db.session.flush()
            record_audit("fee_entry_created", "FeeEntry", entry.id, {
                "student_id": student_id, "semester": semester, "term_id": term.id if term else None,
                "kind": kind, "pesewas": entry.pesewas, "note": note,
                "payment_channel": entry.payment_channel, "receipt_number": entry.receipt_number
            })
            db.session.commit()
        return redirect(url_for("finance.student", student_id=student_id))
    from college_academics import AcademicTerm
    terms = AcademicTerm.query.join(AcademicTerm.year).order_by(AcademicTerm.start_date.desc()).all()
    accounts = {t.id: account(student_id, t.semester, t.id) for t in terms}
    legacy_accounts = {n: account(student_id, n) for n in (1, 2)}
    unlinked_entries = [e for a in legacy_accounts.values() for e in a["rows"]
                        if e.term_id is None]
    totals = {
        "charged": sum(a["charged"] for a in accounts.values()),
        "paid": sum(a["paid"] for a in accounts.values()),
        "balance": sum(a["balance"] for a in accounts.values()),
        "billed": any(a["charged"] > 0 for a in accounts.values()),
        "cleared": all(a["cleared"] for a in accounts.values() if a["charged"] > 0),
    }
    return render_template("learning/fee_student.html", s=found, terms=terms,
                           accounts=accounts, legacy_accounts=legacy_accounts,
                           unlinked_entries=unlinked_entries, totals=totals)


@finance.post("/<int:student_id>/entries/<int:entry_id>/assign-term")
def assign_legacy_entry(student_id, entry_id):
    entry = db.get_or_404(FeeEntry, entry_id)
    if entry.student_id != student_id or entry.term_id is not None:
        abort(400)
    from college_academics import AcademicTerm
    term = db.get_or_404(AcademicTerm, request.form.get("term_id", type=int))
    if term.semester != entry.semester:
        abort(400)
    entry.term_id, entry.academic_year_id = term.id, term.academic_year_id
    record_audit("legacy_fee_entry_assigned_to_term", "FeeEntry", entry.id, {
        "student_id": student_id, "term_id": term.id, "academic_year_id": term.academic_year_id
    })
    db.session.commit()
    flash("Historical fee entry assigned to the selected academic term.")
    return redirect(url_for("finance.student", student_id=student_id))

@finance.get("/reports")
def reports():
    from sqlalchemy import func
    rows = db.session.query(FeeEntry.kind, func.count(FeeEntry.id),
        func.coalesce(func.sum(FeeEntry.pesewas), 0)).group_by(FeeEntry.kind).all()
    totals = {kind: {"count": count, "amount": amount / 100}
              for kind, count, amount in rows}
    from college_academics import AcademicTerm
    term_rows = (db.session.query(AcademicTerm, FeeEntry.kind, func.coalesce(func.sum(FeeEntry.pesewas), 0))
                 .join(FeeEntry, FeeEntry.term_id == AcademicTerm.id)
                 .group_by(AcademicTerm.id, FeeEntry.kind)
                 .order_by(AcademicTerm.start_date.desc()).all())
    by_term = {}
    for term, kind, amount in term_rows:
        by_term.setdefault(term.id, {"term": term, "amounts": {}})["amounts"][kind] = amount / 100
    legacy = db.session.query(FeeEntry.kind, func.coalesce(func.sum(FeeEntry.pesewas), 0))\
        .filter(FeeEntry.term_id.is_(None)).group_by(FeeEntry.kind).all()
    legacy_totals = {kind: amount / 100 for kind, amount in legacy}
    return render_template("learning/fee_reports.html",
                           totals=totals, by_term=by_term, legacy_totals=legacy_totals)


# ---------- programme fee structure & bulk semester billing ----------

def _parse_amount(raw):
    try:
        amount = Decimal((raw or "").strip())
    except InvalidOperation:
        return None
    if not amount.is_finite() or amount < 0 or amount > 1_000_000:
        return None
    return amount


@finance.get("/structure")
def fee_structure():
    from models import Programme
    programmes = Programme.query.order_by(Programme.code).all()
    fees = {(f.programme_id, f.semester): f for f in ProgrammeFee.query.all()}
    return render_template("learning/fee_structure.html",
                           programmes=programmes, fees=fees)


@finance.post("/structure")
def save_fee_structure():
    from models import Programme
    changed = 0
    for programme in Programme.query.all():
        for semester in (1, 2):
            raw = request.form.get(f"amount_{programme.id}_{semester}", "").strip()
            if not raw:
                continue
            amount = _parse_amount(raw)
            if amount is None:
                flash(f"Check the amount for {programme.code} semester {semester}.", "error")
                return redirect(url_for("finance.fee_structure"))
            fee = ProgrammeFee.query.filter_by(
                programme_id=programme.id, semester=semester).first()
            pesewas = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            if fee:
                fee.amount_pesewas = pesewas
            else:
                db.session.add(ProgrammeFee(programme_id=programme.id,
                                            semester=semester, amount_pesewas=pesewas))
            changed += 1
    if changed:
        record_audit("programme_fees_updated", "ProgrammeFee", None,
                     {"entries": changed})
        db.session.commit()
        flash("Programme fee structure saved.", "success")
    return redirect(url_for("finance.fee_structure"))


@finance.route("/bill", methods=["GET", "POST"])
def bill_semester():
    from college_academics import AcademicTerm
    from models import Programme
    terms = (AcademicTerm.query.join(AcademicTerm.year)
             .filter(AcademicTerm.year.has(is_closed=False))
             .order_by(AcademicTerm.start_date.desc()).all())
    if request.method == "POST":
        term = db.get_or_404(AcademicTerm, request.form.get("term_id", type=int) or 0)
        if term.year.is_closed:
            abort(400)
        created = skipped = 0
        for programme in Programme.query.all():
            amount = _parse_amount(request.form.get(f"amount_{programme.id}", ""))
            if amount is None or amount <= 0:
                continue
            pesewas = int((amount * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            students = Student.query.filter_by(programme_id=programme.id,
                                               status="active").all()
            positions = fee_positions([st.id for st in students])
            for st in students:
                # skip when the resolved account already has charges — this also
                # catches legacy unlinked entries that map into this term
                if positions.get(st.id, {}).get(term.id, {}).get("charged", 0) > 0:
                    skipped += 1
                    continue
                entry = FeeEntry(
                    student_id=st.id, semester=term.semester, kind="charge",
                    pesewas=pesewas,
                    note=f"{term.year.name} Semester {term.semester} fees — {programme.code}",
                    academic_year_id=term.academic_year_id, term_id=term.id,
                    recorded_by=g.staff.email)
                db.session.add(entry)
                db.session.flush()
                record_audit("fee_entry_created", "FeeEntry", entry.id, {
                    "student_id": st.id, "semester": term.semester,
                    "term_id": term.id, "kind": "charge", "pesewas": pesewas,
                    "note": entry.note, "bulk_billing": True})
                created += 1
        record_audit("semester_fees_billed", "AcademicTerm", term.id, {
            "created": created, "skipped": skipped})
        db.session.commit()
        flash(f"Billed {created} student(s); {skipped} already had a charge "
              f"for this term.", "success")
        return redirect(url_for("finance.bill_semester", term_id=term.id))

    term_id = request.args.get("term_id", type=int)
    term = db.session.get(AcademicTerm, term_id) if term_id else None
    rows = []
    if term and not term.year.is_closed:
        fees = {(f.programme_id, f.semester): f for f in ProgrammeFee.query.all()}
        for programme in Programme.query.order_by(Programme.code).all():
            students = Student.query.filter_by(programme_id=programme.id,
                                               status="active").all()
            fee = fees.get((programme.id, term.semester))
            positions = fee_positions([st.id for st in students])
            billed = sum(1 for st in students
                         if positions.get(st.id, {}).get(term.id, {})
                         .get("charged", 0) > 0)
            rows.append({"programme": programme, "students": students,
                         "suggested": (fee.amount_pesewas / 100) if fee else None,
                         "already_billed": billed})
    return render_template("learning/fee_bill.html", terms=terms, term=term,
                           rows=rows)
