from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Iterable, Sequence, Tuple

DEFAULT_DB = Path("local_sales.db")
DB_PATH_ENV = "LOCAL_DB_PATH"
TABLE_NAMES = {"Product", "Client", "Employee", "Sales"}


def get_connection(db_path: Path) -> sqlite3.Connection:
    return sqlite3.connect(db_path)


def _existing_tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    return {name for (name,) in rows}


def initialize_schema(conn: sqlite3.Connection) -> bool:
    missing_before = TABLE_NAMES - _existing_tables(conn)
    conn.executescript(
        """
        PRAGMA foreign_keys = ON;

        CREATE TABLE IF NOT EXISTS Product (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            sku TEXT NOT NULL UNIQUE,
            price REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS Client (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            city TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS Employee (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            role TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE
        );

        CREATE TABLE IF NOT EXISTS Sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_date TEXT NOT NULL,
            product_id INTEGER NOT NULL REFERENCES Product(id),
            client_id INTEGER NOT NULL REFERENCES Client(id),
            employee_id INTEGER NOT NULL REFERENCES Employee(id),
            quantity INTEGER NOT NULL,
            total REAL NOT NULL
        );
        """
    )
    conn.commit()
    return bool(missing_before)


def _table_has_rows(conn: sqlite3.Connection, table_name: str) -> bool:
    (count,) = conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()
    return count > 0


def populate_mock_data(conn: sqlite3.Connection) -> bool:
    products: Sequence[Tuple[str, str, float]] = [
        ("Notebook Vision 14", "NBV-14", 1599.00),
        ("Ultrabook Criativo 13", "ULC-13", 2099.00),
        ("Monitor Panorâmico 34", "MNP-34", 1299.00),
        ("Teclado Mecânico Pro", "TMP-01", 349.00),
        ("Mouse Ergonômico Wave", "MEW-02", 189.00),
        ("Headset Studio X", "HSX-03", 649.00),
    ]
    clients: Sequence[Tuple[str, str, str]] = [
        ("Loja Horizonte", "contato@horizonte.com.br", "São Paulo"),
        ("Distribuidora Atlântica", "vendas@atlantica.com.br", "Rio de Janeiro"),
        ("Agência Aurora", "oi@agenciaaurora.com.br", "Curitiba"),
        ("Start Finity", "time@startfinity.com.br", "Recife"),
        (
            "Cooperativa Bons Ventos",
            "relacionamento@bonsventos.com.br",
            "Porto Alegre",
        ),
    ]
    employees: Sequence[Tuple[str, str, str]] = [
        ("Marina Costa", "Vendedor", "marina.costa@unipam.edu.br"),
        ("Rafael Araujo", "Vendedor", "rafael.araujo@unipam.edu.br"),
        ("Luana Pires", "Gerente", "luana.pires@unipam.edu.br"),
        ("Diego Rocha", "Vendedor", "diego.rocha@unipam.edu.br"),
    ]

    inserted = False
    if not _table_has_rows(conn, "Product"):
        conn.executemany(
            "INSERT INTO Product (name, sku, price) VALUES (?, ?, ?)",
            products,
        )
        inserted = True
    if not _table_has_rows(conn, "Client"):
        conn.executemany(
            "INSERT INTO Client (name, email, city) VALUES (?, ?, ?)",
            clients,
        )
        inserted = True
    if not _table_has_rows(conn, "Employee"):
        conn.executemany(
            "INSERT INTO Employee (name, role, email) VALUES (?, ?, ?)",
            employees,
        )
        inserted = True

    product_ids = dict(conn.execute("SELECT sku, id FROM Product"))
    client_ids = dict(conn.execute("SELECT email, id FROM Client"))
    employee_ids = dict(conn.execute("SELECT email, id FROM Employee"))

    sales_rows: Sequence[Tuple[str, int, int, int, int, float]] = [
        (
            "2025-11-03",
            product_ids["NBV-14"],
            client_ids["contato@horizonte.com.br"],
            employee_ids["marina.costa@unipam.edu.br"],
            4,
            4 * 1599.00,
        ),
        (
            "2025-11-06",
            product_ids["ULC-13"],
            client_ids["vendas@atlantica.com.br"],
            employee_ids["rafael.araujo@unipam.edu.br"],
            5,
            5 * 2099.00,
        ),
        (
            "2025-11-09",
            product_ids["MNP-34"],
            client_ids["oi@agenciaaurora.com.br"],
            employee_ids["luana.pires@unipam.edu.br"],
            6,
            6 * 1299.00,
        ),
        (
            "2025-11-12",
            product_ids["TMP-01"],
            client_ids["relacionamento@bonsventos.com.br"],
            employee_ids["diego.rocha@unipam.edu.br"],
            18,
            18 * 349.00,
        ),
        (
            "2025-11-15",
            product_ids["MEW-02"],
            client_ids["time@startfinity.com.br"],
            employee_ids["rafael.araujo@unipam.edu.br"],
            30,
            30 * 189.00,
        ),
        (
            "2025-11-18",
            product_ids["HSX-03"],
            client_ids["vendas@atlantica.com.br"],
            employee_ids["marina.costa@unipam.edu.br"],
            9,
            9 * 649.00,
        ),
        (
            "2025-11-22",
            product_ids["NBV-14"],
            client_ids["relacionamento@bonsventos.com.br"],
            employee_ids["diego.rocha@unipam.edu.br"],
            7,
            7 * 1599.00,
        ),
        (
            "2025-11-27",
            product_ids["ULC-13"],
            client_ids["contato@horizonte.com.br"],
            employee_ids["marina.costa@unipam.edu.br"],
            3,
            3 * 2099.00,
        ),
    ]
    if not _table_has_rows(conn, "Sales"):
        conn.executemany(
            """
            INSERT INTO Sales
                (sale_date, product_id, client_id, employee_id, quantity, total)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            sales_rows,
        )
        inserted = True

    conn.commit()
    return inserted


def bootstrap_database(db_path: Path) -> None:
    with get_connection(db_path) as conn:
        created_tables = initialize_schema(conn)
        inserted_rows = populate_mock_data(conn)
    if created_tables:
        print("Foram criadas as tabelas que estavam ausentes.")
    else:
        print("O esquema já estava inicializado.")
    if inserted_rows:
        print("Registros de exemplo inseridos nas tabelas vazias.")
    else:
        print("Dados existentes detectados. Nenhuma inserção necessária.")


def _load_dotenv() -> None:
    env_file = Path(".env")
    if not env_file.exists():
        return
    for raw_line in env_file.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("'\""))


def _resolve_db_path() -> Path:
    _load_dotenv()
    env_value = os.getenv(DB_PATH_ENV)
    if env_value:
        return Path(env_value).expanduser().resolve()
    return DEFAULT_DB.resolve()


def main() -> None:
    db_path = _resolve_db_path()
    bootstrap_database(db_path)


if __name__ == "__main__":
    main()
