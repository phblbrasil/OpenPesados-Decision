"""Índice experimental de informação disponível para comparar caminhões usados."""

import argparse
import csv
import os
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
from math import isfinite
from pathlib import Path
from random import Random

ESTADOS = frozenset(
    [
        "AC",
        "AL",
        "AP",
        "AM",
        "BA",
        "CE",
        "DF",
        "ES",
        "GO",
        "MA",
        "MT",
        "MS",
        "MG",
        "PA",
        "PB",
        "PR",
        "PE",
        "PI",
        "RJ",
        "RN",
        "RS",
        "RO",
        "RR",
        "SC",
        "SP",
        "SE",
        "TO",
    ]
)

VERSAO = "0.1"
PESOS = {
    "modelo": 10,
    "ano_modelo": 15,
    "configuracao": 10,
    "tracao": 10,
    "km": 20,
    "preco": 20,
    "uf": 5,
    "descricao": 10,
}
COM_TEXTO = {
    "declarada",
    "indicio",
    "uso_parcial",
    "implemento",
    "sem_evidencia",
    "conflito",
}
SEM_ALERTA = {
    "exploratorio",
    "candidato",
    "sem_preco",
    "ano_nao_confirmado",
    "km_ausente",
    "tipo_nao_confirmado",
    "sem_descricao",
    "sem_uf",
    "sem_tracao",
    "com_implemento",
}
CAMPOS = (
    "dia",
    "fonte",
    "codigo",
    "modelo",
    "ano_informado",
    "tipo_ano",
    "tipo_veiculo",
    "carroceria",
    "tracao",
    "km",
    "valor_exibido_brl",
    "uf",
)
ENTRADA = Path(".local/relatorios/amostra_aplicacoes.csv")
PASTA = Path(".local/qualidade")


@dataclass(frozen=True)
class Resultado:
    nota: int | None
    decisao: str
    faltas: tuple[str, ...]
    alertas: tuple[str, ...]


def numero(valor):
    try:
        n = float(valor)
    except (ValueError, TypeError):
        return 0
    return n if isfinite(n) else 0


def avaliar(r):
    """A nota mede os campos utilizáveis. Alertas têm precedência sobre a nota."""
    uso = r["situacao_uso"]
    status = r["status"]
    if str(r["retrospectiva"]) == "1" or (
        r["dia_leitura"] and r["dia_leitura"] > r["dia"]
    ):
        return Resultado(None, "sem_avaliacao", (), ("leitura_posterior",))
    if uso not in COM_TEXTO | {"sem_descricao", "divergente"}:
        return Resultado(None, "sem_avaliacao", (), (uso or "sem_leitura",))

    if status == "sem_ficha":
        return Resultado(None, "sem_avaliacao", (), (status,))

    alertas = []
    if status not in SEM_ALERTA:
        alertas.append(status or "sem_status")
    if uso in {"conflito", "divergente"}:
        alertas.append("descricao_" + uso)
    if r["criterio_uf"] == "conflito":
        alertas.append("uf_conflitante")

    ano_coleta = date.fromisoformat(r["dia"]).year
    ano = numero(r["ano_informado"])
    ano_valido = (
        r["tipo_ano"] == "modelo"
        and 1900 <= ano <= ano_coleta + 1
        and ano == int(ano)
        and status not in {"ano_nao_confirmado", "ano_divergente"}
    )
    km = numero(r["km"])
    preco = numero(r["valor_exibido_brl"])
    if km and (
        not 1 < km <= 3_000_000
        or (ano_valido and km < 10_000 and ano_coleta - ano >= 2)
    ):
        alertas.append("km_atipico")
    if preco and preco < 10_000:
        alertas.append("preco_atipico")
    tipo = r["tipo_veiculo"]
    configuracao = tipo == "Cavalo mecânico" or (
        tipo == "Caminhão rígido" and bool(r["carroceria"])
    )
    if tipo == "Em revisão":
        alertas.append("tipo_divergente")
    presentes = {
        "modelo": bool(r["modelo"].strip()) and status != "modelo_divergente",
        "ano_modelo": ano_valido,
        "configuracao": configuracao
        and status not in {"tipo_nao_confirmado", "tipo_divergente"},
        "tracao": r["tracao"]
        in {"4x2", "4x4", "6x2", "6x4", "6x6", "8x2", "8x4", "8x6"}
        and status not in {"sem_tracao", "tracao_divergente"},
        "km": km > 0
        and "km_atipico" not in alertas
        and status not in {"km_divergente", "km_ausente"},
        "preco": preco >= 10_000
        and status
        not in {
            "sem_preco",
            "preco_divergente",
            "preco_atipico",
            "entrada_ou_parcelas",
            "lote",
        },
        "uf": r["uf"] in ESTADOS and "uf_conflitante" not in alertas,
        "descricao": uso in COM_TEXTO,
    }
    faltas = tuple(c for c in PESOS if not presentes[c])
    nota = sum(p for c, p in PESOS.items() if presentes[c])
    decisao = "completar" if set(faltas) - {"descricao"} else "comparavel"
    return Resultado(
        nota, "revisar" if alertas else decisao, faltas, tuple(dict.fromkeys(alertas))
    )


