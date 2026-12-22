import csv
import tempfile
import unittest
from pathlib import Path

from openpesados.qualidade import avaliar, piloto, relatorio, separar
from scripts.qualidade.comparar import metricas


def ficha(**campos):
    return {
        "dia": "2026-12-22",
        "fonte": "trucadao",
        "codigo": "1",
        "modelo": "VOLVO/FH 540",
        "tipo_ano": "modelo",
        "ano_informado": "2021",
        "tipo_veiculo": "Cavalo mecânico",
        "carroceria": "",
        "tracao": "6x4",
        "km": "310000",
        "valor_exibido_brl": "425000.0",
        "uf": "PR",
        "criterio_uf": "",
        "situacao_uso": "sem_evidencia",
        "status": "exploratorio",
        "dia_leitura": "2026-12-22",
        "retrospectiva": "0",
        "url": "https://example.org/veiculo",
        **campos,
    }


class Qualidade(unittest.TestCase):
    def test_nao_premia_fonte_preco_baixo_ou_uso_inferido(self):
        base = avaliar(ficha())
        self.assertEqual((base.nota, base.decisao), (100, "comparavel"))
        self.assertEqual(
            base,
            avaliar(
                ficha(
                    fonte="vamos",
                    valor_exibido_brl=120000,
                    situacao_uso="indicio",
                    status="candidato",
                )
            ),
        )

    def test_descricao_ausente_nao_e_bloqueio(self):
        sem = avaliar(ficha(situacao_uso="sem_descricao"))
        self.assertEqual((sem.nota, sem.decisao), (90, "comparavel"))
        for uso in ("restrita", "sem_adaptador", "erro", "pendente", "indisponivel"):
            res = avaliar(ficha(situacao_uso=uso))
            self.assertEqual((res.nota, res.decisao), (None, "sem_avaliacao"))

    def test_sem_informacao_do_futuro(self):
        self.assertIsNone(avaliar(ficha(dia_leitura="2026-12-23")).nota)
        self.assertIsNone(avaliar(ficha(retrospectiva=1)).nota)

    def test_entrada_ou_lote_nao_conta_como_preco(self):
        for status in ("entrada_ou_parcelas", "lote", "preco_divergente"):
            res = avaliar(ficha(status=status))
            self.assertEqual(
                (res.nota, res.decisao, res.faltas), (80, "revisar", ("preco",))
            )

    def test_alerta_prevalece_mesmo_com_ficha_completa(self):
        res = avaliar(ficha(status="possivel_duplicata"))
        self.assertEqual((res.nota, res.decisao), (100, "revisar"))
        self.assertEqual(avaliar(ficha(situacao_uso="divergente")).decisao, "revisar")
        self.assertEqual(avaliar(ficha(status="novo_status")).decisao, "revisar")

    def test_faltas_acumulam_sem_imputar_ano_ou_uf_comercial(self):
        res = avaliar(
            ficha(
                uf="NI",
                uf_comercial="SP",
                tipo_ano="fabricacao",
                km="nan",
                tracao="",
                valor_exibido_brl="inf",
            )
        )
        self.assertEqual(res.faltas, ("ano_modelo", "tracao", "km", "preco", "uf"))
        self.assertEqual((res.nota, res.decisao), (30, "completar"))
        self.assertIn(
            "configuracao", avaliar(ficha(tipo_veiculo="Caminhão rígido")).faltas
        )

    def test_sentinelas_e_divergencias(self):
        res = avaliar(ficha(km="1", valor_exibido_brl="9999", criterio_uf="conflito"))
        self.assertEqual((res.nota, res.decisao), (55, "revisar"))
        self.assertEqual(
            set(res.alertas), {"km_atipico", "preco_atipico", "uf_conflitante"}
        )
        self.assertIn("km_atipico", avaliar(ficha(km="9999")).alertas)
        self.assertEqual(avaliar(ficha(km="9999", ano_informado="2026")).nota, 100)

    def test_reserva_portal_e_possiveis_republicacoes(self):
        linhas = [ficha(fonte="vamos"), ficha(), ficha(fonte="maquinas", km="310001")]
        grupos = [grupo for grupo, _ in separar(linhas, "trucadao")]
        self.assertEqual(grupos, ["quarentena", "teste", "desenvolvimento"])

    def test_piloto_limita_por_decisao_e_distribui_fontes(self):
        lote = [ficha(fonte="vamos", codigo=str(i)) for i in range(20)]
        lote.append(ficha(fonte="maquinas"))
        amostra = piloto({"comparavel": lote}, por_classe=2)
        self.assertEqual(len(amostra), 2)
        self.assertEqual({r["fonte"] for r in amostra}, {"vamos", "maquinas"})
        self.assertEqual(amostra, piloto({"comparavel": lote[::-1]}, por_classe=2))

    def test_relatorio_preserva_rotulos_e_seleciona_dia(self):
        with tempfile.TemporaryDirectory() as tmp:
            pasta = Path(tmp)
            entrada = pasta / "entrada.csv"
            with entrada.open("w", encoding="utf-8", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(ficha()))
                writer.writeheader()
                writer.writerows(
                    [ficha(), ficha(dia="2026-12-21"), ficha(fonte="vamos", km=384000)]
                )
            destino, totais = relatorio(entrada, pasta=pasta)
            self.assertEqual(totais, {"comparavel": 2})
            self.assertNotIn("example.org", destino.read_text())
            revisao = pasta / "piloto-2026-12-22-trucadao.csv"
            self.assertNotIn("comparavel", revisao.read_text())
            self.assertIn("vamos", revisao.read_text())
            self.assertNotIn("trucadao", revisao.read_text())
            revisao.write_text("já revisado")
            relatorio(entrada, pasta=pasta)
            self.assertEqual(revisao.read_text(), "já revisado")
            with self.assertRaises(ValueError):
                relatorio(entrada, teste="inexistente", pasta=pasta)

    def test_benchmark_separa_falso_total_de_entrada(self):
        resumo = metricas(
            [("total", "total"), ("parcial", "total"), ("indefinido", "total")]
        )
        self.assertEqual(resumo["acertos"], 1)
        self.assertEqual(resumo["falsos_totais"], 2)
        self.assertEqual(resumo["parciais_como_total"], 1)
        self.assertAlmostEqual(resumo["f1_macro"], 1 / 6, places=4)


