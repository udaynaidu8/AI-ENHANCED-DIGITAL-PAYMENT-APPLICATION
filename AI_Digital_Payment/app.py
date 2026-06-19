import geocoder
from datetime import datetime
from decimal import Decimal, InvalidOperation
from functools import wraps


import mysql.connector
from flask import Flask, flash, jsonify, redirect, render_template, request, session, url_for
from flask_wtf import CSRFProtect
from mysql.connector import Error
from werkzeug.security import check_password_hash, generate_password_hash

from ai.insight_generator import generate_ai_insights
from config import Config
from ml.fraud_predict import predict_fraud


app = Flask(__name__)
app.config.from_object(Config)
csrf = CSRFProtect(app)

def get_db():
    return mysql.connector.connect(
        host=app.config["MYSQL_HOST"],
        user=app.config["MYSQL_USER"],
        password=app.config["MYSQL_PASSWORD"],
        database=app.config["MYSQL_DATABASE"],
        port=app.config["MYSQL_PORT"],
    )
    


def current_user_id():
    return session.get("user_id")


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if not current_user_id():
            flash("Please login to continue.", "warning")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


def parse_amount(value):
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError):
        return None
    if amount <= 0:
        return None
    return amount.quantize(Decimal("0.01"))


def wants_json():
    return request.is_json or "application/json" in request.headers.get("Accept", "")


def request_value(name, default=None):
    if request.is_json:
        return (request.get_json(silent=True) or {}).get(name, default)
    return request.form.get(name, default)


def json_or_template(template_name, payload):
    if wants_json():
        return jsonify(payload)
    return render_template(template_name, **payload)


def get_user_summary(user_id):
    with get_db() as db:
        cursor = db.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT u.user_id, u.name, u.email, u.phone, COALESCE(w.balance, 0) AS balance
            FROM users u
            LEFT JOIN wallet w ON w.user_id = u.user_id
            WHERE u.user_id = %s
            """,
            (user_id,),
        )
        return cursor.fetchone()


def build_fraud_features(user_id, amount, device_type="Web", location="Unknown"):
    now = datetime.now()
    with get_db() as db:
        cursor = db.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT COUNT(*) AS tx_count
            FROM transactions
            WHERE sender_id = %s
              AND transaction_time >= DATE_SUB(NOW(), INTERVAL 24 HOUR)
            """,
            (user_id,),
        )
        frequency = cursor.fetchone()["tx_count"]
        cursor.execute(
            """
            SELECT AVG(amount) AS avg_amount
            FROM transactions
            WHERE sender_id = %s
              AND status = 'SUCCESS'
            """,
            (user_id,),
        )
        average = cursor.fetchone()["avg_amount"] or Decimal("0")

    amount_decimal = Decimal(str(amount))
    if average and Decimal(str(average)) > 0:
        ratio = min(float(amount_decimal / Decimal(str(average))), 4.0)
        previous_pattern_score = max(0.1, 1.0 - (ratio / 4.0))
    else:
        previous_pattern_score = 0.7

    return {
        "transaction_amount": float(amount_decimal),
        "transaction_frequency": int(frequency) + 1,
        "transaction_hour": now.hour,
        "device_type": device_type or "Web",
        "location": location or "Unknown",
        "previous_pattern_score": previous_pattern_score,
        "failed_attempts": int(session.get("failed_attempts", 0)),
    }


