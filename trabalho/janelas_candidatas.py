#!/usr/bin/env python3
"""Passo 5: gera janelas de vídeo e as classifica pelos sinais disponíveis."""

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


def validar_sinais(dados: dict[str, Any]) -> tuple[float, dict[str, list[float]], list[dict[str, Any]]]:
    duracao = numero(dados.get("duracao"), "duracao")
    if duracao <= 0:
        raise ValueError("A duração do vídeo precisa ser maior que zero.")

    sinais_json = dados.get("sinais")
    if not isinstance(sinais_json, dict) or "geral" not in sinais_json:
        raise ValueError("O arquivo de sinais precisa conter sinais.geral.")

    tamanho_minimo = math.ceil(duracao)
    sinais: dict[str, list[float]] = {}
    for nome, valores in sinais_json.items():
        if not isinstance(valores, list) or len(valores) < tamanho_minimo:
            raise ValueError(f"O sinal '{nome}' não cobre toda a duração do vídeo.")
        sinais[nome] = [
            numero(valor, f"sinais.{nome}[{indice}]")
            for indice, valor in enumerate(valores)
        ]

    picos_json = dados.get("picos")
    if not isinstance(picos_json, list) or not picos_json:
        raise ValueError("Nenhum pico encontrado; execute primeiro sinais_baratos.py.")

    picos: list[dict[str, Any]] = []
    for indice, pico in enumerate(picos_json):
        if not isinstance(pico, dict):
            raise ValueError(f"picos[{indice}] precisa ser um objeto.")
        tempo = numero(pico.get("t"), f"picos[{indice}].t")
        nota = numero(pico.get("nota"), f"picos[{indice}].nota")
        if not 0 <= tempo <= duracao:
            raise ValueError(f"picos[{indice}].t está fora da duração do vídeo.")
        picos.append({**pico, "t": tempo, "nota": nota})

    return duracao, sinais, picos


def texto_na_janela(
    transcricao: dict[str, Any] | None, inicio: float, fim: float
) -> str:
    if transcricao is None:
        return ""

    segmentos = transcricao.get("segmentos")
    if not isinstance(segmentos, list):
        raise ValueError("A transcrição precisa conter uma lista em 'segmentos'.")

    partes: list[str] = []
    for indice, segmento in enumerate(segmentos):
        if not isinstance(segmento, dict):
            raise ValueError(f"segmentos[{indice}] precisa ser um objeto.")
        palavras = segmento.get("palavras", [])
        if not isinstance(palavras, list):
            raise ValueError(f"segmentos[{indice}].palavras precisa ser uma lista.")

        if palavras:
            for palavra in palavras:
                if not isinstance(palavra, dict):
                    raise ValueError("Cada palavra da transcrição precisa ser um objeto.")
                comeco = numero(palavra.get("inicio"), "palavra.inicio")
                termino = numero(palavra.get("fim"), "palavra.fim")
                if comeco < fim and termino > inicio:
                    texto = palavra.get("palavra")
                    if isinstance(texto, str) and texto:
                        partes.append(texto)
        else:
            comeco = numero(segmento.get("inicio"), f"segmentos[{indice}].inicio")
            termino = numero(segmento.get("fim"), f"segmentos[{indice}].fim")
            texto = segmento.get("texto")
            if comeco < fim and termino > inicio and isinstance(texto, str) and texto:
                partes.append(texto)

    return " ".join(partes)


def media_no_intervalo(valores: list[float], inicio: float, fim: float) -> float:
    primeiro = max(0, math.floor(inicio))
    depois_do_ultimo = min(len(valores), math.ceil(fim))
    amostra = valores[primeiro:depois_do_ultimo]
    if not amostra:
        raise ValueError("Não há amostras de sinal dentro da janela candidata.")
    return sum(amostra) / len(amostra)


def formatar_tempo(segundos: float) -> str:
    total = int(segundos)
    horas, resto = divmod(total, 3600)
    minutos, segundos_restantes = divmod(resto, 60)
    return f"{horas:02d}:{minutos:02d}:{segundos_restantes:02d}"


def limites_janela(tempo: float, duracao_video: float, duracao_janela: float) -> tuple[float, float]:
    inicio = min(
        max(tempo - duracao_janela / 2, 0.0),
        duracao_video - duracao_janela,
    )
    inicio = round(inicio, 3)
    return inicio, round(inicio + duracao_janela, 3)


