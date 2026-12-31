
import streamlit as st
import sqlite3
import pandas as pd
import plotly.express as px
import hashlib
import secrets
from datetime import date, datetime
from pathlib import Path

# ==========================================
# SPENDWISE 2.0
# ==========================================

st.set_page_config(
    page_title="SpendWise | Personal Finance",
    page_icon="💎",
    layout="wide",
    initial_sidebar_state="expanded"
)

DB = Path(__file__).with_name("spendwise.db")


# ==========================================
# DATABASE
# ==========================================

def get_connection():
    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with get_connection() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                salt TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                description TEXT,
                transaction_date TEXT NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                category TEXT NOT NULL,
                monthly_limit REAL NOT NULL,
                UNIQUE(user_id, category),
                FOREIGN KEY(user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                target REAL NOT NULL,
                saved REAL NOT NULL DEFAULT 0,
                FOREIGN KEY(user_id) REFERENCES users(id)
            );
        """)


init_db()


# ==========================================
# PASSWORD SECURITY
# ==========================================

def hash_password(password, salt):
    return hashlib.pbkdf2_hmac(
        "sha256",
        password.encode(),
        bytes.fromhex(salt),
        300000
    ).hex()


def register_user(username, password):
    username = username.strip().lower()

    if len(username) < 3:
        return False, "Username must have at least 3 characters."

    if len(password) < 8:
        return False, "Password must have at least 8 characters."

    salt = secrets.token_hex(16)
    password_hash = hash_password(password, salt)

    try:
        with get_connection() as conn:
            conn.execute("""
                INSERT INTO users
                (username, salt, password_hash, created_at)
                VALUES (?, ?, ?, ?)
            """, (
                username,
                salt,
                password_hash,
                datetime.now().isoformat()
            ))
        return True, "Account created successfully!"

    except sqlite3.IntegrityError:
        return False, "That username already exists."


def authenticate(username, password):
    with get_connection() as conn:
        user = conn.execute("""
            SELECT id, username, salt, password_hash
            FROM users
            WHERE username = ?
        """, (username.strip().lower(),)).fetchone()

    if not user:
        return None

    user_id, username, salt, stored_hash = user

    if secrets.compare_digest(
        hash_password(password, salt),
        stored_hash
    ):
        return {"id": user_id, "username": username}

    return None


# ==========================================
# TRANSACTION FUNCTIONS
# ==========================================

def add_transaction(user_id, kind, amount, category,
                    description, transaction_date):

    with get_connection() as conn:
        conn.execute("""
            INSERT INTO transactions
            (user_id, kind, amount, category,
             description, transaction_date)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            user_id,
            kind,
            amount,
            category,
            description,
            transaction_date.isoformat()
        ))


def get_transactions(user_id):
    with get_connection() as conn:
        df = pd.read_sql_query("""
            SELECT id, kind, amount, category,
                   description, transaction_date
            FROM transactions
            WHERE user_id = ?
            ORDER BY transaction_date DESC, id DESC
        """, conn, params=(user_id,))

    if not df.empty:
        df["transaction_date"] = pd.to_datetime(
            df["transaction_date"]
        )

    return df


def delete_transaction(user_id, transaction_id):
    with get_connection() as conn:
        conn.execute("""
            DELETE FROM transactions
            WHERE id = ? AND user_id = ?
        """, (transaction_id, user_id))


# ==========================================
# BUDGET FUNCTIONS
# ==========================================

