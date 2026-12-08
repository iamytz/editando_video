import json
import subprocess
import sys
import tempfile
import unittest
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

from trabalho.avaliar_visual import (
    main,
    selecionar_finalistas,
    validar_avaliacao_visual,
)


class AvaliarVisualTests(unittest.TestCase):
    def test_selecionar_finalistas_ordena_notas_e_ignora_sem_avaliacao(self):
        candidatas = [
            {
                "id": f"candidata_{indice:03d}",
                "avaliacao_llm": {
                    "gancho": indice,
                    "surpresa_choque": indice,
                    "emocao": indice,
                    "clareza_fora_contexto": indice,
                },
            }
            for indice in range(0, 11)
        ]
        candidatas.append(
            {
                "id": "candidata_ignorada",
                "avaliacao_llm": {"status": "ignorada"},
            }
        )

        finalistas = selecionar_finalistas(candidatas)

        self.assertEqual(len(finalistas), 10)
        self.assertEqual(
            [candidata["id"] for _, candidata, _ in finalistas],
            [f"candidata_{indice:03d}" for indice in range(10, 0, -1)],
        )

    def test_validar_avaliacao_visual_rejeita_nota_invalida(self):
        with self.assertRaisesRegex(ValueError, "inteiro entre 0 e 10"):
            validar_avaliacao_visual(
                json.dumps(
                    {
                        "expressao_forte": True,
                        "acao": 5,
                        "cena_chamativa": 5,
                        "enquadramento_vertical": 5,
                        "observacao": "Ação visível.",
                    }
                )
            )

    def test_main_extrai_frames_e_salva_avaliacao_das_finalistas(self):
        avaliacao_visual = {
            "expressao_forte": 8,
            "acao": 7,
            "cena_chamativa": 9,
            "enquadramento_vertical": 6,
            "observacao": "A pessoa está centralizada e em ação.",
        }
        payloads = []

        def simular_ffmpeg(comando, capture_output, text):
            Path(comando[-1]).write_bytes(b"frame")
            return subprocess.CompletedProcess(comando, 0, "", "")

        def simular_ollama(requisicao, timeout):
            payloads.append(json.loads(requisicao.data.decode("utf-8")))
            resposta = {
                "message": {"content": json.dumps(avaliacao_visual)}
            }
            return BytesIO(json.dumps(resposta).encode("utf-8"))

        with tempfile.TemporaryDirectory() as diretorio:
            pasta = Path(diretorio)
            video = pasta / "video.mp4"
            video.write_bytes(b"video")
            caminho_json = pasta / "janelas.json"
            caminho_json.write_text(
                json.dumps(
                    {
                        "candidatas": [
                            {
                                "id": "candidata_001",
                                "inicio": 0,
                                "fim": 60,
                                "avaliacao_llm": {
                                    "gancho": 7,
                                    "surpresa_choque": 7,
                                    "emocao": 7,
                                    "clareza_fora_contexto": 7,
                                },
                            },
                            {
                                "id": "candidata_002",
                                "inicio": 60,
                                "fim": 120,
                                "avaliacao_llm": {
                                    "gancho": 9,
                                    "surpresa_choque": 9,
                                    "emocao": 9,
                                    "clareza_fora_contexto": 9,
                                },
                            },
                            {
                                "id": "candidata_003",
                                "inicio": 120,
                                "fim": 180,
                                "avaliacao_llm": {"status": "ignorada"},
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            argumentos = [
                "avaliar_visual.py",
                "--arquivo",
                str(caminho_json),
                "--video",
                str(video),
                "--frames-dir",
                str(pasta / "frames"),
                "--frames",
                "4",
            ]
            with (
                patch.object(sys, "argv", argumentos),
                patch("trabalho.avaliar_visual.subprocess.run", side_effect=simular_ffmpeg),
                patch("trabalho.avaliar_visual.urlopen", side_effect=simular_ollama),
                patch("sys.stdout", new_callable=StringIO),
            ):
                self.assertEqual(main(), 0)

            resultado = json.loads(caminho_json.read_text(encoding="utf-8"))

        primeira, segunda = resultado["candidatas"][:2]
        self.assertEqual(
            primeira["avaliacao_visual"]["posicao_finalista"],
            2,
        )
        self.assertEqual(
            segunda["avaliacao_visual"]["posicao_finalista"],
            1,
        )
        self.assertEqual(
            segunda["avaliacao_visual"]["nota_texto_media"],
            9,
        )
        self.assertEqual(
            segunda["avaliacao_visual"]["expressao_forte"],
            8,
        )
        self.assertEqual(len(segunda["avaliacao_visual"]["frames"]), 4)
        self.assertEqual(len(payloads), 2)
        self.assertEqual(len(payloads[0]["messages"][0]["images"]), 4)
        self.assertEqual(payloads[0]["model"], "qwen2.5vl:7b")
        self.assertEqual(payloads[0]["options"]["num_ctx"], 8192)
        self.assertEqual(
            payloads[0]["format"]["properties"]["observacao"]["maxLength"],
            300,
        )


if __name__ == "__main__":
    unittest.main()
