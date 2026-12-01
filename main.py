Bill Splitter - SmartCommunity Hack (Streamlit version)
Run:  streamlit run app.py

import csv
import io
import json
import random
from datetime import date, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

# ----------------------------------------------------------------------------
# STEP 1: Constants & data model
# ----------------------------------------------------------------------------
DATA_FILE = Path("bills.json")
CATEGORIES = ["Food", "Travel", "Rent", "Utilities", "Entertainment", "Groceries", "Other"]
STATUSES = ["Pending", "Settled"]
REQUIRED_COLS = ["title", "category", "total", "tip_percent", "people", "date"]


# ----------------------------------------------------------------------------
# STEP 2: Persistence (JSON) with corrupted-file handling
# ----------------------------------------------------------------------------
def save_bills(bills):
    DATA_FILE.write_text(json.dumps(bills, indent=2), encoding="utf-8")


def load_bills():
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("Root must be a list")
        return data
    except FileNotFoundError:
        save_bills([])
        return []
    except (json.JSONDecodeError, ValueError):
        DATA_FILE.rename(DATA_FILE.with_suffix(".corrupt.json"))  # keep backup
        st.warning("bills.json corrupted ayyindi. Backup save chesi, new file create chesam.")
        save_bills([])
        return []


# ----------------------------------------------------------------------------
# STEP 3: Defensive validation
# ----------------------------------------------------------------------------
def validate_bill(title, category, total, tip_percent, people, bill_date, due_date):
    """Returns list of error messages (empty list = valid)."""
    errors = []
    if not isinstance(title, str) or not title.strip():
        errors.append("Title blank undakoodadu.")
    elif len(title.strip()) > 50:
        errors.append("Title 50 characters lopu undali.")
    if category not in CATEGORIES:
        errors.append(f"Category must be one of {CATEGORIES}.")
    if not isinstance(total, (int, float)) or not (0.01 <= total <= 100000):
        errors.append("Total 0.01 nundi 100000 madhya undali.")
    if not isinstance(tip_percent, (int, float)) or not (0 <= tip_percent <= 100):
        errors.append("Tip % 0 nundi 100 madhya undali.")
    if not isinstance(people, int) or not (1 <= people <= 50):
        errors.append("People count 1 nundi 50 madhya (whole number) undali.")
    if due_date and bill_date and due_date < bill_date:
        errors.append("Due date, bill date kante mundu undakoodadu.")
    return errors


# ----------------------------------------------------------------------------
# STEP 4: Core business logic
# ----------------------------------------------------------------------------
def calculate_split(total, tip_percent, people):
    tip_amount = round(total * tip_percent / 100, 2)
    grand_total = round(total + tip_amount, 2)
    per_person = round(grand_total / people, 2)
    rounding_diff = round(grand_total - per_person * people, 2)  # leftover paise
    return {
        "tip_amount": tip_amount,
        "grand_total": grand_total,
        "per_person": per_person,
        "rounding_diff": rounding_diff,
    }


def build_record(bills, title, category, total, tip_percent, people, bill_date, due_date, status="Pending"):
    calc = calculate_split(total, tip_percent, people)
    next_id = max((b["id"] for b in bills), default=0) + 1
    return {
        "id": next_id,
        "title": title.strip(),
        "category": category,
        "total": round(total, 2),
        "tip_percent": tip_percent,
        "people": people,
        "date": bill_date.isoformat(),
        "due_date": due_date.isoformat() if due_date else "",
        "status": status,
        **calc,
    }


# ----------------------------------------------------------------------------
# STEP 5: Threshold warnings (stretch)
# ----------------------------------------------------------------------------
def get_warnings(bills, per_person_limit):
    warnings = []
    today = date.today().isoformat()
    for b in bills:
        if b["status"] == "Pending" and b.get("due_date") and b["due_date"] < today:
            warnings.append(f"OVERDUE: #{b['id']} {b['title']} (due {b['due_date']})")
        if b["per_person"] > per_person_limit:
            warnings.append(f"HIGH SHARE: #{b['id']} {b['title']} per person = {b['per_person']:.2f}")
        if b["tip_percent"] > 30:
            warnings.append(f"UNUSUAL TIP: #{b['id']} {b['title']} tip = {b['tip_percent']}%")
    return warnings


