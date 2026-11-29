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
            CREATE TABLE IF NOT EXISTS cupons (
                codigo TEXT,
                canal TEXT,
                valor TEXT,
                minimo TEXT,
                quando INTEGER,
                PRIMARY KEY (codigo, canal)
            );
            CREATE TABLE IF NOT EXISTS estado (
                chave TEXT PRIMARY KEY,
                valor TEXT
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

    # --- cupons -----------------------------------------------------------
    def guardar_cupom(self, cupom, canal, loja="AliExpress"):
        # AliExpress fica sem prefixo (compatível com o que já estava salvo)
        codigo = cupom.codigo if loja == "AliExpress" else f"{loja}:{cupom.codigo}"
        antigo = self.con.execute(
            "SELECT valor, minimo FROM cupons WHERE codigo=? AND canal=?", (codigo, canal)
        ).fetchone()
        valor = cupom.valor or (antigo[0] if antigo else "")
        minimo = cupom.minimo or (antigo[1] if antigo else "")
        self.con.execute("INSERT OR REPLACE INTO cupons VALUES (?,?,?,?,?)",
                         (codigo, canal, valor, minimo, int(time.time())))
        self.con.commit()

    def cupons_validos(self, horas=24, min_canais=2, loja="AliExpress"):
        """Códigos da loja vistos em pelo menos `min_canais` canais nas últimas `horas`.
        Devolve [(codigo, valor, minimo)] do mais visto para o menos visto."""
        limite = int(time.time()) - horas * 3600
        filtro = "codigo NOT LIKE '%:%'" if loja == "AliExpress" else "codigo LIKE ?"
        params = (limite,) if loja == "AliExpress" else (limite, f"{loja}:%")
        linhas = self.con.execute(
            f"""SELECT codigo, MAX(valor), MAX(minimo), COUNT(DISTINCT canal) AS n
                FROM cupons WHERE quando > ? AND {filtro} GROUP BY codigo HAVING n >= ?
                ORDER BY n DESC, codigo""", (*params, min_canais)).fetchall()
        return [(c.split(":", 1)[-1], v, m) for c, v, m, _ in linhas]

    def ler_estado(self, chave, padrao=""):
        linha = self.con.execute("SELECT valor FROM estado WHERE chave=?", (chave,)).fetchone()
        return linha[0] if linha else padrao

    def gravar_estado(self, chave, valor):
        self.con.execute("INSERT OR REPLACE INTO estado VALUES (?,?)", (chave, str(valor)))
        self.con.commit()

    def limpar_antigos(self, dias=30):
        self.con.execute("DELETE FROM vistos WHERE quando<?", (int(time.time()) - dias * 86400,))
        self.con.execute("DELETE FROM cupons WHERE quando<?", (int(time.time()) - 3 * 86400,))
        self.con.commit()