class ExemplosPublicos(unittest.TestCase):
    def test_exemplo_funciona_sem_a_base_original(self):
        raiz = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as tmp:
            destino, totais = relatorio(
                raiz / "exemplos/anuncios.csv", teste="portal_teste", pasta=Path(tmp)
            )
            self.assertEqual(
                totais,
                {"comparavel": 3, "completar": 1, "revisar": 1, "sem_avaliacao": 1},
            )
            with destino.open(encoding="utf-8") as f:
                registros = {r["codigo"]: r for r in csv.DictReader(f)}
            self.assertEqual(registros["T1"]["grupo"], "teste")
            self.assertEqual(registros["B3"]["grupo"], "quarentena")

    def test_comparacao_publicada(self):
        from scripts.qualidade.comparar import regras

        pasta = Path(__file__).resolve().parents[1] / "scripts/qualidade"
        with (pasta / "precos.csv").open(encoding="utf-8") as f:
            casos = list(csv.DictReader(f))
        with (pasta / "resultados.csv").open(encoding="utf-8") as f:
            resultados = list(csv.DictReader(f))
        self.assertEqual(len(casos), 36)
        for caso, res in zip(casos, resultados, strict=True):
            self.assertEqual(
                (caso["id"], caso["esperado"]), (res["id"], res["esperado"])
            )
            self.assertEqual(regras(caso["texto"]), res["regras"])
        for modelo, acertos in (
            ("martelo", 35),
            ("pplx", 31),
            ("regras", 27),
            ("s5", 22),
        ):
            resumo = metricas([(r["esperado"], r[modelo]) for r in resultados])
            self.assertEqual(resumo["acertos"], acertos)
