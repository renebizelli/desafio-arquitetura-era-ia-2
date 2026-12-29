"""Cache de respostas: exato (chave pela pergunta) e semântico (pgvector).

Uma resposta só é reaproveitada dentro do mesmo escopo: a empresa, a versão do índice dela e o dia. Respostas sobre
a situação do próprio colaborador não passam por aqui (ver main.ask).
"""

import hashlib
import re
from datetime import date

import psycopg
from psycopg.types.json import Jsonb

from . import config, db


def current_scope(tenant_id: str, day: date) -> str:
    """A versão sai dos trechos indexados, que são o que a resposta usa. Não há contador para alguém esquecer."""
    with db.connect() as conn:
        version = conn.execute(
            "SELECT md5(COALESCE(string_agg(DISTINCT doc_id || ':' || doc_hash, ',' ORDER BY doc_id || ':' || doc_hash), '')) "
            "FROM chunks WHERE tenant_id = %s", (tenant_id,)).fetchone()[0]
    return f"{tenant_id}|{version}|{day.isoformat()}"


def normalize(question: str) -> str:
    return re.sub(r"\s+", " ", question).strip().lower()


def exact_key(scope: str, question: str) -> str:
    return hashlib.sha256(f"{scope}\n{normalize(question)}".encode()).hexdigest()


def get_exact(scope: str, question: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT response FROM answer_cache WHERE cache_key = %s",
                           (exact_key(scope, question),)).fetchone()
    return row[0] if row else None


def get_semantic(scope: str, embedding: list[float]) -> tuple[dict, float] | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "WHERE scope = %s ORDER BY embedding <=> %s::vector LIMIT 1",
            (db.vector_literal(embedding), scope, db.vector_literal(embedding)),
        ).fetchone()
    if row and row[1] >= config.SEMANTIC_CACHE_THRESHOLD:
        return row[0], float(row[1])
    return None


def put(tenant_id: str, scope: str, question: str, embedding: list[float], response: dict) -> None:
    with db.connect() as conn, conn.transaction():
        conn.execute(
            "INSERT INTO answer_cache (cache_key, tenant_id, question, response) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (cache_key) DO UPDATE SET response = EXCLUDED.response, created_at = NOW()",
            (exact_key(scope, question), tenant_id, question, Jsonb(response)),
        )
        conn.execute(
            "INSERT INTO semantic_cache (tenant_id, scope, question, embedding, response) "
            "VALUES (%s, %s, %s, %s::vector, %s)",
            (tenant_id, scope, question, db.vector_literal(embedding), Jsonb(response)))


def purge(conn: psycopg.Connection, tenant_id: str) -> None:
    """Apaga as respostas da empresa, dentro da transação de quem mudou o índice."""
    conn.execute("DELETE FROM answer_cache WHERE tenant_id = %s", (tenant_id,))
    conn.execute("DELETE FROM semantic_cache WHERE tenant_id = %s", (tenant_id,))
