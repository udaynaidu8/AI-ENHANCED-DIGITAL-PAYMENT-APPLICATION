# AI-Enhanced Digital Payment Application

AI PayFlow is a Flask, MySQL, Bootstrap 5, Scikit-learn, and OpenAI API digital payment application. It includes user authentication, wallet management, peer transfers, bill payment, transaction history, Random Forest fraud detection, AI financial insights, REST endpoints, CSRF protection, and dashboard charts.

## Project Structure

```text
AI_Digital_Payment/
app.py
config.py
requirements.txt
.env.example
database/payment.sql
ml/fraud_dataset.csv
ml/fraud_train.py
ml/fraud_predict.py
ml/fraud_model.pkl
ai/insight_generator.py
templates/
static/css/style.css
static/js/app.js
static/images/
```

## Setup

1. Create and activate a virtual environment.

```powershell
python -m venv .venv
.\.venv\Scripts\activate
```

2. Install dependencies.

```powershell
pip install -r requirements.txt
```

3. Create your environment file.

```powershell
Copy-Item .env.example .env
```

Update `.env` with your MySQL credentials and optional `OPENAI_API_KEY`.

4. Create the MySQL database.

```powershell
mysql -u root -p < database/payment.sql
```

5. Train or refresh the fraud model.

```powershell
python ml/fraud_train.py
```

6. Run the Flask app.

```powershell
python app.py
```

Open `http://127.0.0.1:5000`.

## REST APIs

All POST APIs are CSRF-protected. Browser forms include CSRF automatically. JSON clients must send `X-CSRFToken` with the token from the rendered page meta tag.

- `POST /register`
- `POST /login`
- `GET /logout`
- `POST /wallet/add`
- `GET /wallet/balance`
- `POST /send-money`
- `POST /pay-bill`
- `GET /transactions`
- `POST /fraud-check`
- `GET|POST /generate-insights`

## Security Notes

- Passwords are hashed with Werkzeug.
- SQL uses parameterized MySQL queries.
- Flask-WTF CSRF protection is enabled globally.
- Sessions use HTTP-only cookies and configurable secure cookies.
- Inputs are validated on both client and server.
- Secrets and API keys are loaded from environment variables.

## OpenAI Integration

`ai/insight_generator.py` uses the OpenAI API when `OPENAI_API_KEY` is configured. If no key is set or the request fails, it returns a local deterministic financial insight so the dashboard continues to run.
