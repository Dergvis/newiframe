from datetime import datetime, date
from pathlib import Path
import csv
from collections import defaultdict


from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    abort,
    flash,
)

from config import USERS_ROOT

from client_service import (
    get_all_clients,
    get_client,
    get_company,
    update_company_profile,
    list_company_requests,
    get_request,
    create_request,
    update_request,
    get_company_erp_json,
    sync_erp_with_polia,
)

from bank_service import (
    list_available_banks,
    send_request_to_bank,
    get_bank_status,
)

import json


app = Flask(__name__)
app.secret_key = "dev-secret-key"  # заменить позже


# =========================================================
# ГЛАВНАЯ
# =========================================================

@app.route("/")
def index():
    return redirect(url_for("clients_view"))


# =========================================================
# 1️⃣ СПИСОК КЛИЕНТОВ
# =========================================================

@app.route("/clients")
def clients_view():
    clients = get_all_clients()
    return render_template(
        "clients.html",
        clients=clients,
    )


# =========================================================
# 2️⃣ КЛИЕНТ (СПИСОК КОМПАНИЙ)
# =========================================================

@app.route("/client/<tg_id>/<username>")
def client_view(tg_id, username):
    client = get_client(tg_id, username)
    if not client:
        abort(404)

    return render_template(
        "client.html",
        client=client,
    )


# =========================================================
# 3️⃣ КОМПАНИЯ
# =========================================================

@app.route("/company/<tg_id>/<username>/<company_id>")
def company_view(tg_id, username, company_id):
    company = get_company(tg_id, username, company_id)
    if not company:
        abort(404)

    requests = list_company_requests(tg_id, username, company_id)

    # ✅ Теперь читаем ERP, а не Polia
    api_data = get_company_erp_json(tg_id, username, company_id)

    return render_template(
        "company.html",
        company=company,
        requests=requests,
        api_data=api_data,
    )


# =========================================================
# 3.1️⃣ ОБНОВЛЕНИЕ АНКЕТЫ КОМПАНИИ
# =========================================================

@app.route(
    "/company/<tg_id>/<username>/<company_id>/update",
    methods=["POST"],
)
def company_update(tg_id, username, company_id):
    form_data = request.form.to_dict()

    update_company_profile(
        tg_id=tg_id,
        username=username,
        company_id=company_id,
        data=form_data,
    )

    flash("Данные компании обновлены")

    return redirect(url_for(
        "company_view",
        tg_id=tg_id,
        username=username,
        company_id=company_id,
    ))


# =========================================================
# 4️⃣ СОЗДАНИЕ ЗАЯВКИ
# =========================================================

@app.route(
    "/company/<tg_id>/<username>/<company_id>/create_request",
    methods=["POST"],
)
def request_create_view(tg_id, username, company_id):
    new_request_id = create_request(tg_id, username, company_id)

    flash("Заявка создана")

    return redirect(url_for("request_view", request_id=new_request_id))


# =========================================================
# 5️⃣ ЗАЯВКА
# =========================================================

@app.route("/request/<request_id>")
def request_view(request_id):
    req = get_request(request_id)
    if not req:
        abort(404)

    req["request_id"] = request_id

    banks = list_available_banks()

    return render_template(
        "request.html",
        request=req,
        banks=banks,
    )


# =========================================================
# 5.1️⃣ ОБНОВЛЕНИЕ ЗАЯВКИ
# =========================================================

@app.route("/request/<request_id>/update", methods=["POST"])
def request_update_view(request_id):
    form_data = request.form.to_dict()

    update_request(
        request_id=request_id,
        data=form_data,
    )

    flash("Заявка обновлена")

    return redirect(url_for("request_view", request_id=request_id))


# =========================================================
# 6️⃣ РАБОТА С БАНКАМИ
# =========================================================

@app.route("/request/<request_id>/send/<bank_code>", methods=["POST"])
def send_to_bank(request_id, bank_code):
    result = send_request_to_bank(request_id, bank_code)

    if result.get("success"):
        flash("Заявка отправлена в банк")
    else:
        flash(f"Ошибка отправки: {result.get('error')}")

    return redirect(url_for("request_view", request_id=request_id))


@app.route("/request/<request_id>/bank/<bank_code>")
def bank_status_view(request_id, bank_code):
    status = get_bank_status(request_id, bank_code)

    return render_template(
        "bank_status.html",
        status=status,
        request_id=request_id,
        bank_code=bank_code,
    )


