#!/usr/bin/env python3
"""
Passo 4 do funil: sinais baratos (sem LLM).

Gera uma nota de 0 a 1 por segundo para cada sinal:
  - energia      : volume (gritos, picos)
  - explosao     : volume subindo de repente depois de trecho calmo/silencioso
  - fala_ritmo   : palavras por segundo (fala acelerada)
  - fala_trocas  : quantidade de segmentos de fala por janela (muita interação)
  - cenas        : densidade de cortes de cena (PySceneDetect)
  - geral        : média ponderada de todos (pesos em PESOS)

Entradas (padrões, relativos à pasta deste script):
  trabalho/audio/audio.mp3          áudio já extraído (do MESMO vídeo)
  trabalho/texto/transcricao.json   saída do passo 3
  video/<primeiro vídeo>            só para detectar cenas

Saída:
  trabalho/sinais/sinais.json       notas por segundo + picos candidatos
  trabalho/sinais/cenas.json        cache dos cortes de cena (a etapa mais lenta)

Instalação:
    pip install numpy "scenedetect[opencv]"      (FFmpeg precisa estar no PATH)

Uso:
    python sinais_baratos.py
    python sinais_baratos.py --video video\\meu.mp4
    python sinais_baratos.py --sem-cenas          # pula PySceneDetect
    python sinais_baratos.py --picos 60           # mais candidatos
    python sinais_baratos.py --forcar             # refaz também a detecção de cenas
"""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

SR = 16000          # taxa de amostragem do áudio decodificado
PASSO = 1.0         # tamanho de cada janela de nota, em segundos
EXTENSOES = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".flv"}

# Pesos do sinal geral (se um sinal faltar, os demais são renormalizados).
PESOS = {
    "energia": 0.30,
    "explosao": 0.20,
    "fala_ritmo": 0.15,
    "fala_trocas": 0.10,
    "cenas": 0.25,
}