# ----------------------------------------------------------------------------
# STEP 6: Search / filter
# ----------------------------------------------------------------------------
def filter_bills(bills, keyword, categories, status):
    result = bills
    if keyword:
        k = keyword.lower()
        result = [b for b in result if k in b["title"].lower() or k in b["category"].lower()]
    if categories:
        result = [b for b in result if b["category"] in categories]
    if status != "All":
        result = [b for b in result if b["status"] == status]
    return result


# ----------------------------------------------------------------------------
# STEP 7: Summary + charts + exports
# ----------------------------------------------------------------------------
def to_df(bills):
    df = pd.DataFrame(bills)
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
    return df


def summary_stats(df):
    return {
        "Total bills": len(df),
        "Total spent (with tip)": round(df["grand_total"].sum(), 2),
        "Total tips": round(df["tip_amount"].sum(), 2),
        "Average bill": round(df["grand_total"].mean(), 2),
        "Average per person": round(df["per_person"].mean(), 2),
        "Highest bill": round(df["grand_total"].max(), 2),
        "Pending": int((df["status"] == "Pending").sum()),
        "Settled": int((df["status"] == "Settled").sum()),
    }


def trend_chart(df):
    monthly = df.set_index("date").resample("MS")["grand_total"].sum()
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.plot(monthly.index, monthly.values, marker="o")
    ax.set_title("Monthly Spending Trend")
    ax.set_ylabel("Total (with tip)")
    ax.grid(alpha=0.3)
    fig.autofmt_xdate()
    return fig


def category_chart(df):
    by_cat = df.groupby("category")["grand_total"].sum().sort_values()
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.barh(by_cat.index, by_cat.values)
    ax.set_title("Spending by Category")
    ax.set_xlabel("Total (with tip)")
    return fig


def tip_hist(df):
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.hist(df["tip_percent"], bins=10)
    ax.set_title("Tip % Distribution")
    ax.set_xlabel("Tip %")
    ax.set_ylabel("Number of bills")
    return fig


def export_markdown(df, stats):
    lines = ["# Bill Splitter Report", f"_Generated: {date.today()}_", "", "## Summary"]
    lines += [f"- **{k}**: {v}" for k, v in stats.items()]
    lines += ["", "## Bills", "| ID | Title | Category | Date | Grand Total | People | Per Person | Status |",
              "|---|---|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        lines.append(f"| {r['id']} | {r['title']} | {r['category']} | {r['date'].date()} | "
                     f"{r['grand_total']:.2f} | {r['people']} | {r['per_person']:.2f} | {r['status']} |")
    return "\n".join(lines)


def export_audit_log(df, warnings):
    lines = [f"AUDIT LOG - {date.today()}", "=" * 50]
    for _, r in df.iterrows():
        lines.append(f"#{r['id']} | {r['date'].date()} | {r['title']} | total={r['total']} "
                     f"tip={r['tip_percent']}% people={r['people']} share={r['per_person']} [{r['status']}]")
    lines += ["", "WARNINGS", "-" * 50] + (warnings or ["None"])
    return "\n".join(lines)


# ----------------------------------------------------------------------------
# STEP 8: Bulk CSV import with row-by-row error log (stretch)
# ----------------------------------------------------------------------------
def import_csv(file_bytes, bills):
    reader = csv.DictReader(io.StringIO(file_bytes.decode("utf-8-sig")))
    missing = [c for c in REQUIRED_COLS if c not in (reader.fieldnames or [])]
    if missing:
        return [], [{"row": 0, "error": f"Missing columns: {missing}"}]
    good, errors = [], []
    working = list(bills)
    for i, row in enumerate(reader, start=2):  # row 1 = header
        try:
            total = float(row["total"])
            tip = float(row["tip_percent"])
            people = int(row["people"])
            bdate = date.fromisoformat(row["date"].strip())
            ddate = date.fromisoformat(row["due_date"].strip()) if row.get("due_date", "").strip() else None
            status = row.get("status", "Pending").strip() or "Pending"
            if status not in STATUSES:
                raise ValueError(f"Invalid status '{status}'")
            errs = validate_bill(row["title"], row["category"].strip(), total, tip, people, bdate, ddate)
            if errs:
                raise ValueError("; ".join(errs))
            rec = build_record(working, row["title"], row["category"].strip(), total, tip, people, bdate, ddate, status)
            working.append(rec)
            good.append(rec)
        except (ValueError, TypeError) as e:
            errors.append({"row": i, "error": str(e)})
    return good, errors


