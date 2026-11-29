"""Guarda o que já foi visto/postado, para não repetir ofertas."""
import sqlite3
import time

import config


class Banco:
    def __init__(self, caminho=config.BANCO):
        self.con = sqlite3.connect(str(caminho))
        self.con.executescript(
            """
            CREATE TABLE IF NOT EXISTS vistos (
                chave TEXT PRIMARY KEY,
                situacao TEXT,
                quando INTEGER
            );
            CREATE TABLE IF NOT EXISTS avisos (
                tipo TEXT PRIMARY KEY,
                quando INTEGER
            );
            """
        )

    def ja_visto(self, chave):
        return self.con.execute("SELECT 1 FROM vistos WHERE chave=?", (chave,)).fetchone() is not None

    def produto_recente(self, chave, dias=3):
        """O mesmo produto pode voltar em outra oferta; só repete depois de X dias."""
        limite = int(time.time()) - dias * 86400
        return (
            self.con.execute(
                "SELECT 1 FROM vistos WHERE chave=? AND situacao='postado' AND quando>?",
                (chave, limite),
            ).fetchone()
            is not None
        )

    def marcar(self, chave, situacao):
        self.con.execute(
            "INSERT OR REPLACE INTO vistos VALUES (?,?,?)", (chave, situacao, int(time.time()))
        )
        self.con.commit()

    def pode_avisar(self, tipo, horas=6):
        """Evita mandar o mesmo alerta de erro várias vezes seguidas."""
        linha = self.con.execute("SELECT quando FROM avisos WHERE tipo=?", (tipo,)).fetchone()
        if linha and time.time() - linha[0] < horas * 3600:
            return False
        self.con.execute("INSERT OR REPLACE INTO avisos VALUES (?,?)", (tipo, int(time.time())))
        self.con.commit()
        return True

    def limpar_antigos(self, dias=30):
        self.con.execute("DELETE FROM vistos WHERE quando<?", (int(time.time()) - dias * 86400,))
        self.con.commit()
