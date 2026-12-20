import hashlib
import hmac
import secrets
import sqlite3


class AuthService:
    ITERATIONS = 310_000

    def __init__(self, database_path):
        self.database_path = database_path
        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT NOT NULL UNIQUE,
                    password TEXT NOT NULL,
                    user_type INTEGER NOT NULL CHECK (user_type IN (1, 2))
                )
                """
            )

    @staticmethod
    def _hash_password(password, salt=None):
        salt = salt or secrets.token_hex(16)
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            AuthService.ITERATIONS,
        ).hex()
        return f"pbkdf2_sha256${AuthService.ITERATIONS}${salt}${digest}"

    @staticmethod
    def _password_matches(password, stored_password):
        try:
            algorithm, iterations, salt, expected_digest = stored_password.split("$", 3)
            if algorithm != "pbkdf2_sha256":
                return False
            actual_digest = hashlib.pbkdf2_hmac(
                "sha256",
                password.encode("utf-8"),
                salt.encode("utf-8"),
                int(iterations),
            ).hex()
            return hmac.compare_digest(actual_digest, expected_digest)
        except (ValueError, TypeError):
            return False

    def count_users(self):
        with sqlite3.connect(self.database_path) as connection:
            return int(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0])

    def authenticate(self, username, password):
        with sqlite3.connect(self.database_path) as connection:
            row = connection.execute(
                "SELECT id, username, password, user_type FROM users WHERE username = ?",
                (username.strip(),),
            ).fetchone()
        if not row or not self._password_matches(password, row[2]):
            return None
        return {"id": int(row[0]), "username": row[1], "user_type": int(row[3])}

    def create_user(self, username, password, user_type):
        username = username.strip()
        if len(username) < 3:
            raise ValueError("O usuário precisa ter pelo menos 3 caracteres.")
        if len(password) < 8:
            raise ValueError("A senha precisa ter pelo menos 8 caracteres.")
        if user_type not in (1, 2):
            raise ValueError("A prioridade deve ser 1 ou 2.")
        try:
            with sqlite3.connect(self.database_path) as connection:
                cursor = connection.execute(
                    "INSERT INTO users (username, password, user_type) VALUES (?, ?, ?)",
                    (username, self._hash_password(password), user_type),
                )
                user_id = cursor.lastrowid
        except sqlite3.IntegrityError as error:
            raise ValueError("Esse nome de usuário já está cadastrado.") from error
        return {"id": int(user_id), "username": username, "user_type": user_type}

    def list_users(self):
        with sqlite3.connect(self.database_path) as connection:
            rows = connection.execute(
                "SELECT id, username, user_type FROM users ORDER BY username COLLATE NOCASE"
            ).fetchall()
        return [
            {"id": int(user_id), "username": username, "user_type": int(user_type)}
            for user_id, username, user_type in rows
        ]
