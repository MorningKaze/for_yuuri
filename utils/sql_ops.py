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

    # 仅管理员显式初始化。建表与一次性导入共享 pyodbc 默认事务。
    def mc_accounts_ready(self):
        return self._fetchone("SELECT OBJECT_ID(N'dbo.yuuriMcAccount', N'U')")[0] is not None

    def create_mc_bindings(self):
        if self.mc_accounts_ready():
            return "全局绑定表已就绪，不重复导入旧绑定。"
        migrated = skipped = 0
        with self.conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE dbo.yuuriMcAccount (
                    qq VARCHAR(20) NOT NULL PRIMARY KEY,
                    player VARCHAR(16) COLLATE Latin1_General_100_CI_AS NOT NULL UNIQUE
                )
            """)
            if self._fetchone("SELECT OBJECT_ID(N'dbo.yuuriMcBinding', N'U')")[0] is not None:
                # 同一对跨服重复只计一次；任一方向有冲突都不自动选取。
                cursor.execute("""
                    WITH pairs AS (
                        SELECT DISTINCT qq, player FROM dbo.yuuriMcBinding
                    )
                    SELECT qq, player, COUNT(*) OVER (PARTITION BY qq),
                           COUNT(*) OVER (PARTITION BY player)
                    FROM pairs
                """)
                for qq, player, names, owners in cursor.fetchall():
                    if names != 1 or owners != 1:
                        skipped += 1
                        continue
                    cursor.execute(
                        "INSERT INTO dbo.yuuriMcAccount (qq, player) VALUES (?, ?)", qq, player
                    )
                    migrated += 1
        self.conn.commit()
        return f"全局绑定表已就绪。迁移 {migrated} 对，跳过冲突 {skipped} 对。旧表保留。"

    def mc_player(self, qq):
        row = self._fetchone("SELECT player FROM dbo.yuuriMcAccount WHERE qq = ?", qq)
        return row.player if row else None

    def add_mc_binding(self, qq, player):
        try:
            self._execute(
                "INSERT INTO dbo.yuuriMcAccount (qq, player) VALUES (?, ?)", qq, player
            )
        except pyodbc.IntegrityError:
            return False
        return True

    def remove_mc_binding(self, qq, player):
        row = self._fetchone(
            "DELETE FROM dbo.yuuriMcAccount OUTPUT DELETED.player WHERE qq = ? AND player = ?",
            qq, player,
        )
        self.conn.commit()
        return row is not None

    # 模拟申请和最终决策保存在同一行，过期由数据库 UTC 时间判定。
    def init_approvals(self):
        self._execute("""
            IF OBJECT_ID(N'dbo.yuuriApproval', N'U') IS NULL
            CREATE TABLE dbo.yuuriApproval (
                ticket CHAR(12) NOT NULL PRIMARY KEY,
                bot VARCHAR(32) NOT NULL,
                group_id VARCHAR(32) NOT NULL,
                requester VARCHAR(32) NOT NULL,
                source_id VARCHAR(64) NOT NULL,
                player VARCHAR(16) NOT NULL,
                item NVARCHAR(64) NOT NULL,
                quantity INT NOT NULL CHECK (quantity BETWEEN 1 AND 64),
                created DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
                outcome VARCHAR(12) NULL CHECK (outcome IN ('simulated','rejected')),
                reviewer VARCHAR(32) NULL,
                reviewed DATETIME2 NULL,
                UNIQUE (bot, group_id, source_id, requester)
            )
        """)

    def approvals_ready(self):
        return self._fetchone("SELECT OBJECT_ID(N'dbo.yuuriApproval', N'U')")[0] is not None

    def submit_approval(self, ticket, bot, group, requester, source, player, item, quantity):
        try:
            self._execute("""
                INSERT INTO dbo.yuuriApproval
                (ticket, bot, group_id, requester, source_id, player, item, quantity)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, ticket, bot, group, requester, source, player, item, quantity)
        except pyodbc.IntegrityError:
            return False
        return True

    def approval(self, bot, group, ticket):
        return self._fetchone("""
            SELECT ticket, requester, player, item, quantity,
                   CASE WHEN outcome IS NOT NULL THEN outcome
                        WHEN DATEADD(MINUTE, 5, created) <= SYSUTCDATETIME() THEN 'expired'
                        ELSE 'pending' END AS current_state
            FROM dbo.yuuriApproval
            WHERE bot = ? AND group_id = ? AND ticket = ?
        """, bot, group, ticket)

    def decide_approval(self, bot, group, ticket, reviewer, outcome):
        row = self._fetchone("""
            UPDATE dbo.yuuriApproval
            SET outcome = ?, reviewer = ?, reviewed = SYSUTCDATETIME()
            OUTPUT INSERTED.ticket
            WHERE bot = ? AND group_id = ? AND ticket = ?
              AND outcome IS NULL AND DATEADD(MINUTE, 5, created) > SYSUTCDATETIME()
        """, outcome, reviewer, bot, group, ticket)
        self.conn.commit()
        return row is not None

    # 实单不复用模拟表，避免旧单在启用 RCON 后被执行。
    def init_delivery(self):
        self._execute("""
            IF OBJECT_ID(N'dbo.yuuriDelivery', N'U') IS NULL
            CREATE TABLE dbo.yuuriDelivery (
                ticket CHAR(13) PRIMARY KEY,
                bot VARCHAR(32) NOT NULL, group_id VARCHAR(32) NOT NULL,
                requester VARCHAR(32) NOT NULL, source_id VARCHAR(64) NOT NULL,
                player VARCHAR(16) NOT NULL, player_uuid CHAR(36) NOT NULL,
                server_name VARCHAR(32) NOT NULL, port INT NOT NULL,
                item_id VARCHAR(96) NOT NULL,
                quantity INT NOT NULL CHECK (quantity BETWEEN 1 AND 64),
                created DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
                state VARCHAR(16) NOT NULL DEFAULT 'pending',
                reviewer VARCHAR(32), reviewed DATETIME2, finished DATETIME2,
                UNIQUE(bot, group_id, requester, source_id)
            )
        """)

    def create_delivery(self, ticket, bot, group, sender, source, player, uuid, server, port, item, qty):
        try:
            self._execute("""
                INSERT INTO dbo.yuuriDelivery
                (ticket,bot,group_id,requester,source_id,player,player_uuid,server_name,port,item_id,quantity)
                VALUES (?,?,?,?,?,?,?,?,?,?,?)
            """, ticket, bot, group, sender, source, player, uuid, server, port, item, qty)
        except pyodbc.IntegrityError:
            return False
        return True

    def delivery(self, ticket, bot, group):
        return self._fetchone("""
            SELECT *, CASE WHEN state='pending' AND DATEADD(MINUTE,5,created)<=SYSUTCDATETIME()
                THEN 'expired' ELSE state END AS status_name
            FROM dbo.yuuriDelivery WHERE ticket=? AND bot=? AND group_id=?
        """, ticket, bot, group)

    def claim_delivery(self, row, reviewer, state):
        claimed = self._fetchone("""
            UPDATE dbo.yuuriDelivery SET state=?, reviewer=?, reviewed=SYSUTCDATETIME()
            OUTPUT INSERTED.ticket
            WHERE ticket=? AND bot=? AND group_id=? AND state='pending'
              AND DATEADD(MINUTE,5,created)>SYSUTCDATETIME()
              AND player=? AND player_uuid=? AND item_id=? AND quantity=?
              AND server_name=? AND port=? AND requester=?
        """, state, reviewer, row.ticket, row.bot, row.group_id, row.player, row.player_uuid,
            row.item_id, row.quantity, row.server_name, row.port, row.requester)
        self.conn.commit()
        return bool(claimed)

    def finish_delivery(self, ticket, state):
        self._execute("""
            UPDATE dbo.yuuriDelivery SET state=?, finished=SYSUTCDATETIME()
            WHERE ticket=? AND state='running'
        """, state, ticket)