# ----------------------------------------------------------------- utilidades
def formatar_tempo(segundos: float) -> str:
    segundos = int(segundos)
    h, resto = divmod(segundos, 3600)
    m, s = divmod(resto, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def salvar_json_atomico(dados: dict, caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False)
    tmp.replace(caminho)


def carregar_audio(caminho: Path) -> np.ndarray:
    """Decodifica o áudio para float32 mono 16 kHz via FFmpeg (sem PyAV)."""
    cmd = [
        "ffmpeg", "-loglevel", "error",
        "-i", str(caminho),
        "-vn", "-ac", "1", "-ar", str(SR),
        "-f", "f32le", "pipe:1",
    ]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg falhou: {proc.stderr.decode(errors='ignore')}")
    return np.frombuffer(proc.stdout, dtype=np.float32)


def suavizar(x: np.ndarray, janela: int) -> np.ndarray:
    """Média móvel centrada."""
    janela = max(1, int(janela))
    return np.convolve(x, np.ones(janela) / janela, mode="same")


def normalizar(x: np.ndarray, p_lo: float, p_hi: float) -> np.ndarray:
    """Leva x para [0, 1] usando percentis do próprio vídeo (robusto a outliers)."""
    lo, hi = np.percentile(x, [p_lo, p_hi])
    if hi - lo < 1e-9:
        return np.zeros_like(x, dtype=np.float64)
    return np.clip((x - lo) / (hi - lo), 0.0, 1.0)


# --------------------------------------------------------------------- sinais
def sinais_audio(audio: np.ndarray, n_bins: int) -> dict:
    """Energia e 'explosão' (contraste súbito de volume) por segundo."""
    quadro = SR // 4                       # quadros de 0,25 s
    por_bin = int(PASSO * 4)               # quadros por janela
    n_quadros = len(audio) // quadro
    x = audio[: n_quadros * quadro].reshape(n_quadros, quadro)
    rms = np.sqrt(np.mean(np.square(x), axis=1))
    db = 20 * np.log10(rms + 1e-6)

    total = n_bins * por_bin
    if len(db) < total:                    # completa o final com o menor valor
        db = np.pad(db, (0, total - len(db)), constant_values=db.min())
    db = db[:total].reshape(n_bins, por_bin)
    db_max = db.max(axis=1)
    db_med = db.mean(axis=1)

    energia = normalizar(db_max, 5, 99)

    # explosão: volume atual menos a média dos 5 s anteriores (só a parte positiva)
    anterior = np.array(
        [db_med[max(0, t - 5):t].mean() if t > 0 else db_med[0] for t in range(n_bins)]
    )
    contraste = np.maximum(db_max - anterior, 0.0)
    explosao = normalizar(contraste, 50, 99)

    return {"energia": energia, "explosao": explosao}


def sinais_fala(transcricao: dict, n_bins: int, janela: int = 10) -> dict:
    """Ritmo de fala (palavras/s) e densidade de segmentos numa janela deslizante."""
    palavras = np.zeros(n_bins)
    segmentos = np.zeros(n_bins)
    for seg in transcricao["segmentos"]:
        segmentos[min(int(seg["inicio"] / PASSO), n_bins - 1)] += 1
        for p in seg.get("palavras", []):
            palavras[min(int(p["inicio"] / PASSO), n_bins - 1)] += 1

    return {
        "fala_ritmo": normalizar(suavizar(palavras, janela), 10, 99),
        "fala_trocas": normalizar(suavizar(segmentos, janela), 10, 99),
    }


def detectar_cenas(video: Path, limiar: float, frame_skip: int) -> list[float]:
    """Retorna os instantes (s) em que há corte de cena."""
    from scenedetect import SceneManager, open_video
    from scenedetect.detectors import ContentDetector

    v = open_video(str(video))
    sm = SceneManager()
    sm.add_detector(ContentDetector(threshold=limiar, min_scene_len=15))
    sm.detect_scenes(v, frame_skip=frame_skip, show_progress=True)
    cenas = sm.get_scene_list()
    return [round(inicio.get_seconds(), 3) for inicio, _ in cenas[1:]]


def sinal_cenas(cortes: list[float], n_bins: int, janela: int = 10) -> np.ndarray:
    por_bin = np.zeros(n_bins)
    for t in cortes:
        i = int(t / PASSO)
        if 0 <= i < n_bins:
            por_bin[i] += 1
    return normalizar(suavizar(por_bin, janela), 0, 99)


# ------------------------------------------------------------- nota e picos
def combinar(sinais: dict) -> np.ndarray:
    pesos = {k: PESOS[k] for k in sinais if k in PESOS}
    soma = sum(pesos.values())
    n = len(next(iter(sinais.values())))
    geral = np.zeros(n)
    for k, w in pesos.items():
        geral += (w / soma) * sinais[k]
    return geral


def achar_picos(geral: np.ndarray, sinais: dict, quantos: int, distancia: int = 30) -> list[dict]:
    """Escolhe os maiores picos da nota suavizada, separados por >= `distancia` s."""
    suave = suavizar(geral, 5)
    escolhidos: list[int] = []
    for i in np.argsort(-suave):
        if all(abs(int(i) - j) >= distancia for j in escolhidos):
            escolhidos.append(int(i))
            if len(escolhidos) == quantos:
                break
    escolhidos.sort(key=lambda i: -suave[i])
    return [
        {
            "t": round(i * PASSO, 1),
            "tempo": formatar_tempo(i * PASSO),
            "nota": round(float(suave[i]), 3),
            **{k: round(float(v[i]), 3) for k, v in sinais.items()},
        }
        for i in escolhidos
    ]


# ---------------------------------------------------------------------- main
def achar_video(pasta_video: Path) -> Path | None:
    if not pasta_video.is_dir():
        return None
    videos = sorted(
        p for p in pasta_video.iterdir() if p.is_file() and p.suffix.lower() in EXTENSOES
    )
    return videos[0] if videos else None


def main() -> int:
    base = Path(__file__).resolve().parent
    ap = argparse.ArgumentParser(description="Passo 4: sinais baratos por janela de tempo.")
    ap.add_argument("--audio", default=base  / "audio" / "audio.mp3")
    ap.add_argument("--transcricao", default=base / "texto" / "transcricao.json")
    ap.add_argument("--video", help="vídeo para detectar cenas (padrão: 1º de video/)")
    ap.add_argument("--saida", default=base / "sinais", help="pasta de saída")
    ap.add_argument("--sem-cenas", action="store_true", help="pula o PySceneDetect")
    ap.add_argument("--limiar-cena", type=float, default=27.0, help="sensibilidade (menor = mais cortes)")
    ap.add_argument("--frame-skip", type=int, default=2, help="pula N frames (maior = mais rápido)")
    ap.add_argument("--picos", type=int, default=40, help="quantos picos candidatos listar")
    ap.add_argument("--forcar", action="store_true", help="refaz também a detecção de cenas")
    args = ap.parse_args()

    audio_path = Path(args.audio)
    saida_dir = Path(args.saida)
    if not audio_path.is_file():
        print(f"Áudio não encontrado: {audio_path}")
        return 1

    # 1) áudio
    print(f"Decodificando {audio_path.name}...", flush=True)
    audio = carregar_audio(audio_path)
    duracao = len(audio) / SR
    n_bins = int(np.ceil(duracao / PASSO))
    print(f"  duração: {formatar_tempo(duracao)} ({n_bins} janelas de {PASSO:g} s)")

    sinais: dict[str, np.ndarray] = {}

    print("Calculando energia e explosões de volume...", flush=True)
    sinais.update(sinais_audio(audio, n_bins))
    del audio

    # 2) fala
    trans_path = Path(args.transcricao)
    if trans_path.is_file():
        print("Calculando densidade de fala...", flush=True)
        with open(trans_path, encoding="utf-8") as f:
            sinais.update(sinais_fala(json.load(f), n_bins))
    else:
        print(f"AVISO: {trans_path} não existe; sinais de fala ignorados (rode o passo 3).")

    # 3) cenas
    cortes: list[float] = []
    if args.sem_cenas:
        print("Cenas: ignoradas (--sem-cenas).")
    else:
        video = Path(args.video) if args.video else achar_video(base / "video")
        if video is None or not video.is_file():
            print("AVISO: vídeo não encontrado; cenas ignoradas (use --video).")
        else:
            cache = saida_dir / "cenas.json"
            parametros = {"video": video.name, "limiar": args.limiar_cena, "frame_skip": args.frame_skip}
            usou_cache = False
            if cache.is_file() and not args.forcar:
                with open(cache, encoding="utf-8") as f:
                    c = json.load(f)
                if c.get("parametros") == parametros:
                    cortes = c["cortes"]
                    usou_cache = True
                    print(f"Cenas: {len(cortes)} cortes (cache).")
            if not usou_cache:
                try:
                    print(f"Detectando cenas em {video.name} (a etapa mais lenta)...", flush=True)
                    t0 = time.time()
                    cortes = detectar_cenas(video, args.limiar_cena, args.frame_skip)
                    print(f"  {len(cortes)} cortes em {formatar_tempo(time.time() - t0)}")
                    salvar_json_atomico({"parametros": parametros, "cortes": cortes}, cache)
                except ImportError:
                    print('AVISO: instale com  pip install "scenedetect[opencv]"  ; cenas ignoradas.')
            if cortes or usou_cache:
                sinais["cenas"] = sinal_cenas(cortes, n_bins)

    # 4) nota geral e picos
    geral = combinar(sinais)
    picos = achar_picos(geral, sinais, args.picos)

    resultado = {
        "audio": audio_path.name,
        "duracao": round(duracao, 3),
        "passo": PASSO,
        "pesos": {k: PESOS[k] for k in sinais if k in PESOS},
        "cortes_cena": cortes,
        "sinais": {k: [round(float(x), 3) for x in v] for k, v in {**sinais, "geral": geral}.items()},
        "picos": picos,
    }
    destino = saida_dir / "sinais.json"
    salvar_json_atomico(resultado, destino)

    print(f"\nSalvo em: {destino}")
    print(f"\nTop {min(15, len(picos))} picos (para conferir de ouvido):")
    print(f"  {'tempo':>8}  {'nota':>5}  " + "  ".join(f"{k[:7]:>7}" for k in sinais))
    for p in picos[:15]:
        print(f"  {p['tempo']:>8}  {p['nota']:5.2f}  " + "  ".join(f"{p[k]:7.2f}" for k in sinais))
    return 0


if __name__ == "__main__":
    sys.exit(main())