# ----------------------------------------------------------------------------
# Sample data (30-50 entries incl. edge cases)
# ----------------------------------------------------------------------------
def generate_sample(bills, n=40):
    random.seed(7)
    titles = {"Food": ["Pizza night", "Biryani dinner", "Cafe meetup", "Team lunch"],
              "Travel": ["Cab to airport", "Goa trip stay", "Bus tickets"],
              "Rent": ["Flat rent", "PG share"],
              "Utilities": ["Electricity bill", "WiFi bill", "Water bill"],
              "Entertainment": ["Movie night", "Bowling", "Concert"],
              "Groceries": ["Weekly groceries", "BigBasket order"],
              "Other": ["Gift for friend", "Farewell party"]}
    new = []
    # edge cases first
    edge = [("Minimum bill", "Other", 0.01, 0, 1), ("Max people", "Food", 5000, 10, 50),
            ("Zero tip", "Food", 800, 0, 4), ("100% tip", "Food", 100, 100, 2),
            ("Huge bill", "Rent", 99999, 0, 3), ("Overdue rent", "Rent", 24000, 0, 4)]
    for t, c, tot, tip, ppl in edge:
        due = date.today() - timedelta(days=10) if t == "Overdue rent" else None
        new.append(build_record(bills + new, t, c, tot, tip, ppl, date.today() - timedelta(days=5), due))
    for _ in range(n - len(edge)):
        cat = random.choice(CATEGORIES)
        d = date.today() - timedelta(days=random.randint(0, 180))
        due = d + timedelta(days=random.randint(5, 30)) if random.random() < 0.6 else None
        status = random.choice(STATUSES)
        new.append(build_record(bills + new, random.choice(titles[cat]), cat,
                                round(random.uniform(150, 6000), 2), random.choice([0, 5, 10, 12, 15, 20]),
                                random.randint(2, 8), d, due, status))
    return new