def separar(linhas, teste):
    """Reserva toda a fonte e exclui do desenvolvimento possíveis anúncios cruzados."""

    def assinatura(r):
        if r["modelo"] and r["ano_informado"] and numero(r["km"]) > 1:
            return r["modelo"], r["ano_informado"], numero(r["km"])

    reservadas = {assinatura(r) for r in linhas if r["fonte"] == teste}
    reservadas.discard(None)
    for r in linhas:
        if r["fonte"] == teste:
            yield "teste", r
        elif assinatura(r) in reservadas:
            yield "quarentena", r
        else:
            yield "desenvolvimento", r


def piloto(candidatos, por_classe=20):
    """Diversifica fontes antes de repetir portal. Não estima a prevalência."""
    sorteio = Random(42)
    selecionadas = []
    for decisao in ("comparavel", "completar", "revisar"):
        fontes = defaultdict(list)
        for r in sorted(
            candidatos.get(decisao, []), key=lambda r: (r["fonte"], r["codigo"])
        ):
            fontes[r["fonte"]].append(r)
        for filas in fontes.values():
            sorteio.shuffle(filas)
        lote = []
        while fontes and len(lote) < por_classe:
            ordem = list(fontes)
            sorteio.shuffle(ordem)
            for fonte in ordem[: por_classe - len(lote)]:
                lote.append(fontes[fonte].pop())
                if not fontes[fonte]:
                    del fontes[fonte]
        selecionadas.extend(lote)
    sorteio.shuffle(selecionadas)
    return selecionadas


def relatorio(entrada=ENTRADA, dia=None, teste="trucadao", pasta=PASTA):
    with entrada.open(encoding="utf-8-sig", newline="") as arquivo:
        linhas = list(csv.DictReader(arquivo))
    if not linhas:
        raise ValueError("Amostra vazia")
    dia = dia or max(r["dia"] for r in linhas)
    date.fromisoformat(dia)
    linhas = [r for r in linhas if r["dia"] == dia]
    if not teste or Path(teste).name != teste or "\\" in teste:
        raise ValueError("Identificador de fonte inválido")
    if not any(r["fonte"] == teste for r in linhas):
        raise ValueError("Fonte de teste ausente no dia")
    if len({(r["fonte"], r["codigo"]) for r in linhas}) != len(linhas):
        raise ValueError("Há mais de uma observação por fonte e código no dia")

    pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    destino = pasta / f"indice-{dia}-{teste}.csv"
    revisao = pasta / f"piloto-{dia}-{teste}.csv"
    totais = Counter()
    candidatos = defaultdict(list)
    # O arquivo de rótulos pertence ao revisor. Nunca sobrescrever seu trabalho.
    with destino.open("w", encoding="utf-8", newline="") as saida:
        os.chmod(destino, 0o600)
        writer = csv.writer(saida)
        writer.writerow(
            [
                "dia",
                "fonte",
                "codigo",
                "grupo",
                "versao",
                "nota",
                "decisao",
                "faltas",
                "alertas",
            ]
        )
        for grupo, r in separar(linhas, teste):
            res = avaliar(r)
            totais[res.decisao] += 1
            if grupo == "desenvolvimento":
                candidatos[res.decisao].append(r)
            writer.writerow(
                [
                    dia,
                    r["fonte"],
                    r["codigo"],
                    grupo,
                    VERSAO,
                    res.nota,
                    res.decisao,
                    "|".join(res.faltas),
                    "|".join(res.alertas),
                ]
            )
    if not revisao.exists():
        with revisao.open("x", encoding="utf-8", newline="") as saida:
            os.chmod(revisao, 0o600)
            writer = csv.writer(saida)
            writer.writerow([*CAMPOS, "url", "rotulo_humano", "natureza_preco_humana"])
            for r in piloto(candidatos):
                writer.writerow([*(r[c] for c in CAMPOS), r["url"], "", ""])
    return destino, totais


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--entrada", default=ENTRADA, type=Path)
    parser.add_argument("--dia", help="AAAA-MM-DD (padrão: último dia do arquivo)")
    parser.add_argument("--teste", default="trucadao")
    args = parser.parse_args()
    destino, totais = relatorio(args.entrada, args.dia, args.teste)
    print(destino, dict(totais))


if __name__ == "__main__":
    main()
