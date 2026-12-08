#!/usr/bin/env python3
"""Passo 8: ajusta os limites das candidatas para fronteiras de frase."""

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def numero(valor: Any, campo: str) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ValueError(f"{campo} precisa ser numérico.")
    resultado = float(valor)
    if not math.isfinite(resultado):
        raise ValueError(f"{campo} precisa ser finito.")
    return resultado


def carregar_json(caminho: Path) -> dict[str, Any]:
    with caminho.open(encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    if not isinstance(dados, dict):
        raise ValueError(f"O conteúdo de {caminho} precisa ser um objeto JSON.")
    return dados


def salvar_json_atomico(dados: dict[str, Any], caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(".tmp")
    with temporario.open("w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)
    temporario.replace(caminho)


def extrair_fases(transcricao: dict[str, Any]) -> list[dict[str, Any]]:
    """Agrupa palavras em frases usando pontuação terminal e limites de segmento."""
    segmentos = transcricao.get("segmentos")
    if not isinstance(segmentos, list):
        raise ValueError("A transcrição precisa conter uma lista em 'segmentos'.")

    frases: list[dict[str, Any]] = []
    frase_atual: list[dict[str, Any]] = []

    def fechar_frase() -> None:
        if not frase_atual:
            return
        inicio = min(numero(palavra["inicio"], "palavra.inicio") for palavra in frase_atual)
        fim = max(numero(palavra["fim"], "palavra.fim") for palavra in frase_atual)
        texto = " ".join(
            palavra["palavra"].strip()
            for palavra in frase_atual
            if isinstance(palavra.get("palavra"), str)
        ).strip()
        if texto:
            frases.append({"inicio": inicio, "fim": fim, "texto": texto})

    for indice_segmento, segmento in enumerate(segmentos):
        if not isinstance(segmento, dict):
            raise ValueError(f"segmentos[{indice_segmento}] precisa ser um objeto.")

        palavras = segmento.get("palavras")
        if palavras is None:
            palavras = []
        if not isinstance(palavras, list):
            raise ValueError(
                f"segmentos[{indice_segmento}].palavras precisa ser uma lista."
            )

        if not palavras:
            inicio = numero(segmento.get("inicio"), f"segmentos[{indice_segmento}].inicio")
            fim = numero(segmento.get("fim"), f"segmentos[{indice_segmento}].fim")
            texto = segmento.get("texto")
            if isinstance(texto, str) and texto.strip():
                frases.append({"inicio": inicio, "fim": fim, "texto": texto.strip()})
            continue

        for indice_palavra, palavra in enumerate(palavras):
            if not isinstance(palavra, dict):
                raise ValueError(
                    f"palavra em segmentos[{indice_segmento}][{indice_palavra}] "
                    "precisa ser um objeto."
                )
            inicio = numero(
                palavra.get("inicio"),
                f"segmentos[{indice_segmento}].palavras[{indice_palavra}].inicio",
            )
            fim = numero(
                palavra.get("fim"),
                f"segmentos[{indice_segmento}].palavras[{indice_palavra}].fim",
            )
            texto = palavra.get("palavra")
            if not isinstance(texto, str) or not texto.strip():
                continue

            frase_atual.append(
                {"palavra": texto.strip(), "inicio": inicio, "fim": fim}
            )
            if texto.rstrip().endswith((".", "?", "!", ";", ":")):
                fechar_frase()
                frase_atual = []

        if frase_atual:
            fechar_frase()
            frase_atual = []

    return frases


def ajustar_intervalo(
    inicio_original: float,
    fim_original: float,
    duracao_video: float,
    frases: list[dict[str, Any]],
    folga: float,
) -> dict[str, Any]:
    if duracao_video <= 0:
        raise ValueError("A duração do vídeo precisa ser maior que zero.")
    if not 0 <= inicio_original <= fim_original <= duracao_video:
        raise ValueError(
            "Os limites da candidata precisam estar dentro da duração do vídeo."
        )

    frases_sobrepostas = [
        frase
        for frase in frases
        if frase["fim"] > inicio_original and frase["inicio"] < fim_original
    ]

    if not frases_sobrepostas:
        return {
            "inicio": round(max(0.0, inicio_original - folga), 3),
            "fim": round(min(duracao_video, fim_original + folga), 3),
            "texto": "",
            "fronteiras_encontradas": False,
        }

    primeira = frases_sobrepostas[0]
    ultima = frases_sobrepostas[-1]
    inicio = max(0.0, primeira["inicio"] - folga)
    fim = min(duracao_video, ultima["fim"] + folga)
    texto = " ".join(frase["texto"] for frase in frases_sobrepostas).strip()

    return {
        "inicio": round(inicio, 3),
        "fim": round(fim, 3),
        "texto": texto,
        "fronteiras_encontradas": True,
    }


def ajustar_candidatas(
    dados_candidatas: dict[str, Any],
    dados_transcricao: dict[str, Any],
    folga: float = 0.3,
    somente_finalistas: bool = True,
) -> dict[str, Any]:
    duracao_video = numero(dados_candidatas.get("duracao_video"), "duracao_video")
    candidatas = dados_candidatas.get("candidatas")
    if not isinstance(candidatas, list):
        raise ValueError("O arquivo precisa conter uma lista em 'candidatas'.")

    frases = extrair_fases(dados_transcricao)

    ajustadas = 0
    for indice, candidata in enumerate(candidatas):
        if not isinstance(candidata, dict):
            raise ValueError(f"candidatas[{indice}] precisa ser um objeto.")
        if somente_finalistas and not isinstance(
            candidata.get("avaliacao_visual"), dict
        ):
            continue

        identificador = candidata.get("id", f"candidata_{indice + 1:03d}")
        inicio_original = numero(candidata.get("inicio"), f"{identificador}.inicio")
        fim_original = numero(candidata.get("fim"), f"{identificador}.fim")
        resultado = ajustar_intervalo(
            inicio_original,
            fim_original,
            duracao_video,
            frases,
            folga,
        )

        candidata["inicio_original"] = round(inicio_original, 3)
        candidata["fim_original"] = round(fim_original, 3)
        candidata["inicio"] = resultado["inicio"]
        candidata["fim"] = resultado["fim"]
        candidata["duracao"] = round(resultado["fim"] - resultado["inicio"], 3)
        candidata["ajuste_corte"] = {
            "folga_s": round(folga, 3),
            "inicio_fronteira_frase": resultado["fronteiras_encontradas"],
            "fim_fronteira_frase": resultado["fronteiras_encontradas"],
            "gancho_no_inicio": resultado["fronteiras_encontradas"],
            "texto_ajustado": resultado["texto"],
        }
        ajustadas += 1

    dados_candidatas["total_candidatas_ajustadas"] = ajustadas
    dados_candidatas["parametros"] = dados_candidatas.get("parametros", {})
    dados_candidatas["parametros"]["ajuste_cortes"] = {
        "folga_s": round(folga, 3),
        "somente_finalistas": somente_finalistas,
        "fronteiras": "pontuacao_terminal_e_limites_de_segmento",
    }
    return dados_candidatas


def main() -> int:
    raiz = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(
        description="Ajusta limites das janelas para fronteiras de frase."
    )
    parser.add_argument(
        "--arquivo",
        type=Path,
        default=raiz / "trabalho" / "cenas" / "janelas_candidatas.json",
        help="JSON de entrada e saída das janelas candidatas",
    )
    parser.add_argument(
        "--transcricao",
        type=Path,
        default=raiz / "trabalho" / "texto" / "transcricao.json",
        help="JSON da transcrição com timestamps por palavra",
    )
    parser.add_argument(
        "--folga",
        type=float,
        default=0.3,
        help="folga em segundos no início e no fim (padrão: 0.3)",
    )
    parser.add_argument(
        "--todos",
        action="store_true",
        help="ajusta todas as candidatas, não apenas as finalistas",
    )
    args = parser.parse_args()

    if not math.isfinite(args.folga) or args.folga < 0:
        parser.error("--folga deve ser um número finito maior ou igual a zero.")

    try:
        dados_candidatas = carregar_json(args.arquivo)
        dados_transcricao = carregar_json(args.transcricao)
        ajustar_candidatas(
            dados_candidatas,
            dados_transcricao,
            folga=args.folga,
            somente_finalistas=not args.todos,
        )
        salvar_json_atomico(dados_candidatas, args.arquivo)
    except (OSError, ValueError, json.JSONDecodeError) as erro:
        print(f"Erro ao ajustar os limites dos cortes: {erro}", file=sys.stderr)
        return 1

    print(f"Limites ajustados e salvos em: {args.arquivo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