def gerar_candidatas(
    dados_sinais: dict[str, Any],
    transcricao: dict[str, Any] | None,
    duracao_janela: float = 60,
    limite: int = 30,
) -> dict[str, Any]:
    if not 30 <= duracao_janela <= 90:
        raise ValueError("A duração da janela deve estar entre 30 e 90 segundos.")
    if not 20 <= limite <= 40:
        raise ValueError("O limite de candidatas deve estar entre 20 e 40.")

    duracao_video, sinais, picos = validar_sinais(dados_sinais)
    if duracao_video < 30:
        raise ValueError("O vídeo precisa ter pelo menos 30 segundos.")

    duracao_real = min(duracao_janela, duracao_video)
    picos.sort(key=lambda pico: pico["nota"], reverse=True)

    intervalos: dict[tuple[float, float], None] = {}
    picos_candidatos: list[dict[str, Any]] = []
    for pico in picos:
        intervalo = limites_janela(pico["t"], duracao_video, duracao_real)
        if intervalo not in intervalos:
            intervalos[intervalo] = None
            picos_candidatos.append(pico)
        if len(intervalos) == limite:
            break

    picos_suplementares: list[dict[str, Any]] = []
    minimo = min(20, limite)
    if len(intervalos) < minimo:
        geral = sinais["geral"]
        distancia_minima = min(15.0, duracao_real / 4)
        amostras_ordenadas = sorted(
            enumerate(geral), key=lambda item: (-item[1], item[0])
        )
        for segundo, nota in amostras_ordenadas:
            if nota <= 0:
                break
            if any(
                abs(segundo - pico["t"]) < distancia_minima
                for pico in picos_candidatos
            ):
                continue
            pico = {
                "t": float(segundo),
                "tempo": formatar_tempo(segundo),
                "nota": nota,
                "origem": "sinais.geral",
            }
            intervalo = limites_janela(pico["t"], duracao_video, duracao_real)
            if intervalo in intervalos:
                continue
            intervalos[intervalo] = None
            picos_candidatos.append(pico)
            picos_suplementares.append(pico)
            if len(intervalos) >= minimo:
                break

    candidatas: list[dict[str, Any]] = []
    for inicio, fim in intervalos:
        picos_na_janela = [
            pico for pico in picos_candidatos if inicio <= pico["t"] <= fim
        ]
        pico_principal = max(picos_na_janela, key=lambda pico: pico["nota"])
        medias = {
            nome: round(media_no_intervalo(valores, inicio, fim), 4)
            for nome, valores in sinais.items()
        }
        nota_media = medias["geral"]
        nota_janela = (pico_principal["nota"] + nota_media) / 2
        candidatas.append(
            {
                "inicio": inicio,
                "fim": fim,
                "duracao": round(fim - inicio, 3),
                "nota": round(nota_janela, 4),
                "nota_pico": round(pico_principal["nota"], 4),
                "nota_media_sinais": round(nota_media, 4),
                "pico_principal": pico_principal,
                "picos": picos_na_janela,
                "medias_sinais": medias,
                "transcricao": texto_na_janela(transcricao, inicio, fim),
            }
        )

    candidatas.sort(key=lambda candidata: (-candidata["nota"], candidata["inicio"]))
    for indice, candidata in enumerate(candidatas, start=1):
        candidata["id"] = f"candidata_{indice:03d}"

    return {
        "audio": dados_sinais.get("audio"),
        "duracao_video": round(duracao_video, 3),
        "parametros": {
            "duracao_janela_solicitada": duracao_janela,
            "duracao_janela_usada": round(duracao_real, 3),
            "limite": limite,
            "formula_nota": "(nota_pico + nota_media_sinais) / 2",
        },
        "total_picos": len(picos),
        "total_picos_suplementares": len(picos_suplementares),
        "total_candidatas": len(candidatas),
        "candidatas": candidatas,
    }


def salvar_json_atomico(dados: dict[str, Any], caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_suffix(".tmp")
    with temporario.open("w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=2)
    temporario.replace(caminho)


def localizar_raiz() -> Path:
    for pasta in Path(__file__).resolve().parents:
        if (pasta / "main.py").is_file() and (pasta / "trabalho").is_dir():
            return pasta
    raise FileNotFoundError("Não foi possível localizar a raiz do projeto.")


def main() -> int:
    raiz = localizar_raiz()
    parser = argparse.ArgumentParser(
        description="Gera janelas de 30 a 90 segundos ao redor dos picos de sinal."
    )
    parser.add_argument(
        "--sinais",
        type=Path,
        default=raiz / "trabalho" / "sinais" / "sinais.json",
        help="JSON gerado por sinais_baratos.py",
    )
    parser.add_argument(
        "--transcricao",
        type=Path,
        default=raiz / "trabalho" / "texto" / "transcricao.json",
        help="JSON da transcrição com timestamps por palavra",
    )
    parser.add_argument(
        "--duracao",
        type=float,
        default=60,
        help="duração-alvo de cada janela, entre 30 e 90 segundos (padrão: 60)",
    )
    parser.add_argument(
        "--limite",
        type=int,
        default=30,
        help="quantidade máxima de candidatas, entre 20 e 40 (padrão: 30)",
    )
    parser.add_argument(
        "--saida",
        type=Path,
        default=raiz / "trabalho" / "cenas" / "janelas_candidatas.json",
        help="arquivo JSON de saída",
    )
    args = parser.parse_args()

    if not 30 <= args.duracao <= 90:
        parser.error("--duracao deve estar entre 30 e 90 segundos.")
    if not 20 <= args.limite <= 40:
        parser.error("--limite deve estar entre 20 e 40.")

    try:
        dados_sinais = carregar_json(args.sinais)
        dados_transcricao = (
            carregar_json(args.transcricao) if args.transcricao.is_file() else None
        )
        if dados_transcricao is None:
            print(
                f"Aviso: transcrição não encontrada em {args.transcricao}; "
                "as candidatas serão salvas sem texto.",
                file=sys.stderr,
            )

        resultado = gerar_candidatas(
            dados_sinais,
            dados_transcricao,
            duracao_janela=args.duracao,
            limite=args.limite,
        )
        salvar_json_atomico(resultado, args.saida)
    except (OSError, json.JSONDecodeError, ValueError) as erro:
        print(f"Erro ao gerar janelas candidatas: {erro}", file=sys.stderr)
        return 1

    total = resultado["total_candidatas"]
    if total < 20:
        print(
            f"Aviso: apenas {total} janelas válidas foram encontradas; "
            "não há picos suficientes para chegar ao mínimo de 20.",
            file=sys.stderr,
        )
    print(f"{total} janelas candidatas salvas em: {args.saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
