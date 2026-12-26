import re
from dataclasses import dataclass
from typing import Optional

import pyodbc


@dataclass
class DatabaseConfig:
    server: str = "localhost"
    port: int = 1433
    database: str = "forYuuri"
    username: str = ""
    password: str = ""
    driver: str = "ODBC Driver 17 for SQL Server"
    trust_server_certificate: bool = True

    def connection_string(self) -> str:
        trust_cert = "yes" if self.trust_server_certificate else "no"
        return (
            f"DRIVER={{{self.driver}}};"
            f"SERVER={self.server},{self.port};"
            f"DATABASE={self.database};"
            f"UID={self.username};"
            f"PWD={self.password};"
            f"TrustServerCertificate={trust_cert};"
        )


_default_database_config = DatabaseConfig()


def configure_database(config: DatabaseConfig):
    global _default_database_config
    _default_database_config = config


class SqlOps:
    def __init__(self, config: Optional[DatabaseConfig] = None):
        self.config = config or _default_database_config
        self.conn: Optional[pyodbc.Connection] = None

    def connect(self):
        self.conn = pyodbc.connect(self.config.connection_string())
        return self

    def close(self):
        if self.conn:
            self.conn.close()
            self.conn = None

    def __enter__(self):
        return self.connect()

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    @staticmethod
    def is_valid(value: str) -> bool:
        return bool(re.fullmatch(r"[a-zA-Z0-9._]+", value or ""))

    def _ensure_connected(self):
        if not self.conn:
            raise RuntimeError("Database is not connected. Call connect() first.")

    def _execute(self, sql: str, *params):
        self._ensure_connected()
        with self.conn.cursor() as cursor:
            cursor.execute(sql, params)
            self.conn.commit()

    def _fetchone(self, sql: str, *params):
        self._ensure_connected()
        with self.conn.cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchone()

    def _fetchall(self, sql: str, *params):
        self._ensure_connected()
        with self.conn.cursor() as cursor:
            cursor.execute(sql, params)
            return cursor.fetchall()

    def _table_exists(self, table_name: str) -> bool:
        row = self._fetchone(
            "SELECT 1 FROM sys.tables WHERE name = ?",
            table_name,
        )
        return row is not None

    def create_tables(self):
        if not self.check_vtb_table():
            self.create_vtb()
        if not self.check_osu_table():
            self.create_osu()
        if not self.check_server_table():
            self.create_server()

    # Vtb
    def check_vtb_table(self) -> bool:
        return self._table_exists("vtbTable")

    def create_vtb(self):
        self._execute(
            """
            CREATE TABLE vtbTable(
                uid INT,
                islive BIT,
                groupid BIGINT
            )
            """
        )
        self._execute(
            "INSERT INTO vtbTable(uid, islive, groupid) VALUES(?, ?, ?)",
            1396456,
            0,
            963712049,
        )

    def add_vtb(self, uid: str, groupid: str) -> bool:
        try:
            self._execute(
                "INSERT INTO vtbTable(uid, islive, groupid) VALUES(?, ?, ?)",
                int(uid),
                0,
                int(groupid),
            )
            return True
        except Exception:
            return False

    def del_vtb(self, uid: str, groupid: str) -> bool:
        try:
            self._execute(
                "DELETE FROM vtbTable WHERE uid = ? AND groupid = ?",
                int(uid),
                int(groupid),
            )
            return True
        except Exception:
            return False

    def list_vtb(self):
        try:
            rows = self._fetchall("SELECT uid, groupid FROM vtbTable")
            return [(int(row.uid), int(row.groupid)) for row in rows]
        except Exception:
            return None

    def is_live(self, uid: str) -> bool:
        try:
            row = self._fetchone(
                "SELECT 1 FROM vtbTable WHERE uid = ? AND islive = 1",
                int(uid),
            )
            return row is not None
        except Exception:
            return False

    def set_live(self, uid: str, new_live: int):
        try:
            self._execute(
                "UPDATE vtbTable SET islive = ? WHERE uid = ?",
                1 if new_live else 0,
                int(uid),
            )
        except Exception:
            pass

    # Osu
    def check_osu_table(self) -> bool:
        return self._table_exists("osuTable")

    def create_osu(self):
        self._execute(
            """
            CREATE TABLE osuTable(
                id VARCHAR(32) PRIMARY KEY,
                qq VARCHAR(32)
            )
            """
        )

    def add_osu(self, player_id: str, qq: str) -> bool:
        try:
            if not self.is_valid(player_id):
                return False

            self._execute(
                "INSERT INTO osuTable(id, qq) VALUES(?, ?)",
                player_id,
                qq,
            )
            return True
        except Exception:
            return False

    def del_osu(self, player_id: str) -> bool:
        try:
            self._execute(
                "DELETE FROM osuTable WHERE id = ?",
                player_id,
            )
            return True
        except Exception:
            return False

    def is_player_exist(self, player_id: str) -> bool:
        try:
            row = self._fetchone(
                "SELECT 1 FROM osuTable WHERE id = ?",
                player_id,
            )
            return row is not None
        except Exception:
            return False

    def find_player_by_qq(self, qq: str) -> str:
        try:
            row = self._fetchone(
                "SELECT id FROM osuTable WHERE qq = ?",
                qq,
            )
            return row.id if row else "null"
        except Exception:
            return "null"

    # Server
    def check_server_table(self) -> bool:
        return self._table_exists("serverTable")

    def create_server(self):
        self._execute(
            """
            CREATE TABLE serverTable(
                name VARCHAR(32) PRIMARY KEY,
                ip VARCHAR(400),
                rcon_port VARCHAR(32)
            )
            """
        )
        self._execute(
            "INSERT INTO serverTable(name, ip, rcon_port) VALUES(?, ?, ?)",
            "GSE",
            "ftbi.nowamuse.com:25701",
            "",
        )

    def add_server(self, name: str, ip: str) -> bool:
        try:
            self._execute(
                "INSERT INTO serverTable(name, ip, rcon_port) VALUES(?, ?, ?)",
                name,
                ip,
                "",
            )
            return True
        except Exception:
            return False

    def del_server(self, name: str) -> bool:
        try:
            self._execute(
                "DELETE FROM serverTable WHERE name = ?",
                name,
            )
            return True
        except Exception:
            return False

    def upd_server(self, name: str, modify: str) -> bool:
        try:
            if ":" in modify:
                self._execute(
                    "UPDATE serverTable SET ip = ? WHERE name = ?",
                    modify,
                    name,
                )
            else:
                self._execute(
                    "UPDATE serverTable SET name = ? WHERE name = ?",
                    modify,
                    name,
                )
            return True
        except Exception:
            return False

    def set_rcon_port(self, name: str, port: str) -> bool:
        try:
            port_value = None if port == "null" else port
            self._execute(
                "UPDATE serverTable SET rcon_port = ? WHERE name = ?",
                port_value,
                name,
            )
            return True
        except Exception:
            return False

    def list_server(self):
        try:
            rows = self._fetchall("SELECT name FROM serverTable")
            return [row.name for row in rows]
        except Exception:
            return None

    def get_ip(self, name: str) -> str:
        try:
            if not self.is_valid(name):
                return "null"

            row = self._fetchone(
                "SELECT ip FROM serverTable WHERE name = ?",
                name,
            )
            return row.ip if row else "null"
        except Exception:
            return "null"

    def get_rcon_port(self, name: str) -> str:
        try:
            if not self.is_valid(name):
                return "null"

            row = self._fetchone(
                "SELECT rcon_port FROM serverTable WHERE name = ?",
                name,
            )
            if not row or row.rcon_port is None:
                return "null"
            return row.rcon_port
        except Exception:
            return "null"

    # MC 查询身份：只允许管理员显式初始化，不修改旧表。
    def create_mc_bindings(self):
        self._execute("""
            IF OBJECT_ID(N'dbo.yuuriMcBinding', N'U') IS NULL
            CREATE TABLE dbo.yuuriMcBinding (
                server_name VARCHAR(32) NOT NULL,
                qq VARCHAR(20) NOT NULL,
                player VARCHAR(16) COLLATE Latin1_General_100_CI_AS NOT NULL,
                PRIMARY KEY (server_name, qq),
                UNIQUE (server_name, player)
            )
        """)

    def mc_bindings(self, qq):
        if not self._table_exists("yuuriMcBinding"):
            return {}
        rows = self._fetchall(
            "SELECT server_name, player FROM dbo.yuuriMcBinding WHERE qq = ? ORDER BY server_name", qq
        )
        return {row.server_name: row.player for row in rows}

    def add_mc_binding(self, server, qq, player):
        try:
            self._execute(
                "INSERT INTO dbo.yuuriMcBinding (server_name, qq, player) VALUES (?, ?, ?)",
                server, qq, player,
            )
        except pyodbc.IntegrityError:
            return False
        return True

    def remove_mc_binding(self, server, qq, player):
        row = self._fetchone(
            "DELETE FROM dbo.yuuriMcBinding OUTPUT DELETED.player "
            "WHERE server_name = ? AND qq = ? AND player = ?", server, qq, player,
        )
        self.conn.commit()
        return row is not None
