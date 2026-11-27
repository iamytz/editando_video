#!/usr/bin/env python3
"""
Passo 3 do funil: transcrição com timestamps por palavra (faster-whisper, CPU).

Usa um áudio JÁ EXTRAÍDO (padrão: trabalho/audio/audio.mp3) e gera
o JSON em trabalho/texto/transcricao.json.

O áudio é decodificado pelo próprio FFmpeg (pipe -> numpy), então não depende
do PyAV, que era a origem do erro "metadata_errors".

Instalação:
    pip install faster-whisper numpy      (FFmpeg precisa estar no PATH)

Uso:
    python trasncrever_audio.py                          # usa trabalho/audio/audio.mp3
    python trasncrever_audio.py --audio caminho\\outro.mp3
    python trasncrever_audio.py --modelo medium          # mais preciso (mais lento)
    python trasncrever_audio.py --idioma auto            # detecta o idioma
    python trasncrever_audio.py --forcar                 # refaz mesmo com JSON existente
"""

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel


def formatar_tempo(segundos: float) -> str:
    segundos = int(segundos)
    h, resto = divmod(segundos, 3600)
    m, s = divmod(resto, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def carregar_audio(caminho: Path) -> np.ndarray:
    """Decodifica qualquer áudio (mp3, wav, m4a...) para float32 mono 16 kHz via FFmpeg."""
    cmd = [
        "ffmpeg", "-loglevel", "error",
        "-i", str(caminho),
        "-vn", "-ac", "1", "-ar", "16000",
        "-f", "f32le", "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg falhou: {proc.stderr.decode(errors='ignore')}")
    return np.frombuffer(proc.stdout, dtype=np.float32)


def salvar_json_atomico(dados: dict, caminho: Path) -> None:
    """Escreve em arquivo temporário e renomeia, para nunca deixar JSON pela metade."""
    tmp = caminho.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=2)
    tmp.replace(caminho)


def transcrever_audio(modelo: WhisperModel, audio: np.ndarray, idioma: str | None) -> dict:
    segmentos_gen, info = modelo.transcribe(
        audio,
        language=idioma,
        word_timestamps=True,              # essencial: cortes em fronteira de frase e legendas
        vad_filter=True,                   # ignora silêncio, acelera e reduz alucinação
        vad_parameters={"min_silence_duration_ms": 500},
        beam_size=1,                       # mais rápido em CPU; suba para 5 se quiser qualidade
        condition_on_previous_text=False,  # evita repetições em vídeos longos
    )

    duracao_total = info.duration
    segmentos = []
    ultimo_print = 0.0
    inicio = time.time()

    for seg in segmentos_gen:
        palavras = [
            {
                "palavra": p.word.strip(),
                "inicio": round(p.start, 3),
                "fim": round(p.end, 3),
                "prob": round(p.probability, 3),
            }
            for p in (seg.words or [])
        ]
        segmentos.append(
            {
                "id": len(segmentos),
                "inicio": round(seg.start, 3),
                "fim": round(seg.end, 3),
                "texto": seg.text.strip(),
                "palavras": palavras,
            }
        )

        # progresso a cada ~30 s de áudio processado
        if seg.end - ultimo_print >= 30:
            ultimo_print = seg.end
            decorrido = time.time() - inicio
            pct = 100 * seg.end / duracao_total if duracao_total else 0
            print(
                f"    {formatar_tempo(seg.end)} / {formatar_tempo(duracao_total)} "
                f"({pct:4.1f}%) | decorrido {formatar_tempo(decorrido)}",
                flush=True,
            )

    return {
        "idioma": info.language,
        "prob_idioma": round(info.language_probability, 3),
        "duracao": round(duracao_total, 3),
        "segmentos": segmentos,
    }


def main() -> int:
    pasta_base = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="Transcrição com faster-whisper (CPU) a partir de áudio já extraído.")
    ap.add_argument("--audio", default=pasta_base / "audio" / "audio.mp3",
                    help="arquivo de áudio já extraído")
    ap.add_argument("--modelo", default="small", help="tiny, base, small, medium, large-v3...")
    ap.add_argument("--idioma", default="pt", help="código do idioma (pt, en...) ou 'auto'")
    ap.add_argument("--threads", type=int, default=os.cpu_count() or 8,
                    help="threads de CPU (padrão: todas)")
    ap.add_argument("--forcar", action="store_true", help="refaz mesmo se o JSON já existir")
    args = ap.parse_args()

    audio_path = Path(args.audio)
    idioma = None if args.idioma == "auto" else args.idioma
    saida = pasta_base / "texto" / "transcricao.json"
    saida.parent.mkdir(parents=True, exist_ok=True)

    if not audio_path.is_file():
        print(f"Áudio não encontrado: {audio_path}")
        return 1

    if saida.exists() and not args.forcar:
        print(f"Já existe {saida}. Use --forcar para refazer.")
        return 0

    print(f"Decodificando {audio_path.name}...", flush=True)
    audio = carregar_audio(audio_path)
    print(f"  duração: {formatar_tempo(len(audio) / 16000)}")

    print(f"Carregando modelo '{args.modelo}' (int8, CPU, {args.threads} threads)...", flush=True)
    modelo = WhisperModel(
        args.modelo,
        device="cpu",
        compute_type="int8",
        cpu_threads=args.threads,
    )

    print("Transcrevendo...", flush=True)
    t0 = time.time()
    try:
        resultado = transcrever_audio(modelo, audio, idioma)
    except KeyboardInterrupt:
        print("\nInterrompido.")
        return 130

    resultado["audio"] = audio_path.name
    resultado["modelo"] = args.modelo
    salvar_json_atomico(resultado, saida)

    n_pal = sum(len(s["palavras"]) for s in resultado["segmentos"])
    print(
        f"\nOK: {len(resultado['segmentos'])} segmentos, {n_pal} palavras, "
        f"idioma={resultado['idioma']} em {formatar_tempo(time.time() - t0)}"
    )
    print(f"Salvo em: {saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())