def dashboard_payload(user_id):
    with get_db() as db:
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT balance FROM wallet WHERE user_id = %s", (user_id,))
        wallet = cursor.fetchone() or {"balance": Decimal("0.00")}

        cursor.execute(
            """
            SELECT COUNT(*) AS total_transactions
            FROM transactions
            WHERE sender_id = %s OR receiver_id = %s
            """,
            (user_id, user_id),
        )
        total_transactions = cursor.fetchone()["total_transactions"]

        cursor.execute(
            """
            SELECT COALESCE(SUM(amount), 0) AS monthly_spending
            FROM transactions
            WHERE sender_id = %s
              AND status = 'SUCCESS'
              AND transaction_type IN ('TRANSFER', 'BILL_PAYMENT')
              AND MONTH(transaction_time) = MONTH(CURRENT_DATE())
              AND YEAR(transaction_time) = YEAR(CURRENT_DATE())
            """,
            (user_id,),
        )
        monthly_spending = cursor.fetchone()["monthly_spending"]

        cursor.execute(
            """
            SELECT COUNT(*) AS fraud_alerts
            FROM transactions
            WHERE sender_id = %s
              AND fraud_status IN ('Suspicious Transaction', 'High Fraud Risk')
            """,
            (user_id,),
        )
        fraud_alerts = cursor.fetchone()["fraud_alerts"]

        cursor.execute(
            """
            SELECT DATE_FORMAT(transaction_time, '%Y-%m') AS month, SUM(amount) AS amount
            FROM transactions
            WHERE sender_id = %s AND status = 'SUCCESS'
            GROUP BY DATE_FORMAT(transaction_time, '%Y-%m')
            ORDER BY month
            """,
            (user_id,),
        )
        monthly_chart = cursor.fetchall()

        cursor.execute(
            """
            SELECT category, SUM(amount) AS amount
            FROM transactions
            WHERE sender_id = %s AND status = 'SUCCESS'
            GROUP BY category
            ORDER BY amount DESC
            """,
            (user_id,),
        )
        category_chart = cursor.fetchall()

        cursor.execute(
            """
            SELECT fraud_status, COUNT(*) AS count
            FROM transactions
            WHERE sender_id = %s
            GROUP BY fraud_status
            """,
            (user_id,),
        )
        fraud_chart = cursor.fetchall()

        cursor.execute(
            """
            SELECT t.transaction_id, t.amount, t.category, t.transaction_time, t.status,
                   t.fraud_status, s.name AS sender, r.name AS receiver
            FROM transactions t
            LEFT JOIN users s ON s.user_id = t.sender_id
            LEFT JOIN users r ON r.user_id = t.receiver_id
            WHERE t.sender_id = %s OR t.receiver_id = %s
            ORDER BY t.transaction_time DESC
            LIMIT 20
            """,
            (user_id, user_id),
        )
        transactions = cursor.fetchall()

    monthly_expenses = [
        {"amount": float(row["amount"]), "month": row["month"]} for row in monthly_chart
    ]
    categories = [row["category"] or "General" for row in category_chart]
    fraud_predictions = [row["fraud_status"] for row in fraud_chart for _ in range(row["count"])]
    insight = generate_ai_insights(
        transaction_history=transactions,
        monthly_expenses=monthly_expenses,
        categories=categories,
        fraud_predictions=fraud_predictions,
        api_key=app.config["OPENAI_API_KEY"],
        model=app.config["OPENAI_MODEL"],
    )

    return {
        "user": get_user_summary(user_id),
        "balance": wallet["balance"],
        "total_transactions": total_transactions,
        "monthly_spending": monthly_spending,
        "fraud_alerts": fraud_alerts,
        "transactions": transactions,
        "ai_insight": insight,
        "monthly_chart": monthly_chart,
        "category_chart": category_chart,
        "fraud_chart": fraud_chart,
    }


@app.errorhandler(Error)
def handle_mysql_error(error):
    print("MYSQL ERROR:", error)

    if wants_json():
        return jsonify({"error": "Database error", "detail": str(error)}), 500

    flash(f"MySQL Error: {error}", "danger")
    return redirect(url_for("index"))