# =========================================================
# 7️⃣ ОБНОВЛЕНИЕ Polia + АКТИВНЫЙ SYNC В ERP
# =========================================================

@app.route(
    "/company/<tg_id>/<username>/<company_id>/update/<section>",
    methods=["POST"],
)
def update_api_section(tg_id, username, company_id, section):

    from pathlib import Path
    import json

    # Путь к ERP
    erp_path = (
        USERS_ROOT
        / tg_id
        / "jobs"
        / username
        / company_id
        / "erp_data.json"
    )

    if not erp_path.exists():
        # если ERP нет — создаём через sync
        sync_erp_with_polia(tg_id, username, company_id)

    # Загружаем ERP
    with open(erp_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Обновляем вложенные поля
    for key, value in request.form.items():
        keys = key.split(".")
        target = data

        for k in keys[:-1]:
            if k not in target or not isinstance(target[k], dict):
                target[k] = {}
            target = target[k]

        target[keys[-1]] = value

    # Сохраняем ERP
    with open(erp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

    flash("Данные обновлены")

    return redirect(
        url_for(
            "company_view",
            tg_id=tg_id,
            username=username,
            company_id=company_id,
        )
    )

# =========================================================
# 📊 СТАТИСТИКА
# =========================================================

@app.route("/stats")
def stats_index():
    # Даты из query params: /stats?start=2025-12-01&end=2025-12-31
    start = request.args.get("start", "")
    end = request.args.get("end", "")
    return render_template("stats_index.html", start=start, end=end)
    
def stats_view():
    from client_service import get_all_clients

    clients = get_all_clients()

    total_clients = len(clients)
    total_companies = sum(c["companies_count"] for c in clients)

    # считаем заявки
    from config import USERS_ROOT
    from data_store import read_json

    total_requests = 0

    for tg_dir in USERS_ROOT.glob("*"):
        for req_file in tg_dir.glob("**/requests/*.json"):
            total_requests += 1

    return render_template(
        "stats.html",
        total_clients=total_clients,
        total_companies=total_companies,
        total_requests=total_requests,
    )


@app.route("/stats/erp")
def stats_erp():

    clients = get_all_clients()

    total_clients = len(clients)
    total_companies = sum(c["companies_count"] for c in clients)

    total_requests = 0
    statuses = {}

    for req_file in USERS_ROOT.glob("**/requests/*.json"):
        total_requests += 1

        try:
            with open(req_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                status = data.get("status", "unknown")
                statuses[status] = statuses.get(status, 0) + 1
        except:
            pass

    return render_template(
        "stats_erp.html",
        total_clients=total_clients,
        total_companies=total_companies,
        total_requests=total_requests,
        statuses=statuses,
    )

def _parse_dt(s: str) -> datetime | None:
    s = (s or "").strip()
    if not s:
        return None
    # формат: 2025-12-05 22:35:35
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def _parse_date(s: str) -> date | None:
    s = (s or "").strip()
    if not s:
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None


@app.route("/stats/bot")
def stats_bot():
    stats_path = Path("/home/app/tg-bot/stats.csv")

    start_q = request.args.get("start", "")
    end_q = request.args.get("end", "")

    start_d = _parse_date(start_q)
    end_d = _parse_date(end_q)

    # Сессии заявок: (user_id, session_index)
    # session_index увеличиваем каждый раз, когда видим "Направить еще одну заявку"
    session_idx_by_user = defaultdict(int)
    sessions = defaultdict(lambda: {
        "user_id": None,
        "start_at": None,
        "contract_at": None,
        "bank_at": None,
        "docs_at": None,
        "submit_at": None,
        "events": 0,
    })

    # Для графиков по дням
    starts_by_day = defaultdict(int)
    submits_by_day = defaultdict(int)

    if stats_path.exists():
        with stats_path.open("r", encoding="utf-8") as f:
            reader = csv.reader(f, delimiter=";")
            for row in reader:
                if len(row) < 5:
                    continue

                ts = _parse_dt(row[0])
                if not ts:
                    continue

                # фильтр по датам
                if start_d and ts.date() < start_d:
                    continue
                if end_d and ts.date() > end_d:
                    continue

                user_id = (row[1] or "").strip()
                event_type = (row[3] or "").strip()
                payload = (row[4] or "").strip()

                if not user_id:
                    continue

                # Текущая сессия пользователя
                key = (user_id, session_idx_by_user[user_id])
                s = sessions[key]
                s["user_id"] = user_id
                s["events"] += 1

                # 1) Старт (фиксируем и открываем "новую сессию", чтобы шаги шли в неё)
                # Старт у тебя появляется как text_message/reply_button с payload "Направить еще одну заявку"
                if "Направить еще одну заявку" in payload:
                    # если это уже был какой-то прогресс — начинаем новую сессию
                    # (чтобы повторные старты не затирали текущую)
                    if s["start_at"] is not None or s["contract_at"] or s["bank_at"] or s["docs_at"] or s["submit_at"]:
                        session_idx_by_user[user_id] += 1
                        key = (user_id, session_idx_by_user[user_id])
                        s = sessions[key]
                        s["user_id"] = user_id

                    if s["start_at"] is None:
                        s["start_at"] = ts
                        starts_by_day[ts.date().isoformat()] += 1

                # 2) Загрузка контракта — ориентируемся на callback intake:file
                if "intake:file" in payload and s["contract_at"] is None:
                    s["contract_at"] = ts

                # 3) Выбор банка — bank:toggle
                if "bank:toggle" in payload and s["bank_at"] is None:
                    s["bank_at"] = ts

                # 4) Загрузка документов — doc:upload
                if "doc:upload" in payload and s["docs_at"] is None:
                    s["docs_at"] = ts

                # 5) Submit — doc:submit
                if "doc:submit" in payload and s["submit_at"] is None:
                    s["submit_at"] = ts
                    submits_by_day[ts.date().isoformat()] += 1

    # --- считаем воронку ---
    all_sessions = list(sessions.values())

    def cnt(field):  # сколько сессий дошло до шага
        return sum(1 for s in all_sessions if s.get(field) is not None)

    started = cnt("start_at")
    contract = cnt("contract_at")
    bank = cnt("bank_at")
    docs = cnt("docs_at")
    submit = cnt("submit_at")

    funnel = [
        {"step": "Старт заявки", "value": started},
        {"step": "Выбор способа/контракт (intake:file)", "value": contract},
        {"step": "Выбор банка (bank:toggle)", "value": bank},
        {"step": "Загрузка документов (doc:upload)", "value": docs},
        {"step": "Отправка (doc:submit)", "value": submit},
    ]

    # drop-off и конверсия
    for i in range(len(funnel)):
        if i == 0:
            funnel[i]["conv_prev"] = 100.0
            funnel[i]["drop"] = 0
        else:
            prev = funnel[i-1]["value"]
            cur = funnel[i]["value"]
            funnel[i]["conv_prev"] = round((cur / prev * 100.0), 1) if prev else 0.0
            funnel[i]["drop"] = prev - cur

    # --- время между шагами (среднее) ---
    def avg_delta(a, b):
        deltas = []
        for s in all_sessions:
            ta = s.get(a)
            tb = s.get(b)
            if ta and tb and tb >= ta:
                deltas.append((tb - ta).total_seconds())
        if not deltas:
            return None
        sec = sum(deltas) / len(deltas)
        # показываем в минутах
        return round(sec / 60.0, 2)

    step_times = [
        {"pair": "Старт → Контракт", "minutes": avg_delta("start_at", "contract_at")},
        {"pair": "Контракт → Банк", "minutes": avg_delta("contract_at", "bank_at")},
        {"pair": "Банк → Документы", "minutes": avg_delta("bank_at", "docs_at")},
        {"pair": "Документы → Submit", "minutes": avg_delta("docs_at", "submit_at")},
    ]

    # --- данные для графика по дням ---
    # соберём все даты в диапазоне, где вообще есть события
    days = sorted(set(list(starts_by_day.keys()) + list(submits_by_day.keys())))
    starts_series = [starts_by_day[d] for d in days]
    submits_series = [submits_by_day[d] for d in days]

    return render_template(
        "stats_bot.html",
        start=start_q,
        end=end_q,
        funnel=funnel,
        step_times=step_times,
        days=days,
        starts_series=starts_series,
        submits_series=submits_series,
        total_sessions=started,
    )


# =========================================================
# ОБРАБОТКА 404
# =========================================================

@app.errorhandler(404)
def not_found(e):
    return render_template("404.html"), 404


# =========================================================
# ЗАПУСК
# =========================================================

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
