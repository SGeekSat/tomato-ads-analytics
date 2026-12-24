
from fastapi import FastAPI
from pydantic import BaseModel

from ai_analyst.query_engine import answer_question

app = FastAPI(
    title="Tomato Ads AI Analyst",
    description="Read-only natural language analytics API",
    version="1.0.0"
)


class QuestionRequest(BaseModel):
    question: str


@app.get("/")
def home():
    return {
        "message": "Tomato Ads AI Analyst API is running."
    }


@app.get("/health")
def health():
    return {
        "status": "healthy"
    }


@app.post("/api/ask")
def ask_question(request: QuestionRequest):

    return answer_question(request.question)