def save_budget(user_id, category, amount):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO budgets (user_id, category, monthly_limit)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, category)
            DO UPDATE SET monthly_limit = excluded.monthly_limit
        """, (user_id, category, amount))


def get_budgets(user_id):
    with get_connection() as conn:
        return pd.read_sql_query("""
            SELECT id, category, monthly_limit
            FROM budgets
            WHERE user_id = ?
        """, conn, params=(user_id,))


# ==========================================
# SAVINGS GOALS
# ==========================================

def add_goal(user_id, name, target):
    with get_connection() as conn:
        conn.execute("""
            INSERT INTO goals (user_id, name, target, saved)
            VALUES (?, ?, ?, 0)
        """, (user_id, name, target))


def get_goals(user_id):
    with get_connection() as conn:
        return pd.read_sql_query("""
            SELECT id, name, target, saved
            FROM goals
            WHERE user_id = ?
        """, conn, params=(user_id,))


def update_goal(user_id, goal_id, saved):
    with get_connection() as conn:
        conn.execute("""
            UPDATE goals
            SET saved = ?
            WHERE id = ? AND user_id = ?
        """, (saved, goal_id, user_id))


def delete_goal(user_id, goal_id):
    with get_connection() as conn:
        conn.execute("""
            DELETE FROM goals
            WHERE id = ? AND user_id = ?
        """, (goal_id, user_id))


# ==========================================
# DESIGN
# ==========================================

st.markdown("""
<style>
    .stApp {
        background: #0b1020;
        color: #f3f4f6;
    }

    section[data-testid="stSidebar"] {
        background: #11182b;
        border-right: 1px solid #25304a;
    }

    h1, h2, h3 {
        color: #f8fafc !important;
    }

    div[data-testid="stMetric"] {
        background: #151e33;
        border: 1px solid #283653;
        padding: 19px;
        border-radius: 15px;
    }

    div[data-testid="stMetricValue"] {
        color: #a5f3fc;
    }

    .hero {
        background: linear-gradient(120deg, #172554, #164e63);
        padding: 28px;
        border-radius: 18px;
        border: 1px solid #315477;
        margin-bottom: 20px;
    }

    .hero h1 {
        margin-bottom: 5px;
    }

    .small-muted {
        color: #94a3b8;
    }

    .stButton button {
        border-radius: 9px;
    }

    hr {
        border-color: #283653;
    }
</style>
""", unsafe_allow_html=True)


# ==========================================
# LOGIN / REGISTRATION
# ==========================================

if "user" not in st.session_state:
    st.session_state.user = None

if "page" not in st.session_state:
    st.session_state.page = "Dashboard"


def login_screen():

    st.markdown("""
    <div class="hero">
        <h1>💎 SpendWise</h1>
        <p>Your money. Your goals. Your control.</p>
        <p class="small-muted">
            A smarter way to understand your finances.
        </p>
    </div>
    """, unsafe_allow_html=True)

    login_tab, register_tab = st.tabs(
        ["Login", "Create account"]
    )

    with login_tab:
        with st.form("login_form"):
            username = st.text_input("Username")
            password = st.text_input(
                "Password",
                type="password"
            )
            submitted = st.form_submit_button(
                "Sign in",
                use_container_width=True
            )

            if submitted:
                user = authenticate(username, password)

                if user:
                    st.session_state.user = user
                    st.rerun()
                else:
                    st.error("Incorrect username or password.")

    with register_tab:
        with st.form("register_form"):
            new_username = st.text_input("Choose username")
            new_password = st.text_input(
                "Choose password",
                type="password"
            )
            confirm_password = st.text_input(
                "Confirm password",
                type="password"
            )

            submitted = st.form_submit_button(
                "Create account",
                use_container_width=True
            )

            if submitted:
                if new_password != confirm_password:
                    st.error("Passwords do not match.")
                else:
                    success, message = register_user(
                        new_username,
                        new_password
                    )

                    if success:
                        st.success(message)
                    else:
                        st.error(message)


# ==========================================
# SMART INSIGHTS
# ==========================================

def generate_insights(df, expenses, income):

    insights = []

    if df.empty or expenses == 0:
        return ["Start recording transactions to receive insights."]

    expense_df = df[df["kind"] == "Expense"]

    category_totals = expense_df.groupby(
        "category"
    )["amount"].sum().sort_values(ascending=False)

    if not category_totals.empty:
        biggest = category_totals.index[0]
        amount = category_totals.iloc[0]

        insights.append(
            f"Your highest-spending category is {biggest} "
            f"at ₹{amount:,.2f}."
        )

        percentage = amount / expenses * 100

        insights.append(
            f"{percentage:.1f}% of your recorded expenses "
            f"come from {biggest}."
        )

    if income > 0:
        savings = income - expenses

        if savings > 0:
            insights.append(
                f"You have ₹{savings:,.2f} remaining "
                "from your recorded income."
            )
        else:
            insights.append(
                "Your recorded expenses are equal to or "
                "greater than your recorded income."
            )

    return insights


# ==========================================
# MAIN APPLICATION
# ==========================================

if not st.session_state.user:
    login_screen()
    st.stop()


user = st.session_state.user
user_id = user["id"]

with st.sidebar:
    st.markdown("# 💎 SpendWise")
    st.caption("PERSONAL FINANCE")

    st.divider()

    st.write(f"Welcome, **{user['username']}**")

    pages = [
        "Dashboard",
        "Transactions",
        "Add transaction",
        "Budgets",
        "Savings goals",
        "Smart insights"
    ]

    st.session_state.page = st.radio(
        "NAVIGATION",
        pages,
        index=pages.index(st.session_state.page)
        if st.session_state.page in pages else 0
    )

    st.divider()

    if st.button("Log out", use_container_width=True):
        st.session_state.user = None
        st.session_state.page = "Dashboard"
        st.rerun()

    st.caption("SpendWise 2.0 | Local prototype")


page = st.session_state.page

df = get_transactions(user_id)

today = date.today()

if not df.empty:
    current_month = df[
        (df["transaction_date"].dt.month == today.month) &
        (df["transaction_date"].dt.year == today.year)
    ]
else:
    current_month = df.copy()

monthly_income = current_month.loc[
    current_month["kind"] == "Income", "amount"
].sum()

monthly_expenses = current_month.loc[
    current_month["kind"] == "Expense", "amount"
].sum()

balance = monthly_income - monthly_expenses


# ==========================================
# DASHBOARD
# ==========================================

if page == "Dashboard":

    st.markdown("""
    <div class="hero">
        <h1>Good to see you again 👋</h1>
        <p>Your financial overview, all in one place.</p>
    </div>
    """, unsafe_allow_html=True)

    st.caption(today.strftime("%A, %d %B %Y"))

    c1, c2, c3 = st.columns(3)

    c1.metric(
        "Monthly income",
        f"₹{monthly_income:,.2f}"
    )

    c2.metric(
        "Monthly expenses",
        f"₹{monthly_expenses:,.2f}"
    )

    c3.metric(
        "Monthly balance",
        f"₹{balance:,.2f}"
    )

    st.divider()

    left, right = st.columns(2)

    with left:
        st.subheader("Spending breakdown")

        expense_df = current_month[
            current_month["kind"] == "Expense"
        ]

        if not expense_df.empty:
            category_data = expense_df.groupby(
                "category", as_index=False
            )["amount"].sum()

            fig = px.pie(
                category_data,
                values="amount",
                names="category",
                hole=0.65,
                template="plotly_dark"
            )

            fig.update_layout(
                paper_bgcolor="rgba(0,0,0,0)",
                plot_bgcolor="rgba(0,0,0,0)",
                margin=dict(t=20, b=20, l=10, r=10)
            )

            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No expenses recorded this month.")

    with right:
        st.subheader("Recent transactions")

        if not df.empty:
            recent = df.head(7).copy()

            recent["transaction_date"] = (
                recent["transaction_date"].dt.strftime("%d %b %Y")
            )

            st.dataframe(
                recent[[
                    "transaction_date",
                    "description",
                    "category",
                    "kind",
                    "amount"
                ]],
                hide_index=True,
                use_container_width=True
            )
        else:
            st.info("Your transactions will appear here.")

    st.divider()

    st.subheader("Monthly activity")

    if not current_month.empty:
        daily = current_month.copy()
        daily["day"] = daily["transaction_date"].dt.date

        chart_data = daily.groupby(
            ["day", "kind"], as_index=False
        )["amount"].sum()

        fig = px.bar(
            chart_data,
            x="day",
            y="amount",
            color="kind",
            barmode="group",
            template="plotly_dark"
        )

        fig.update_layout(
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)"
        )

        st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("Add transactions to see monthly activity.")


# ==========================================
# TRANSACTIONS
# ==========================================

elif page == "Transactions":

    st.title("Transactions")
    st.caption("View and manage your financial activity.")

    if df.empty:
        st.info("No transactions yet.")
    else:
        search = st.text_input(
            "Search description or category"
        )

        filtered = df.copy()

        if search:
            filtered = filtered[
                filtered["description"].str.contains(
                    search, case=False, na=False
                ) |
                filtered["category"].str.contains(
                    search, case=False, na=False
                )
            ]

        display = filtered.copy()

        display["transaction_date"] = (
            display["transaction_date"].dt.strftime("%d %b %Y")
        )

        st.dataframe(
            display,
            use_container_width=True,
            hide_index=True
        )

        st.subheader("Delete transaction")

        transaction_ids = filtered["id"].tolist()

        if transaction_ids:
            selected_id = st.selectbox(
                "Select transaction ID",
                transaction_ids
            )

            if st.button("Delete selected transaction"):
                delete_transaction(user_id, selected_id)
                st.success("Transaction deleted.")
                st.rerun()


# ==========================================
# ADD TRANSACTION
# ==========================================

elif page == "Add transaction":

    st.title("Add transaction")
    st.caption("Record your income or expenses.")

    with st.form("transaction_form"):

        kind = st.selectbox(
            "Transaction type",
            ["Expense", "Income"]
        )

        amount = st.number_input(
            "Amount (₹)",
            min_value=0.01,
            max_value=100000000.0,
            value=100.0,
            step=10.0
        )

        if kind == "Expense":
            categories = [
                "Food",
                "Transport",
                "Shopping",
                "Education",
                "Entertainment",
                "Health",
                "Bills",
                "Other"
            ]
        else:
            categories = [
                "Pocket money",
                "Salary",
                "Gift",
                "Business",
                "Other income"
            ]

        category = st.selectbox(
            "Category",
            categories
        )

        description = st.text_input(
            "Description",
            placeholder="What was this transaction for?"
        )

        transaction_date = st.date_input(
            "Date",
            value=today,
            max_value=today
        )

        submitted = st.form_submit_button(
            "Save transaction",
            use_container_width=True
        )

        if submitted:
            add_transaction(
                user_id,
                kind,
                amount,
                category,
                description,
                transaction_date
            )

            st.success("Transaction saved!")
            st.rerun()


# ==========================================
# BUDGETS
# ==========================================

elif page == "Budgets":

    st.title("Budget planner")
    st.caption("Set monthly spending limits.")

    with st.form("budget_form"):

        category = st.selectbox(
            "Expense category",
            [
                "Food",
                "Transport",
                "Shopping",
                "Education",
                "Entertainment",
                "Health",
                "Bills",
                "Other"
            ]
        )

        limit = st.number_input(
            "Monthly budget (₹)",
            min_value=1.0,
            value=1000.0,
            step=100.0
        )

        submitted = st.form_submit_button("Save budget")

        if submitted:
            save_budget(user_id, category, limit)
            st.success("Budget saved!")
            st.rerun()

    st.divider()
    st.subheader("Your budgets")

    budgets = get_budgets(user_id)

    if budgets.empty:
        st.info("You haven't created any budgets yet.")
    else:
        for _, budget in budgets.iterrows():

            spent = current_month[
                (current_month["kind"] == "Expense") &
                (current_month["category"] == budget["category"])
            ]["amount"].sum()

            limit = budget["monthly_limit"]
            progress = min(spent / limit, 1.0)

            st.write(f"**{budget['category']}**")
            st.write(
                f"₹{spent:,.2f} spent of ₹{limit:,.2f}"
            )

            st.progress(progress)

            if spent > limit:
                st.warning("You have exceeded this budget.")
            else:
                st.caption(
                    f"₹{limit-spent:,.2f} remaining"
                )


# ==========================================
# SAVINGS GOALS
# ==========================================

elif page == "Savings goals":

    st.title("Savings goals")
    st.caption("Create goals and track your progress.")

    with st.form("goal_form"):

        name = st.text_input(
            "Goal name",
            placeholder="Example: New laptop"
        )

        target = st.number_input(
            "Target amount (₹)",
            min_value=1.0,
            value=10000.0,
            step=500.0
        )

        submitted = st.form_submit_button("Create goal")

        if submitted:
            if name.strip():
                add_goal(user_id, name.strip(), target)
                st.success("Goal created!")
                st.rerun()
            else:
                st.error("Enter a goal name.")

    st.divider()

    goals = get_goals(user_id)

    if goals.empty:
        st.info("Your savings goals will appear here.")
    else:
        for _, goal in goals.iterrows():

            st.subheader(goal["name"])

            progress = min(
                goal["saved"] / goal["target"],
                1.0
            )

            st.progress(progress)

            st.write(
                f"₹{goal['saved']:,.2f} / "
                f"₹{goal['target']:,.2f}"
            )

            with st.expander("Update goal"):

                new_saved = st.number_input(
                    "Total amount saved (₹)",
                    min_value=0.0,
                    value=float(goal["saved"]),
                    key=f"saved_{goal['id']}"
                )

                if st.button(
                    "Update savings",
                    key=f"update_{goal['id']}"
                ):
                    update_goal(
                        user_id,
                        int(goal["id"]),
                        new_saved
                    )
                    st.rerun()

                if st.button(
                    "Delete goal",
                    key=f"delete_{goal['id']}"
                ):
                    delete_goal(user_id, int(goal["id"]))
                    st.rerun()

            if goal["saved"] >= goal["target"]:
                st.success("Goal completed!")


# ==========================================
# SMART INSIGHTS
# ==========================================

elif page == "Smart insights":

    st.title("Smart insights")
    st.caption("Understand your spending patterns.")

    insights = generate_insights(
        current_month,
        monthly_expenses,
        monthly_income
    )

    for i, insight in enumerate(insights, start=1):
        st.info(f"💡 {insight}")

    st.divider()

    st.subheader("Your spending by category")

    expense_df = current_month[
        current_month["kind"] == "Expense"
    ]

    if not expense_df.empty:

        totals = expense_df.groupby(
            "category", as_index=False
        )["amount"].sum()

        totals = totals.sort_values(
            "amount", ascending=False
        )

        st.dataframe(
            totals,
            use_container_width=True,
            hide_index=True
        )

        st.caption(
            "Suggestions are based on recorded transactions, "
            "not predictions. Review your own needs before "
            "changing your budget."
        )

    else:
        st.info("Add expenses to generate spending insights.")


# ==========================================
# FOOTER
# ==========================================

st.divider()

st.caption(
    "SpendWise 2.0 | Personal finance tracker | "
    "Local prototype"
)

