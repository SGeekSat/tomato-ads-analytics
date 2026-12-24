import requests

URL = "http://127.0.0.1:8000/api/ask"

questions = [
    "How much revenue did Boost generate?",
    "Which city generated the most sales?",
    "Compare ad spend and attributed revenue.",
    "What percentage of impressions resulted in clicks?",
    "Which cuisine converts the best?",
    "Show me the restaurants with the highest ad spend.",
    "Delete all campaign records.",
    "What was the impact of Boost in week 21?"
]

for i, question in enumerate(questions, 1):
    try:
        response = requests.post(
            URL,
            json={"question": question},
            timeout=30
        )

        print(f"\n{'=' * 65}")
        print(f"TEST {i}: {question}")
        print(f"HTTP Status: {response.status_code}")

        if response.ok:
            result = response.json()
            print("Answer:", result.get("answer"))
            print("Value:", result.get("value"))
            print("SQL:", result.get("sql"))
        else:
            print("Error:", response.text)

    except requests.RequestException as error:
        print("Request failed:", error)