# ----------------------------------------------------------------------------
# STEP 9: Streamlit UI (navigation = menu loop)
# ----------------------------------------------------------------------------
def main():
    st.set_page_config(page_title="Bill Splitter", page_icon="💸", layout="wide")
    st.title("💸 Bill Splitter")
    st.caption("SmartCommunity Hack | Split bills + tip, track, analyse")

    bills = load_bills()

    st.sidebar.header("Menu")
    page = st.sidebar.radio("Go to", ["Add Bill", "Quick Calculator", "View & Search",
                                      "Summary & Charts", "Import / Export"])
    limit = st.sidebar.number_input("Per-person warning limit", 100.0, 1_000_000.0, 5000.0, 100.0)

    warnings = get_warnings(bills, limit)
    if warnings:
        with st.sidebar.expander(f"⚠️ {len(warnings)} warnings"):
            for w in warnings:
                st.write(w)

    # ---------------- Add Bill ----------------
    if page == "Add Bill":
        st.subheader("Add a new bill")
        with st.form("add_form", clear_on_submit=False):
            c1, c2 = st.columns(2)
            title = c1.text_input("Title", max_chars=60)
            category = c2.selectbox("Category", CATEGORIES)
            total = c1.number_input("Bill amount", min_value=0.0, value=0.0, step=10.0)
            tip = c2.number_input("Tip %", min_value=0.0, max_value=100.0, value=10.0, step=1.0)
            people = c1.number_input("Number of people", min_value=1, max_value=50, value=2, step=1)
            bdate = c2.date_input("Bill date", value=date.today())
            use_due = c1.checkbox("Set due date")
            ddate = c2.date_input("Due date", value=date.today() + timedelta(days=7))
            submitted = st.form_submit_button("Calculate & Save")
        if submitted:
            due = ddate if use_due else None
            errors = validate_bill(title, category, float(total), float(tip), int(people), bdate, due)
            if errors:
                for e in errors:
                    st.error(e)
            else:
                rec = build_record(bills, title, category, float(total), float(tip), int(people), bdate, due)
                bills.append(rec)
                save_bills(bills)
                st.success("Saved!")
                m1, m2, m3 = st.columns(3)
                m1.metric("Tip", f"{rec['tip_amount']:.2f}")
                m2.metric("Grand total", f"{rec['grand_total']:.2f}")
                m3.metric("Each person pays", f"{rec['per_person']:.2f}")
                if rec["rounding_diff"]:
                    st.info(f"Rounding difference: {rec['rounding_diff']:.2f} (okka person adjust cheyyochu)")

    # ---------------- Quick Calculator ----------------
    elif page == "Quick Calculator":
        st.subheader("Quick split (save avvadu)")
        t = st.number_input("Bill amount", 0.01, 100000.0, 1000.0)
        tp = st.slider("Tip %", 0, 100, 10)
        p = st.number_input("People", 1, 50, 4)
        r = calculate_split(t, tp, int(p))
        st.metric("Each person pays", f"{r['per_person']:.2f}")
        st.write(r)

    # ---------------- View & Search ----------------
    elif page == "View & Search":
        st.subheader("Records")
        if not bills:
            st.info("No records yet. Add Bill page lo add cheyyandi, leda Import / Export lo sample data load cheyyandi.")
        else:
            c1, c2, c3 = st.columns(3)
            kw = c1.text_input("Keyword")
            cats = c2.multiselect("Category", CATEGORIES)
            stt = c3.selectbox("Status", ["All"] + STATUSES)
            res = filter_bills(bills, kw, cats, stt)
            st.write(f"{len(res)} result(s)")
            page_size = 10
            pages = max(1, -(-len(res) // page_size))
            pg = st.number_input("Page", 1, pages, 1)
            chunk = res[(pg - 1) * page_size: pg * page_size]
            if chunk:
                st.dataframe(pd.DataFrame(chunk), use_container_width=True, hide_index=True)
            st.markdown("**Update / delete**")
            ids = [b["id"] for b in bills]
            sel = st.selectbox("Bill ID", ids)
            a, b_ = st.columns(2)
            if a.button("Toggle Pending/Settled"):
                for b in bills:
                    if b["id"] == sel:
                        b["status"] = "Settled" if b["status"] == "Pending" else "Pending"
                save_bills(bills)
                st.rerun()
            if b_.button("Delete"):
                save_bills([b for b in bills if b["id"] != sel])
                st.rerun()

    # ---------------- Summary & Charts ----------------
    elif page == "Summary & Charts":
        st.subheader("Executive summary")
        if not bills:
            st.info("Data ledu. Mundu records add cheyyandi.")
        else:
            df = to_df(bills)
            stats = summary_stats(df)
            cols = st.columns(4)
            for i, (k, v) in enumerate(stats.items()):
                cols[i % 4].metric(k, v)
            st.dataframe(df.groupby("category").agg(bills=("id", "count"), total=("grand_total", "sum"),
                                                    avg_share=("per_person", "mean")).round(2),
                         use_container_width=True)
            c1, c2 = st.columns(2)
            c1.pyplot(trend_chart(df))
            c2.pyplot(category_chart(df))
            st.pyplot(tip_hist(df))

    # ---------------- Import / Export ----------------
    else:
        st.subheader("Import")
        up = st.file_uploader("Upload CSV (columns: title,category,total,tip_percent,people,date[,due_date,status])",
                              type="csv")
        if up and st.button("Import file"):
            good, errs = import_csv(up.getvalue(), bills)
            bills.extend(good)
            save_bills(bills)
            st.success(f"Imported {len(good)} rows.")
            if errs:
                st.error(f"{len(errs)} rows failed")
                edf = pd.DataFrame(errs)
                st.dataframe(edf, hide_index=True)
                st.download_button("Download error log", edf.to_csv(index=False), "import_errors.csv")
        if st.button("Load 40 sample records"):
            bills.extend(generate_sample(bills))
            save_bills(bills)
            st.success("Sample data added.")
            st.rerun()

        st.subheader("Export")
        if bills:
            df = to_df(bills)
            stats = summary_stats(df)
            e1, e2, e3 = st.columns(3)
            e1.download_button("Markdown report", export_markdown(df, stats), "report.md")
            e2.download_button("Audit log (.txt)", export_audit_log(df, warnings), "audit_log.txt")
            e3.download_button("CSV", df.to_csv(index=False), "bills.csv")
        else:
            st.info("Export cheyyadaniki data ledu.")


if __name__ == "__main__":
    main()"""Bill Splitter - SmartCommunity Hack (Streamlit version)
Run:  streamlit run app.py
"""
import csv
import io
import json
import random
from datetime import date, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

# ----------------------------------------------------------------------------
# STEP 1: Constants & data model
# ----------------------------------------------------------------------------
DATA_FILE = Path("bills.json")
CATEGORIES = ["Food", "Travel", "Rent", "Utilities", "Entertainment", "Groceries", "Other"]
STATUSES = ["Pending", "Settled"]
REQUIRED_COLS = ["title", "category", "total", "tip_percent", "people", "date"]


# ----------------------------------------------------------------------------
# STEP 2: Persistence (JSON) with corrupted-file handling
# ----------------------------------------------------------------------------
def save_bills(bills):
    DATA_FILE.write_text(json.dumps(bills, indent=2), encoding="utf-8")


def load_bills():
    try:
        data = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, list):
            raise ValueError("Root must be a list")
        return data
    except FileNotFoundError:
        save_bills([])
        return []
    except (json.JSONDecodeError, ValueError):
        DATA_FILE.rename(DATA_FILE.with_suffix(".corrupt.json"))  # keep backup
        st.warning("bills.json corrupted ayyindi. Backup save chesi, new file create chesam.")
        save_bills([])
        return []


# ----------------------------------------------------------------------------
# STEP 3: Defensive validation
# ----------------------------------------------------------------------------
def validate_bill(title, category, total, tip_percent, people, bill_date, due_date):
    """Returns list of error messages (empty list = valid)."""
    errors = []
    if not isinstance(title, str) or not title.strip():
        errors.append("Title blank undakoodadu.")
    elif len(title.strip()) > 50:
        errors.append("Title 50 characters lopu undali.")
    if category not in CATEGORIES:
        errors.append(f"Category must be one of {CATEGORIES}.")
    if not isinstance(total, (int, float)) or not (0.01 <= total <= 100000):
        errors.append("Total 0.01 nundi 100000 madhya undali.")
    if not isinstance(tip_percent, (int, float)) or not (0 <= tip_percent <= 100):
        errors.append("Tip % 0 nundi 100 madhya undali.")
    if not isinstance(people, int) or not (1 <= people <= 50):
        errors.append("People count 1 nundi 50 madhya (whole number) undali.")
    if due_date and bill_date and due_date < bill_date:
        errors.append("Due date, bill date kante mundu undakoodadu.")
    return errors


# ----------------------------------------------------------------------------
# STEP 4: Core business logic
# ----------------------------------------------------------------------------
def calculate_split(total, tip_percent, people):
    tip_amount = round(total * tip_percent / 100, 2)
    grand_total = round(total + tip_amount, 2)
    per_person = round(grand_total / people, 2)
    rounding_diff = round(grand_total - per_person * people, 2)  # leftover paise
    return {
        "tip_amount": tip_amount,
        "grand_total": grand_total,
        "per_person": per_person,
        "rounding_diff": rounding_diff,
    }


def build_record(bills, title, category, total, tip_percent, people, bill_date, due_date, status="Pending"):
    calc = calculate_split(total, tip_percent, people)
    next_id = max((b["id"] for b in bills), default=0) + 1
    return {
        "id": next_id,
        "title": title.strip(),
        "category": category,
        "total": round(total, 2),
        "tip_percent": tip_percent,
        "people": people,
        "date": bill_date.isoformat(),
        "due_date": due_date.isoformat() if due_date else "",
        "status": status,
        **calc,
    }


# ----------------------------------------------------------------------------
# STEP 5: Threshold warnings (stretch)
# ----------------------------------------------------------------------------
def get_warnings(bills, per_person_limit):
    warnings = []
    today = date.today().isoformat()
    for b in bills:
        if b["status"] == "Pending" and b.get("due_date") and b["due_date"] < today:
            warnings.append(f"OVERDUE: #{b['id']} {b['title']} (due {b['due_date']})")
        if b["per_person"] > per_person_limit:
            warnings.append(f"HIGH SHARE: #{b['id']} {b['title']} per person = {b['per_person']:.2f}")
        if b["tip_percent"] > 30:
            warnings.append(f"UNUSUAL TIP: #{b['id']} {b['title']} tip = {b['tip_percent']}%")
    return warnings


# ----------------------------------------------------------------------------
# STEP 6: Search / filter
# ----------------------------------------------------------------------------
def filter_bills(bills, keyword, categories, status):
    result = bills
    if keyword:
        k = keyword.lower()
        result = [b for b in result if k in b["title"].lower() or k in b["category"].lower()]
    if categories:
        result = [b for b in result if b["category"] in categories]
    if status != "All":
        result = [b for b in result if b["status"] == status]
    return result


# ----------------------------------------------------------------------------
# STEP 7: Summary + charts + exports
# ----------------------------------------------------------------------------
def to_df(bills):
    df = pd.DataFrame(bills)
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
    return df


def summary_stats(df):
    return {
        "Total bills": len(df),
        "Total spent (with tip)": round(df["grand_total"].sum(), 2),
        "Total tips": round(df["tip_amount"].sum(), 2),
        "Average bill": round(df["grand_total"].mean(), 2),
        "Average per person": round(df["per_person"].mean(), 2),
        "Highest bill": round(df["grand_total"].max(), 2),
        "Pending": int((df["status"] == "Pending").sum()),
        "Settled": int((df["status"] == "Settled").sum()),
    }


def trend_chart(df):
    monthly = df.set_index("date").resample("MS")["grand_total"].sum()
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.plot(monthly.index, monthly.values, marker="o")
    ax.set_title("Monthly Spending Trend")
    ax.set_ylabel("Total (with tip)")
    ax.grid(alpha=0.3)
    fig.autofmt_xdate()
    return fig


def category_chart(df):
    by_cat = df.groupby("category")["grand_total"].sum().sort_values()
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.barh(by_cat.index, by_cat.values)
    ax.set_title("Spending by Category")
    ax.set_xlabel("Total (with tip)")
    return fig


def tip_hist(df):
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.hist(df["tip_percent"], bins=10)
    ax.set_title("Tip % Distribution")
    ax.set_xlabel("Tip %")
    ax.set_ylabel("Number of bills")
    return fig


def export_markdown(df, stats):
    lines = ["# Bill Splitter Report", f"_Generated: {date.today()}_", "", "## Summary"]
    lines += [f"- **{k}**: {v}" for k, v in stats.items()]
    lines += ["", "## Bills", "| ID | Title | Category | Date | Grand Total | People | Per Person | Status |",
              "|---|---|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        lines.append(f"| {r['id']} | {r['title']} | {r['category']} | {r['date'].date()} | "
                     f"{r['grand_total']:.2f} | {r['people']} | {r['per_person']:.2f} | {r['status']} |")
    return "\n".join(lines)


def export_audit_log(df, warnings):
    lines = [f"AUDIT LOG - {date.today()}", "=" * 50]
    for _, r in df.iterrows():
        lines.append(f"#{r['id']} | {r['date'].date()} | {r['title']} | total={r['total']} "
                     f"tip={r['tip_percent']}% people={r['people']} share={r['per_person']} [{r['status']}]")
    lines += ["", "WARNINGS", "-" * 50] + (warnings or ["None"])
    return "\n".join(lines)


# ----------------------------------------------------------------------------
# STEP 8: Bulk CSV import with row-by-row error log (stretch)
# ----------------------------------------------------------------------------
def import_csv(file_bytes, bills):
    reader = csv.DictReader(io.StringIO(file_bytes.decode("utf-8-sig")))
    missing = [c for c in REQUIRED_COLS if c not in (reader.fieldnames or [])]
    if missing:
        return [], [{"row": 0, "error": f"Missing columns: {missing}"}]
    good, errors = [], []
    working = list(bills)
    for i, row in enumerate(reader, start=2):  # row 1 = header
        try:
            total = float(row["total"])
            tip = float(row["tip_percent"])
            people = int(row["people"])
            bdate = date.fromisoformat(row["date"].strip())
            ddate = date.fromisoformat(row["due_date"].strip()) if row.get("due_date", "").strip() else None
            status = row.get("status", "Pending").strip() or "Pending"
            if status not in STATUSES:
                raise ValueError(f"Invalid status '{status}'")
            errs = validate_bill(row["title"], row["category"].strip(), total, tip, people, bdate, ddate)
            if errs:
                raise ValueError("; ".join(errs))
            rec = build_record(working, row["title"], row["category"].strip(), total, tip, people, bdate, ddate, status)
            working.append(rec)
            good.append(rec)
        except (ValueError, TypeError) as e:
            errors.append({"row": i, "error": str(e)})
    return good, errors


# ----------------------------------------------------------------------------
# Sample data (30-50 entries incl. edge cases)
# ----------------------------------------------------------------------------
def generate_sample(bills, n=40):
    random.seed(7)
    titles = {"Food": ["Pizza night", "Biryani dinner", "Cafe meetup", "Team lunch"],
              "Travel": ["Cab to airport", "Goa trip stay", "Bus tickets"],
              "Rent": ["Flat rent", "PG share"],
              "Utilities": ["Electricity bill", "WiFi bill", "Water bill"],
              "Entertainment": ["Movie night", "Bowling", "Concert"],
              "Groceries": ["Weekly groceries", "BigBasket order"],
              "Other": ["Gift for friend", "Farewell party"]}
    new = []
    # edge cases first
    edge = [("Minimum bill", "Other", 0.01, 0, 1), ("Max people", "Food", 5000, 10, 50),
            ("Zero tip", "Food", 800, 0, 4), ("100% tip", "Food", 100, 100, 2),
            ("Huge bill", "Rent", 99999, 0, 3), ("Overdue rent", "Rent", 24000, 0, 4)]
    for t, c, tot, tip, ppl in edge:
        due = date.today() - timedelta(days=10) if t == "Overdue rent" else None
        new.append(build_record(bills + new, t, c, tot, tip, ppl, date.today() - timedelta(days=5), due))
    for _ in range(n - len(edge)):
        cat = random.choice(CATEGORIES)
        d = date.today() - timedelta(days=random.randint(0, 180))
        due = d + timedelta(days=random.randint(5, 30)) if random.random() < 0.6 else None
        status = random.choice(STATUSES)
        new.append(build_record(bills + new, random.choice(titles[cat]), cat,
                                round(random.uniform(150, 6000), 2), random.choice([0, 5, 10, 12, 15, 20]),
                                random.randint(2, 8), d, due, status))
    return new


# ----------------------------------------------------------------------------
# STEP 9: Streamlit UI (navigation = menu loop)
# ----------------------------------------------------------------------------
def main():
    st.set_page_config(page_title="Bill Splitter", page_icon="💸", layout="wide")
    st.title("💸 Bill Splitter")
    st.caption("SmartCommunity Hack | Split bills + tip, track, analyse")

    bills = load_bills()

    st.sidebar.header("Menu")
    page = st.sidebar.radio("Go to", ["Add Bill", "Quick Calculator", "View & Search",
                                      "Summary & Charts", "Import / Export"])
    limit = st.sidebar.number_input("Per-person warning limit", 100.0, 1_000_000.0, 5000.0, 100.0)

    warnings = get_warnings(bills, limit)
    if warnings:
        with st.sidebar.expander(f"⚠️ {len(warnings)} warnings"):
            for w in warnings:
                st.write(w)

    # ---------------- Add Bill ----------------
    if page == "Add Bill":
        st.subheader("Add a new bill")
        with st.form("add_form", clear_on_submit=False):
            c1, c2 = st.columns(2)
            title = c1.text_input("Title", max_chars=60)
            category = c2.selectbox("Category", CATEGORIES)
            total = c1.number_input("Bill amount", min_value=0.0, value=0.0, step=10.0)
            tip = c2.number_input("Tip %", min_value=0.0, max_value=100.0, value=10.0, step=1.0)
            people = c1.number_input("Number of people", min_value=1, max_value=50, value=2, step=1)
            bdate = c2.date_input("Bill date", value=date.today())
            use_due = c1.checkbox("Set due date")
            ddate = c2.date_input("Due date", value=date.today() + timedelta(days=7))
            submitted = st.form_submit_button("Calculate & Save")
        if submitted:
            due = ddate if use_due else None
            errors = validate_bill(title, category, float(total), float(tip), int(people), bdate, due)
            if errors:
                for e in errors:
                    st.error(e)
            else:
                rec = build_record(bills, title, category, float(total), float(tip), int(people), bdate, due)
                bills.append(rec)
                save_bills(bills)
                st.success("Saved!")
                m1, m2, m3 = st.columns(3)
                m1.metric("Tip", f"{rec['tip_amount']:.2f}")
                m2.metric("Grand total", f"{rec['grand_total']:.2f}")
                m3.metric("Each person pays", f"{rec['per_person']:.2f}")
                if rec["rounding_diff"]:
                    st.info(f"Rounding difference: {rec['rounding_diff']:.2f} (okka person adjust cheyyochu)")

    # ---------------- Quick Calculator ----------------
    elif page == "Quick Calculator":
        st.subheader("Quick split (save avvadu)")
        t = st.number_input("Bill amount", 0.01, 100000.0, 1000.0)
        tp = st.slider("Tip %", 0, 100, 10)
        p = st.number_input("People", 1, 50, 4)
        r = calculate_split(t, tp, int(p))
        st.metric("Each person pays", f"{r['per_person']:.2f}")
        st.write(r)

    # ---------------- View & Search ----------------
    elif page == "View & Search":
        st.subheader("Records")
        if not bills:
            st.info("No records yet. Add Bill page lo add cheyyandi, leda Import / Export lo sample data load cheyyandi.")
        else:
            c1, c2, c3 = st.columns(3)
            kw = c1.text_input("Keyword")
            cats = c2.multiselect("Category", CATEGORIES)
            stt = c3.selectbox("Status", ["All"] + STATUSES)
            res = filter_bills(bills, kw, cats, stt)
            st.write(f"{len(res)} result(s)")
            page_size = 10
            pages = max(1, -(-len(res) // page_size))
            pg = st.number_input("Page", 1, pages, 1)
            chunk = res[(pg - 1) * page_size: pg * page_size]
            if chunk:
                st.dataframe(pd.DataFrame(chunk), use_container_width=True, hide_index=True)
            st.markdown("**Update / delete**")
            ids = [b["id"] for b in bills]
            sel = st.selectbox("Bill ID", ids)
            a, b_ = st.columns(2)
            if a.button("Toggle Pending/Settled"):
                for b in bills:
                    if b["id"] == sel:
                        b["status"] = "Settled" if b["status"] == "Pending" else "Pending"
                save_bills(bills)
                st.rerun()
            if b_.button("Delete"):
                save_bills([b for b in bills if b["id"] != sel])
                st.rerun()

    # ---------------- Summary & Charts ----------------
    elif page == "Summary & Charts":
        st.subheader("Executive summary")
        if not bills:
            st.info("Data ledu. Mundu records add cheyyandi.")
        else:
            df = to_df(bills)
            stats = summary_stats(df)
            cols = st.columns(4)
            for i, (k, v) in enumerate(stats.items()):
                cols[i % 4].metric(k, v)
            st.dataframe(df.groupby("category").agg(bills=("id", "count"), total=("grand_total", "sum"),
                                                    avg_share=("per_person", "mean")).round(2),
                         use_container_width=True)
            c1, c2 = st.columns(2)
            c1.pyplot(trend_chart(df))
            c2.pyplot(category_chart(df))
            st.pyplot(tip_hist(df))

    # ---------------- Import / Export ----------------
    else:
        st.subheader("Import")
        up = st.file_uploader("Upload CSV (columns: title,category,total,tip_percent,people,date[,due_date,status])",
                              type="csv")
        if up and st.button("Import file"):
            good, errs = import_csv(up.getvalue(), bills)
            bills.extend(good)
            save_bills(bills)
            st.success(f"Imported {len(good)} rows.")
            if errs:
                st.error(f"{len(errs)} rows failed")
                edf = pd.DataFrame(errs)
                st.dataframe(edf, hide_index=True)
                st.download_button("Download error log", edf.to_csv(index=False), "import_errors.csv")
        if st.button("Load 40 sample records"):
            bills.extend(generate_sample(bills))
            save_bills(bills)
            st.success("Sample data added.")
            st.rerun()

        st.subheader("Export")
        if bills:
            df = to_df(bills)
            stats = summary_stats(df)
            e1, e2, e3 = st.columns(3)
            e1.download_button("Markdown report", export_markdown(df, stats), "report.md")
            e2.download_button("Audit log (.txt)", export_audit_log(df, warnings), "audit_log.txt")
            e3.download_button("CSV", df.to_csv(index=False), "bills.csv")
        else:
            st.info("Export cheyyadaniki data ledu.")


if __name__ == "__main__":
    main()