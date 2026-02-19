import os
import requests
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from dotenv import load_dotenv

# -----------------------------
# Load Environment Variables
# -----------------------------
load_dotenv()


DATABASE_URL = os.getenv("DATABASE_URL")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL environment variable not set")

if not GROQ_API_KEY:
    raise ValueError("GROQ_API_KEY environment variable not set")

# -----------------------------
# FastAPI Setup
# -----------------------------
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:4200"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------
# Database Setup
# -----------------------------
engine = create_engine(DATABASE_URL)

# -----------------------------
# Dynamic Schema Extraction
# -----------------------------
def extract_schema():
    schema_description = ""

    with engine.connect() as conn:

        # Get all user tables (exclude system schemas)
        tables = conn.execute(text("""
            SELECT table_schema, table_name
            FROM information_schema.tables
            WHERE table_schema NOT IN ('information_schema', 'pg_catalog')
            AND table_type = 'BASE TABLE';
        """)).fetchall()

        for table in tables:
            schema_name = table[0]
            table_name = table[1]

            schema_description += f"\nTable: {schema_name}.{table_name}\n"

            # Get columns
            columns = conn.execute(text(f"""
                SELECT column_name, data_type
                FROM information_schema.columns
                WHERE table_schema = '{schema_name}'
                AND table_name = '{table_name}';
            """)).fetchall()

            for col in columns:
                schema_description += f"  - {col[0]} ({col[1]})\n"

        # Get foreign keys
        fks = conn.execute(text("""
            SELECT
                tc.table_schema,
                tc.table_name,
                kcu.column_name,
                ccu.table_schema AS foreign_schema,
                ccu.table_name AS foreign_table,
                ccu.column_name AS foreign_column
            FROM
                information_schema.table_constraints AS tc
                JOIN information_schema.key_column_usage AS kcu
                  ON tc.constraint_name = kcu.constraint_name
                JOIN information_schema.constraint_column_usage AS ccu
                  ON ccu.constraint_name = tc.constraint_name
            WHERE constraint_type = 'FOREIGN KEY'
            AND tc.table_schema NOT IN ('information_schema', 'pg_catalog');
        """)).fetchall()

        if fks:
            schema_description += "\nForeign Keys:\n"
            for fk in fks:
                schema_description += (
                    f"{fk[0]}.{fk[1]}.{fk[2]} "
                    f"-> {fk[3]}.{fk[4]}.{fk[5]}\n"
                )

    return schema_description



# Extract schema once at startup
SCHEMA_DESCRIPTION = extract_schema()

# -----------------------------
# Request Model
# -----------------------------
class ChatRequest(BaseModel):
    query: str


# -----------------------------
# LLM Call (Groq)
# -----------------------------
def call_llm(user_query: str) -> str:

    system_prompt = (
        "You are a PostgreSQL SQL generator.\n"
        "Given the following database schema, generate ONLY valid PostgreSQL SQL.\n"
        "Do not explain.\n"
        "Return only SQL.\n\n"
    )

    full_prompt = (
        system_prompt +
        SCHEMA_DESCRIPTION +
        "\nUser Query:\n" +
        user_query
    )

    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={
            "Authorization": f"Bearer {GROQ_API_KEY}",
            "Content-Type": "application/json"
        },
        json={
            "model": "llama-3.3-70b-versatile",
            "messages": [
                {"role": "user", "content": full_prompt}
            ],
            "temperature": 0
        }
    )

    result = response.json()

    sql = result["choices"][0]["message"]["content"].strip()

    # Remove markdown code fences if present
    if sql.startswith("```"):
        sql = sql.replace("```sql", "").replace("```", "").strip()

    return sql


# -----------------------------
# SQL Execution
# -----------------------------
def execute_sql(sql: str):
    try:
        with engine.connect() as conn:
            result = conn.execute(text(sql))

            try:
                rows = [dict(row._mapping) for row in result.fetchall()]
            except:
                rows = []

            return rows, None

    except SQLAlchemyError as e:
        return None, str(e)


# -----------------------------
# Endpoint
# -----------------------------
@app.post("/chat")
def chat(request: ChatRequest):

    generated_sql = call_llm(request.query)

    results, error = execute_sql(generated_sql)

    return {
        "generated_sql": generated_sql,
        "results": results,
        "error": error
    }