@app.route("/")
def index():
    if current_user_id():
        return redirect(url_for("dashboard"))
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "GET":
        return render_template("register.html")

    name = request_value("name", "").strip()
    email = request_value("email", "").strip().lower()
    phone = request_value("phone", "").strip()
    password = request_value("password", "")

    if not all([name, email, phone, password]) or "@" not in email or len(password) < 8:
        message = "Enter valid details. Password must be at least 8 characters."
        return (jsonify({"error": message}), 400) if wants_json() else (flash(message, "danger") or redirect(url_for("register")))

    password_hash = generate_password_hash(password)

    with get_db() as db:
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT user_id FROM users WHERE email = %s", (email,))
        if cursor.fetchone():
            message = "Email already registered."
            return (jsonify({"error": message}), 409) if wants_json() else (flash(message, "danger") or redirect(url_for("register")))

        cursor.execute(
            "INSERT INTO users (name, email, phone, password) VALUES (%s, %s, %s, %s)",
            (name, email, phone, password_hash),
        )
        user_id = cursor.lastrowid
        cursor.execute("INSERT INTO wallet (user_id, balance) VALUES (%s, 0.00)", (user_id,))
        db.commit()

    if wants_json():
        return jsonify({"message": "Registration successful", "user_id": user_id}), 201
    flash("Registration successful. Please login.", "success")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return render_template("login.html")

    email = request_value("email", "").strip().lower()
    password = request_value("password", "")

    with get_db() as db:
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()

    if not user or not check_password_hash(user["password"], password):
        session["failed_attempts"] = int(session.get("failed_attempts", 0)) + 1
        message = "Invalid email or password."
        return (jsonify({"error": message}), 401) if wants_json() else (flash(message, "danger") or redirect(url_for("login")))

    session.clear()
    session.permanent = True
    session["user_id"] = user["user_id"]
    session["user_name"] = user["name"]

    if wants_json():
        return jsonify({"message": "Login successful", "user_id": user["user_id"]})
    return redirect(url_for("dashboard"))


@app.route("/logout")
def logout():
    session.clear()
    if wants_json():
        return jsonify({"message": "Logged out"})
    flash("You have been logged out.", "info")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template(
        "dashboard.html",
        **dashboard_payload(current_user_id())
    )


@app.route("/wallet")
@login_required
def wallet():
    payload = dashboard_payload(current_user_id())
    return render_template("wallet.html", **payload)

