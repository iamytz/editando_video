import subprocess
import sys
from pathlib import Path


def main() -> int:
    pasta_base = Path(__file__).resolve().parent
    scripts = (
        pasta_base / "trabalho" / "download_video.py",
        pasta_base / "trabalho" / "trasncrever_audio.py",
        pasta_base / "trabalho" / "sinais_baratos.py",
        pasta_base / "trabalho" / "janelas_candidatas.py",
        pasta_base / "trabalho" / "avaliar_janelas.py",
        pasta_base / "trabalho" / "avaliar_visual.py",
        pasta_base / "trabalho" / "ajustar_cortes.py",
    )

    for script in scripts:
        if not script.is_file():
            print(f"Arquivo não encontrado: {script}", file=sys.stderr)
            return 1

        print(f"\nExecutando {script.name}...", flush=True)
        resultado = subprocess.run([sys.executable, str(script)], cwd=pasta_base)
        if resultado.returncode != 0:
            print(
                f"{script.name} terminou com código {resultado.returncode}; "
                "a próxima etapa não será executada.",
                file=sys.stderr,
            )
            return resultado.returncode

    print("\nFluxo concluído com sucesso.")
    return 0


if __name__ == "__main__":
    sys.exit(main())