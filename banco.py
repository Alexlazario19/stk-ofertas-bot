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
            CREATE TABLE IF NOT EXISTS historico_precos_ali (
                produto_id TEXT NOT NULL,
                preco REAL NOT NULL,
                quando INTEGER NOT NULL,
                PRIMARY KEY (produto_id, quando)
            );
            CREATE TABLE IF NOT EXISTS historico_precos_shopee (
                produto_id TEXT NOT NULL,
                preco REAL NOT NULL,
                quando INTEGER NOT NULL,
                PRIMARY KEY (produto_id, quando)
            );
            CREATE TABLE IF NOT EXISTS publicacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quando INTEGER NOT NULL,
                loja TEXT NOT NULL,
                categoria TEXT NOT NULL,
                titulo TEXT NOT NULL,
                produto TEXT NOT NULL,
                preco REAL,
                preco_anterior REAL,
                preco_historico TEXT
            );
            CREATE TABLE IF NOT EXISTS analises (
                chave TEXT PRIMARY KEY,
                quando INTEGER NOT NULL,
                loja TEXT NOT NULL,
                categoria TEXT NOT NULL,
                situacao TEXT NOT NULL
            );
            """
        )

    def ja_visto(self, chave):
        linha = self.con.execute(
            "SELECT situacao, quando FROM vistos WHERE chave=?", (chave,)
        ).fetchone()
        if not linha:
            return False
        situacao, quando = linha
        # Falhas temporárias podem se resolver (sessão/API recuperada ou foto disponível).
        # Evita repetir a tentativa em cada ciclo de 5 minutos.
        intervalo = {"falhou": 6 * 3600, "sem_preco": 6 * 3600,
                     "aguardando_login": 6 * 3600,
                     "sem_foto": 12 * 3600}.get(situacao)
        if intervalo and time.time() - (quando or 0) >= intervalo:
            return False
        return True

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

    def registrar_publicacao(self, loja, categoria, titulo, produto, preco="",
                             preco_anterior="", preco_historico="", agora=None):
        """Registra posts confirmados para medir volume e qualidade por nicho."""
        def numero(valor):
            if not valor:
                return None
            try:
                return float(str(valor).replace("R$", "").replace(".", "").replace(",", ".").strip())
            except ValueError:
                return None

        self.con.execute(
            """INSERT INTO publicacoes
               (quando, loja, categoria, titulo, produto, preco, preco_anterior, preco_historico)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (int(agora or time.time()), loja, categoria, titulo[:250], produto,
             numero(preco), numero(preco_anterior), preco_historico[:120]),
        )
        self.con.commit()

    def relatorio_publicacoes(self, dias=7):
        limite = int(time.time()) - dias * 86400
        return self.con.execute(
            """SELECT loja, categoria, COUNT(*), MAX(quando)
               FROM publicacoes WHERE quando >= ?
               GROUP BY loja, categoria ORDER BY COUNT(*) DESC, loja, categoria""",
            (limite,),
        ).fetchall()

    def registrar_analise(self, chave, loja, categoria, situacao, agora=None):
        self.con.execute(
            "INSERT OR IGNORE INTO analises VALUES (?,?,?,?,?)",
            (chave, int(agora or time.time()), loja, categoria, situacao),
        )
        self.con.commit()

    def resumo_analises(self, dias=7):
        limite = int(time.time()) - dias * 86400
        return self.con.execute(
            """SELECT loja, categoria, situacao, COUNT(*) FROM analises WHERE quando >= ?
               GROUP BY loja, categoria, situacao ORDER BY COUNT(*) DESC, loja, categoria""", (limite,)
        ).fetchall()

    def registrar_preco_ali(self, produto_id, preco, agora=None):
        """Compara com amostras anteriores; desconto do anúncio sozinho não basta."""
        produto_id = str(produto_id or "").strip()
        try:
            preco = float(preco)
        except (TypeError, ValueError):
            return None
        if not produto_id or preco <= 0:
            return None
        agora = int(agora or time.time())
        limite = agora - 30 * 86400
        anteriores = self.con.execute(
            "SELECT preco, quando FROM historico_precos_ali "
            "WHERE produto_id=? AND quando>=? ORDER BY quando",
            (produto_id, limite),
        ).fetchall()
        analise = None
        if len(anteriores) >= 2 and anteriores[-1][1] - anteriores[0][1] >= 1 * 3600:
            precos = [linha[0] for linha in anteriores]
            media, menor = sum(precos) / len(precos), min(precos)
            caiu_media = preco <= media * 0.90
            novo_menor = preco <= menor * 0.95
            if caiu_media or novo_menor:
                referencia = media if caiu_media else menor
                pct = round((1 - preco / referencia) * 100)
                descricao = ("abaixo da média recente" if caiu_media
                             else "abaixo do menor preço observado")
                analise = {"bom": True, "desconto": pct, "descricao": descricao}
            else:
                analise = {"bom": False}
        ultima = anteriores[-1][1] if anteriores else 0
        if agora - ultima >= 1 * 3600:
            self.con.execute("INSERT OR IGNORE INTO historico_precos_ali VALUES (?,?,?)",
                             (produto_id, preco, agora))
        self.con.execute("DELETE FROM historico_precos_ali WHERE quando<?", (agora - 90 * 86400,))
        self.con.commit()
        return analise

    def registrar_preco_shopee(self, produto_id, preco, minimo_desconto=7, agora=None):
        """Só confirma desconto quando o preço cai frente a amostras guardadas."""
        produto_id = str(produto_id or "").strip()
        try:
            preco = float(preco)
        except (TypeError, ValueError):
            return None
        if not produto_id or preco <= 0:
            return None
        agora = int(agora or time.time())
        limite = agora - 30 * 86400
        anteriores = self.con.execute(
            "SELECT preco, quando FROM historico_precos_shopee "
            "WHERE produto_id=? AND quando>=? ORDER BY quando",
            (produto_id, limite),
        ).fetchall()
        analise = None
        if anteriores and agora - anteriores[0][1] >= 3600:
            precos = [linha[0] for linha in anteriores]
            media, menor = sum(precos) / len(precos), min(precos)
            fator = 1 - max(1, minimo_desconto) / 100
            caiu_media = preco <= media * fator
            novo_menor = preco <= menor * fator
            if caiu_media or novo_menor:
                referencia = media if caiu_media else menor
                pct = round((1 - preco / referencia) * 100)
                descricao = ("abaixo da média recente" if caiu_media
                             else "abaixo do menor preço observado")
                analise = {"bom": True, "desconto": pct, "descricao": descricao}
            else:
                analise = {"bom": False}
        ultima = anteriores[-1][1] if anteriores else 0
        if agora - ultima >= 3600:
            self.con.execute(
                "INSERT OR IGNORE INTO historico_precos_shopee VALUES (?,?,?)",
                (produto_id, preco, agora),
            )
        self.con.execute(
            "DELETE FROM historico_precos_shopee WHERE quando<?",
            (agora - 90 * 86400,),
        )
        self.con.commit()
        return analise

    def limpar_antigos(self, dias=1):
        """Mantém a deduplicação por 24h; histórico de preços é preservado por 90 dias."""
        self.con.execute("DELETE FROM vistos WHERE quando<?", (int(time.time()) - dias * 86400,))
        self.con.execute("DELETE FROM cupons WHERE quando<?", (int(time.time()) - 3 * 86400,))
        self.con.execute("DELETE FROM historico_precos_ali WHERE quando<?", (int(time.time()) - 90 * 86400,))
        self.con.execute("DELETE FROM historico_precos_shopee WHERE quando<?", (int(time.time()) - 90 * 86400,))
        self.con.commit()