@app.route("/transfer", methods=["GET", "POST"])
@login_required
def transfer():

    if request.method == "POST":

        sender_id = current_user_id()
        receiver_phone = request.form.get("receiver_mobile")
        amount = float(request.form.get("amount"))

        g = geocoder.ip("me")
        location = g.city if g.city else "Unknown"

        with get_db() as db:
            cursor = db.cursor(dictionary=True)

            # Get sender
            cursor.execute(
                "SELECT user_id, balance FROM users WHERE user_id=%s",
                (sender_id,)
            )
            sender = cursor.fetchone()

            # Get receiver
            cursor.execute(
                "SELECT user_id, name FROM users WHERE phone=%s",
                (receiver_phone,)
            )
            receiver = cursor.fetchone()

            # Receiver not found
            if not receiver:

                cursor.execute(
                    """
                    INSERT INTO transactions
                    (
                        sender_id, receiver_id, amount,
                        transaction_type, category,
                        status, fraud_status,
                        device_type, location, notes
                    )
                    VALUES
                    (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    (
                        sender_id,
                        None,
                        amount,
                        "Transfer",
                        "P2P",
                        "FAILED",
                        "FAILED",
                        "Web",
                        location,
                        "Receiver not found"
                    )
                )

                db.commit()

                return render_template(
                    "transaction_result.html",
                    status="failed",
                    title="Transaction Failed",
                    message="Receiver not found.",
                    fraud_status="FAILED"
                )

            # Self transfer
            if receiver["user_id"] == sender_id:

                cursor.execute(
                    """
                    INSERT INTO transactions
                    (
                        sender_id, receiver_id, amount,
                        transaction_type, category,
                        status, fraud_status,
                        device_type, location, notes
                    )
                    VALUES
                    (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    (
                        sender_id,
                        receiver["user_id"],
                        amount,
                        "Transfer",
                        "P2P",
                        "FAILED",
                        "FAILED",
                        "Web",
                        location,
                        "Self transfer attempt"
                    )
                )

                db.commit()

                return render_template(
                    "transaction_result.html",
                    status="failed",
                    title="Transaction Failed",
                    message="Cannot transfer money to yourself.",
                    fraud_status="FAILED"
                )

            # Balance check
            if sender["balance"] < amount:

                cursor.execute(
                    """
                    INSERT INTO transactions
                    (
                        sender_id, receiver_id, amount,
                        transaction_type, category,
                        status, fraud_status,
                        device_type, location, notes
                    )
                    VALUES
                    (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                    """,
                    (
                        sender_id,
                        receiver["user_id"],
                        amount,
                        "Transfer",
                        "P2P",
                        "FAILED",
                        "FAILED",
                        "Web",
                        location,
                        "Insufficient Balance"
                    )
                )

                db.commit()

                return render_template(
                    "transaction_result.html",
                    status="failed",
                    title="Transaction Failed",
                    message=f"Insufficient Balance. Available Balance: ₹{sender['balance']}",
                    fraud_status="FAILED"
                )

            # Deduct sender balance
            cursor.execute(
                "UPDATE users SET balance = balance - %s WHERE user_id=%s",
                (amount, sender_id)
            )

            # Add receiver balance
            cursor.execute(
                "UPDATE users SET balance = balance + %s WHERE user_id=%s",
                (amount, receiver["user_id"])
            )

            # Success transaction
            cursor.execute(
                """
                INSERT INTO transactions
                (
                    sender_id,
                    receiver_id,
                    amount,
                    transaction_type,
                    category,
                    status,
                    fraud_status,
                    device_type,
                    location,
                    notes
                )
                VALUES
                (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """,
                (
                    sender_id,
                    receiver["user_id"],
                    amount,
                    "Transfer",
                    "P2P",
                    "SUCCESS",
                    "Safe",
                    "Web",
                    location,
                    "Money Transfer"
                )
            )

            db.commit()

        return render_template(
            "transaction_result.html",
            status="success",
            title="Transfer Successful",
            message="Money transferred successfully.",
            receiver=receiver_phone,
            amount=amount,
            fraud_status="Safe Transaction"
        )

    return render_template("transfer.html")    

@app.route("/wallet/add", methods=["POST"])
@login_required
def add_money():
    amount = parse_amount(request_value("amount"))

    if amount is None:
        return jsonify({"error": "Enter a valid amount."}), 400

    user_id = current_user_id()

    # Get location
    g = geocoder.ip("me")
    location = g.city if g.city else "Unknown"

    with get_db() as db:
        cursor = db.cursor()

        # Update wallet balance
        cursor.execute(
            "UPDATE wallet SET balance = balance + %s WHERE user_id = %s",
            (amount, user_id)
        )

        # Record transaction
        cursor.execute(
            """
            INSERT INTO transactions
                (
                    sender_id,
                    receiver_id,
                    amount,
                    transaction_type,
                    category,
                    status,
                    fraud_status,
                    location,
                    notes
                )
            VALUES
                (
                    NULL,
                    %s,
                    %s,
                    'ADD_MONEY',
                    'Wallet Top Up',
                    'SUCCESS',
                    'Safe Transaction',
                    %s,
                    'Wallet recharge'
                )
            """,
            (user_id, amount, location)
        )

        db.commit()

    if wants_json():
        return jsonify({"message": "Money added successfully"})

    flash("Money added successfully.", "success")
    return redirect(url_for("wallet"))


@app.route("/send-money", methods=["POST"])
@login_required
def send_money():
    user_id = current_user_id()

    receiver_phone = request_value("receiver_mobile", "").strip()
    amount = parse_amount(request_value("amount"))
    device_type = request_value("device_type", "Web")
    location = request_value("location", "Unknown")

    if amount is None or not receiver_phone:
        return jsonify({"error": "Receiver phone and valid amount are required."}), 400

    features = build_fraud_features(user_id, amount, device_type, location)
    fraud_status = predict_fraud(features)

    with get_db() as db:
        cursor = db.cursor(dictionary=True)

        # Find receiver by phone number
        cursor.execute(
            "SELECT user_id, name FROM users WHERE phone = %s",
            (receiver_phone,)
        )
        receiver = cursor.fetchone()

        # Receiver not found
        if not receiver:
            cursor.execute(
                """
                INSERT INTO transactions
                    (sender_id, receiver_id, amount, transaction_type,
                     category, status, fraud_status, device_type,
                     location, notes)
                VALUES
                    (%s, %s, %s, 'TRANSFER', 'Peer Transfer',
                     'FAILED', %s, %s, %s, 'Receiver not found')
                """,
                (
                    user_id,
                    None,
                    amount,
                    fraud_status,
                    device_type,
                    location
                ),
            )

            db.commit()

            return render_template(
                "transaction_result.html",
                status="failed",
                title="Transaction Failed",
                message="Receiver not found.",
                fraud_status=fraud_status
            ), 404

        # Self transfer
        if receiver["user_id"] == user_id:
            cursor.execute(
                """
                INSERT INTO transactions
                    (sender_id, receiver_id, amount, transaction_type,
                     category, status, fraud_status, device_type,
                     location, notes)
                VALUES
                    (%s, %s, %s, 'TRANSFER', 'Peer Transfer',
                     'FAILED', %s, %s, %s, 'Self transfer attempt')
                """,
                (
                    user_id,
                    receiver["user_id"],
                    amount,
                    fraud_status,
                    device_type,
                    location
                ),
            )

            db.commit()

            return render_template(
                "transaction_result.html",
                status="failed",
                title="Transaction Failed",
                message="You cannot transfer money to yourself.",
                fraud_status=fraud_status
            ), 400

        # Check sender balance
        cursor.execute(
            "SELECT balance FROM wallet WHERE user_id = %s FOR UPDATE",
            (user_id,)
        )
        sender_wallet = cursor.fetchone()

        if not sender_wallet or sender_wallet["balance"] < amount:
            cursor.execute(
                """
                INSERT INTO transactions
                    (sender_id, receiver_id, amount, transaction_type,
                     category, status, fraud_status, device_type,
                     location, notes)
                VALUES
                    (%s, %s, %s, 'TRANSFER', 'Peer Transfer',
                     'FAILED', %s, %s, %s, 'Insufficient balance')
                """,
                (
                    user_id,
                    receiver["user_id"],
                    amount,
                    fraud_status,
                    device_type,
                    location
                ),
            )

            db.commit()

            return render_template(
                "transaction_result.html",
                status="failed",
                title="Transaction Failed",
                message="Insufficient Balance",
                fraud_status=fraud_status
            ), 400

        # Fraud handling
        if fraud_status == "High Fraud Risk":
            status = "PENDING"
            note = "Held for manual review due to high fraud risk"
        else:
            status = "SUCCESS"
            note = "Transfer completed"

            cursor.execute(
                "UPDATE wallet SET balance = balance - %s WHERE user_id = %s",
                (amount, user_id)
            )

            cursor.execute(
                "UPDATE wallet SET balance = balance + %s WHERE user_id = %s",
                (amount, receiver["user_id"])
            )

        # Record transaction
        cursor.execute(
            """
            INSERT INTO transactions
                (sender_id, receiver_id, amount, transaction_type,
                 category, status, fraud_status, device_type,
                 location, notes)
            VALUES
                (%s, %s, %s, 'TRANSFER', 'Peer Transfer',
                 %s, %s, %s, %s, %s)
            """,
            (
                user_id,
                receiver["user_id"],
                amount,
                status,
                fraud_status,
                device_type,
                location,
                note
            ),
        )

        db.commit()

    response = {
        "message": note,
        "status": status,
        "fraud_status": fraud_status
    }

    if wants_json():
        return jsonify(response)

    flash(
        f"{note}. Fraud status: {fraud_status}",
        "success" if status == "SUCCESS" else "warning"
    )

    return redirect(url_for("transactions"))

@app.route("/bills")
@login_required
def bills_page():
    return render_template("bills.html", user=get_user_summary(current_user_id()))


@app.route("/pay-bill", methods=["POST"])
@login_required
def pay_bill():
    user_id = current_user_id()
    bill_type = request_value("bill_type", "")
    amount = parse_amount(request_value("amount"))
    device_type = request_value("device_type", "Web")
    location = request_value("location", "Unknown")
    allowed = {"Electricity", "Water", "Internet", "Mobile Recharge"}

    if amount is None or bill_type not in allowed:
        return jsonify({"error": "Valid bill type and amount are required."}), 400

    features = build_fraud_features(user_id, amount, device_type, location)
    fraud_status = predict_fraud(features)

    with get_db() as db:
        cursor = db.cursor(dictionary=True)
        cursor.execute("SELECT balance FROM wallet WHERE user_id = %s FOR UPDATE", (user_id,))
        wallet_row = cursor.fetchone()
        if not wallet_row or wallet_row["balance"] < amount:
            status = "FAILED"
            cursor.execute(
                "INSERT INTO bills (user_id, bill_type, amount, status) VALUES (%s, %s, %s, %s)",
                (user_id, bill_type, amount, status),
            )
            cursor.execute(
                """
                INSERT INTO transactions
                    (sender_id, amount, transaction_type, category, status, fraud_status, device_type, location, notes)
                VALUES (%s, %s, 'BILL_PAYMENT', %s, 'FAILED', %s, %s, %s, 'Insufficient balance')
                """,
                (user_id, amount, bill_type, fraud_status, device_type, location),
            )
            db.commit()
            return jsonify({"error": "Insufficient balance.", "fraud_status": fraud_status}), 400

        status = "PENDING" if fraud_status == "High Fraud Risk" else "PAID"
        tx_status = "PENDING" if status == "PENDING" else "SUCCESS"
        if status == "PAID":
            cursor.execute("UPDATE wallet SET balance = balance - %s WHERE user_id = %s", (amount, user_id))

        cursor.execute(
            "INSERT INTO bills (user_id, bill_type, amount, status) VALUES (%s, %s, %s, %s)",
            (user_id, bill_type, amount, status),
        )
        cursor.execute(
            """
            INSERT INTO transactions
                (sender_id, amount, transaction_type, category, status, fraud_status, device_type, location, notes)
            VALUES (%s, %s, 'BILL_PAYMENT', %s, %s, %s, %s, %s, 'Bill payment')
            """,
            (user_id, amount, bill_type, tx_status, fraud_status, device_type, location),
        )
        db.commit()

    message = "Bill payment completed." if status == "PAID" else "Bill payment held for review."
    if wants_json():
        return jsonify({"message": message, "status": status, "fraud_status": fraud_status})
    flash(f"{message} Fraud status: {fraud_status}", "success" if status == "PAID" else "warning")
    return redirect(url_for("transactions"))


@app.route("/transactions")
@login_required
def transactions():
    user_id = current_user_id()
    with get_db() as db:
        cursor = db.cursor(dictionary=True)
        cursor.execute(
            """
            SELECT t.transaction_id, t.amount, t.transaction_type, t.category,
                   t.transaction_time, t.status, t.fraud_status,t.location, t.notes,
                   s.name AS sender, r.name AS receiver
            FROM transactions t
            LEFT JOIN users s ON s.user_id = t.sender_id
            LEFT JOIN users r ON r.user_id = t.receiver_id
            WHERE t.sender_id = %s OR t.receiver_id = %s
            ORDER BY t.transaction_time DESC
            """,
            (user_id, user_id),
        )
        rows = cursor.fetchall()

    if wants_json():
        return jsonify({"transactions": rows})
    return render_template("transactions.html", user=get_user_summary(user_id), transactions=rows)


@app.route("/fraud-check", methods=["POST"])
@login_required
def fraud_check():
    amount = parse_amount(request_value("amount"))
    if amount is None:
        return jsonify({"error": "Valid amount is required."}), 400
    features = build_fraud_features(
        current_user_id(),
        amount,
        request_value("device_type", "Web"),
        request_value("location", "Unknown"),
    )
    return jsonify({"fraud_status": predict_fraud(features), "features": features})


@app.route("/generate-insights", methods=["GET", "POST"])
@login_required
def generate_insights_route():
    payload = dashboard_payload(current_user_id())
    if wants_json():
        return jsonify({"insight": payload["ai_insight"]})
    return render_template("insights.html", **payload)


if __name__ == "__main__":
    app.run(debug=True)
