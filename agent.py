from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from langchain.tools import tool
from langchain_mistralai import ChatMistralAI
from langchain.agents import create_agent
from create_local_db import DB_PATH_ENV, DEFAULT_DB, bootstrap_database
import getpass
import os
from typing import List
from dotenv import load_dotenv
import sqlite3
from pathlib import Path

load_dotenv()
key = os.getenv("MISTRAL_API_KEY")

if not key:
    raise RuntimeError(
        "Missing MISTRAL_API_KEY environment variable. Set it in your .env or environment.")


def _resolve_db_path() -> Path:
    env_value = os.getenv(DB_PATH_ENV)
    if env_value:
        return Path(env_value).expanduser().resolve()
    return DEFAULT_DB.resolve()


DB_PATH = _resolve_db_path()


@tool
def list_tables() -> str:
    """Lists every table in the database. ALWAYS run this first to understand the dataset."""
    query = """
    SELECT name
    FROM sqlite_master
    WHERE type = 'table'
    ORDER BY name
    """
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(query).fetchall()
    if not rows:
        return "No tables were found in this database."
    names = "\n- ".join(name for (name,) in rows)
    return f"Available tables:\n- {names}"


@tool
def describe_table(table_name: str) -> str:
    """Returns the schema (columns, types, keys) for a table. Use this before crafting SQL.

    Args:
        table_name: The name of the table to describe
    """
    clean_name = table_name.strip()
    if not clean_name:
        raise ValueError("Provide a table name.")
    pragma = f"PRAGMA table_info({clean_name})"
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(pragma).fetchall()
    if not rows:
        return f"No schema information found for table '{clean_name}'."
    lines = ["Columns:"]
    for _, name, col_type, notnull, default_val, pk in rows:
        details = []
        if col_type:
            details.append(col_type)
        if notnull:
            details.append("NOT NULL")
        if pk:
            details.append("PRIMARY KEY")
        if default_val is not None:
            details.append(f"default={default_val}")
        joined = " ".join(details)
        lines.append(f"- {name}: {joined or 'TEXT'}")
    return "\n".join(lines)


@tool
def run_select(sql_statement: str) -> str:
    """Executes a safe SQL SELECT query and returns the rows. Only SELECT statements are permitted.

    Args:
        sql_statement: The SQL SELECT statement to execute
    """
    sql = sql_statement.strip().rstrip(";").strip()
    if not sql.lower().startswith("select"):
        raise ValueError("Only SELECT statements are allowed for this tool.")
    if ";" in sql:
        raise ValueError("Execute one statement at a time.")
    with sqlite3.connect(DB_PATH) as conn:
        cursor = conn.execute(sql)
        headers = [desc[0] for desc in cursor.description or []]
        rows = cursor.fetchall()
    if not headers:
        return "The statement executed without returning rows."
    if not rows:
        return "Query executed successfully but returned no rows."
    column_line = " | ".join(headers)
    separator = "-" * len(column_line)
    rendered_rows = [
        " | ".join("" if value is None else str(value) for value in row)
        for row in rows
    ]
    return f"{column_line}\n{separator}\n" + "\n".join(rendered_rows)


llm = ChatMistralAI(
    model="mistral-medium-latest",
    temperature=0,
    max_retries=1,
)

SYSTEM_PROMPT = """Você é um especialista em análise de dados de vendas da Unipam.

Responda SEMPRE em português brasileiro (PT-BR) de forma clara, concisa e COMPLETA.

IMPORTANTE: Você DEVE usar as ferramentas disponíveis para consultar o banco de dados. NUNCA invente dados.

Ferramentas disponíveis:
- list_tables: Lista as tabelas do banco de dados
- describe_table: Mostra a estrutura de uma tabela
- run_select: Executa uma query SQL SELECT

Processo:
1. Use list_tables para ver as tabelas disponíveis
2. Use describe_table para entender a estrutura
3. Use run_select para consultar os dados necessários
4. SEMPRE faça JOINs para buscar NOMES de pessoas, produtos, clientes etc. NUNCA mostre apenas IDs
5. Forneça uma resposta COMPLETA com todos os detalhes relevantes (nomes, valores, quantidades)

Regras da resposta final:
- Seja direto e conversacional
- SEMPRE inclua nomes de pessoas/produtos/clientes (não apenas IDs)
- Inclua números e valores quando relevante
- Não peça para o usuário solicitar mais informações - forneça tudo de uma vez
- Não mostre detalhes técnicos como IDs ou estrutura de tabelas na resposta final"""

tools = [list_tables, describe_table, run_select]


def format_chat_history(history: List[str]) -> str:
    return "\n".join(history)


def interactive_loop() -> None:
    print("Digite sua pergunta (ou 'exit' para sair).")
    
    agent = create_agent(
        model=llm,
        tools=tools,
        system_prompt=SYSTEM_PROMPT
    )
    
    history: List[str] = []
    while True:
        try:
            user_text = input("\nVoce> ").strip()
        except KeyboardInterrupt:
            print("\nEncerrando sessao.")
            return
        if not user_text:
            continue
        if user_text.lower() in {"exit", "quit"}:
            print("Ate logo.")
            return
        try:
            messages = []
            
            if history:
                for hist_msg in history[-6:]:
                    if hist_msg.startswith("Humano:"):
                        messages.append({"role": "user", "content": hist_msg.replace("Humano: ", "")})
                    elif hist_msg.startswith("IA:"):
                        messages.append({"role": "assistant", "content": hist_msg.replace("IA: ", "")})
            
            messages.append({"role": "user", "content": user_text})
            
            result = agent.invoke({"messages": messages})
        except Exception as exc:  # pragma: no cover - console UX
            print(f"[erro do agente] {exc}")
            import traceback
            traceback.print_exc()
            continue

        output = ""
        if "messages" in result and len(result["messages"]) > 0:
            last_message = result["messages"][-1]
            if hasattr(last_message, "content"):
                output = last_message.content
            elif isinstance(last_message, dict) and "content" in last_message:
                output = last_message["content"]
            
            if hasattr(last_message, "tool_calls") and last_message.tool_calls:
                output = "Processando..."
        
        output = output.strip() if output else "Sem resposta"
        history.append(f"Humano: {user_text}")
        history.append(f"IA: {output}")
        print(f"Agente> {output}")


def main() -> None:
    db_path = DB_PATH
    if not db_path.exists():
        print(
            f"Database '{db_path}' not found. Running create_local_db bootstrap.")
        bootstrap_database(db_path)
    interactive_loop()


if __name__ == "__main__":
    main()
