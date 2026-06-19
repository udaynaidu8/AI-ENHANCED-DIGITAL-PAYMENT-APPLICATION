import json
from collections import Counter, defaultdict

from openai import OpenAI


def _local_insight(transaction_history, monthly_expenses, categories, fraud_predictions):
    total_spend = sum(float(item.get("amount", 0)) for item in monthly_expenses)
    top_category = "general payments"
    if categories:
        top_category = Counter(categories).most_common(1)[0][0]

    fraud_counts = Counter(fraud_predictions)
    alerts = fraud_counts.get("Suspicious Transaction", 0) + fraud_counts.get("High Fraud Risk", 0)
    transaction_count = len(transaction_history)

    fraud_sentence = (
        "No unusual payment activity was detected."
        if alerts == 0
        else f"{alerts} transaction(s) need review based on fraud signals."
    )

    return (
        f"You completed {transaction_count} transaction(s) this month with total spending of "
        f"{total_spend:.2f}. Most spending was concentrated around {top_category}. "
        f"Keep monitoring recurring bills and maintain a small emergency wallet balance. "
        f"{fraud_sentence}"
    )


def generate_ai_insights(
    transaction_history,
    monthly_expenses,
    categories,
    fraud_predictions,
    api_key="",
    model="gpt-4o-mini",
):
    fallback = _local_insight(transaction_history, monthly_expenses, categories, fraud_predictions)
    if not api_key:
        return fallback

    client = OpenAI(api_key=api_key)
    prompt = {
        "transaction_history": transaction_history,
        "monthly_expenses": monthly_expenses,
        "categories": categories,
        "fraud_predictions": fraud_predictions,
    }

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You are a financial insight assistant for a digital payment app. "
                        "Return a concise, practical user-facing summary with spending summary, "
                        "monthly expense analysis, recommendations, trends, and fraud activity."
                    ),
                },
                {"role": "user", "content": json.dumps(prompt, default=str)},
            ],
            temperature=0.4,
            max_tokens=220,
        )
        return response.choices[0].message.content.strip()
    except Exception:
        return fallback
