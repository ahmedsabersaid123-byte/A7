import os
import secrets
from datetime import datetime, timezone
from urllib.parse import urlparse

from flask import Flask, render_template, request, redirect, url_for, session, jsonify, abort

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "change-this-before-deploying")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
SHARES = {}
REPORTS = {}

def logged_in():
    return session.get("admin") is True

def valid_target(value):
    try:
        parsed = urlparse(value)
        return parsed.scheme in ("https", "http") and bool(parsed.netloc)
    except Exception:
        return False

@app.get("/")
def home():
    if not logged_in():
        return render_template("login.html")
    return render_template("dashboard.html")

@app.post("/login")
def login():
    if not ADMIN_PASSWORD:
        return "ADMIN_PASSWORD is not configured on the hosting service.", 503
    if secrets.compare_digest(request.form.get("password", ""), ADMIN_PASSWORD):
        session["admin"] = True
        return redirect(url_for("home"))
    return render_template("login.html", error="كلمة المرور غير صحيحة"), 401

@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("home"))

@app.post("/api/create")
def create_share():
    if not logged_in():
        abort(401)
    target = request.form.get("target", "").strip()
    if not valid_target(target):
        return jsonify(error="اكتب رابطًا صحيحًا يبدأ بـ https:// أو http://"), 400
    token = secrets.token_urlsafe(24)
    SHARES[token] = {"target": target, "created": datetime.now(timezone.utc).isoformat()}
    return jsonify(url=request.host_url.rstrip("/") + url_for("share", token=token))

@app.get("/s/<token>")
def share(token):
    item = SHARES.get(token)
    if not item or item.get("used"):
        return "رابط المشاركة غير صالح أو تم استخدامه بالفعل.", 404
    return render_template("share.html", token=token, target=item["target"])

@app.post("/api/report/<token>")
def receive_report(token):
    item = SHARES.get(token)
    if not item or item.get("used"):
        return jsonify(error="رابط المشاركة غير صالح أو تم استخدامه بالفعل"), 404
    data = request.get_json(silent=True) or {}
    try:
        lat = float(data["latitude"])
        lon = float(data["longitude"])
        accuracy = float(data["accuracy"])
        if not (-90 <= lat <= 90 and -180 <= lon <= 180 and 0 <= accuracy <= 100000):
            raise ValueError()
    except (KeyError, TypeError, ValueError):
        return jsonify(error="بيانات الموقع غير صالحة"), 400

    item["used"] = True
    REPORTS[token] = {
        "latitude": lat,
        "longitude": lon,
        "accuracy": round(accuracy),
        "time": datetime.now(timezone.utc).isoformat(),
        "target": item["target"],
    }
    return jsonify(ok=True, redirect=item["target"])

@app.get("/api/reports")
def get_reports():
    if not logged_in():
        abort(401)
    return jsonify([
        {"token": token, **report}
        for token, report in REPORTS.items()
    ])

@app.post("/api/delete/<token>")
def delete_report(token):
    if not logged_in():
        abort(401)
    REPORTS.pop(token, None)
    SHARES.pop(token, None)
    return jsonify(ok=True)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
