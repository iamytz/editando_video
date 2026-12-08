import json
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from trabalho.ajustar_cortes import ajustar_candidatas, extrair_fases


class AjustarCortesTests(unittest.TestCase):
    def test_extrair_fases_usa_pontuacao_e_limites(self):
        transcricao = {
            "segmentos": [
                {
                    "inicio": 10,
                    "fim": 14,
                    "texto": "Primeira frase.",
                    "palavras": [
                        {"palavra": "Primeira", "inicio": 10.0, "fim": 10.5},
                        {"palavra": "frase.", "inicio": 11.0, "fim": 12.0},
                        {"palavra": "Segunda", "inicio": 12.2, "fim": 12.8},
                        {"palavra": "frase!", "inicio": 13.0, "fim": 13.5},
                    ],
                }
            ]
        }

        frases = extrair_fases(transcricao)

        self.assertEqual(
            [(frase["inicio"], frase["fim"], frase["texto"]) for frase in frases],
            [
                (10.0, 12.0, "Primeira frase."),
                (12.2, 13.5, "Segunda frase!"),
            ],
        )

    def test_ajustar_candidatas_modifica_somente_finalistas_por_padrao(self):
        candidatas = {
            "duracao_video": 30,
            "candidatas": [
                {
                    "id": "top",
                    "inicio": 5.2,
                    "fim": 9.0,
                    "avaliacao_visual": {"posicao_finalista": 1},
                },
                {
                    "id": "comum",
                    "inicio": 15.0,
                    "fim": 20.0,
                },
            ],
        }
        transcricao = {
            "segmentos": [
                {
                    "inicio": 5.0,
                    "fim": 10.0,
                    "texto": "Texto completo.",
                    "palavras": [
                        {"palavra": "Texto", "inicio": 5.0, "fim": 6.0},
                        {"palavra": "completo.", "inicio": 8.0, "fim": 9.5},
                    ],
                },
                {
                    "inicio": 15.0,
                    "fim": 20.0,
                    "texto": "Outra frase.",
                    "palavras": [
                        {"palavra": "Outra", "inicio": 15.0, "fim": 16.0},
                        {"palavra": "frase.", "inicio": 18.0, "fim": 19.0},
                    ],
                },
            ]
        }

        resultado = ajustar_candidatas(candidatas, transcricao)

        top = resultado["candidatas"][0]
        comum = resultado["candidatas"][1]
        self.assertEqual(top["inicio_original"], 5.2)
        self.assertEqual(top["fim_original"], 9.0)
        self.assertEqual(top["inicio"], 4.7)
        self.assertEqual(top["fim"], 9.8)
        self.assertEqual(top["ajuste_corte"]["inicio_fronteira_frase"], True)
        self.assertNotIn("ajuste_corte", comum)
        self.assertEqual(resultado["total_candidatas_ajustadas"], 1)

    def test_main_salva_ajustes_e_mostra_saida(self):
        with tempfile.TemporaryDirectory() as diretorio:
            pasta = Path(diretorio)
            candidatas = pasta / "janelas.json"
            transcricao = pasta / "transcricao.json"
            candidatas.write_text(
                json.dumps(
                    {
                        "duracao_video": 12,
                        "candidatas": [
                            {
                                "id": "top",
                                "inicio": 2,
                                "fim": 8,
                                "avaliacao_visual": {},
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            transcricao.write_text(
                json.dumps(
                    {
                        "segmentos": [
                            {
                                "inicio": 1,
                                "fim": 9,
                                "palavras": [
                                    {"palavra": "Gancho", "inicio": 1.0, "fim": 2.0},
                                    {"palavra": "forte.", "inicio": 3.0, "fim": 4.0},
                                    {"palavra": "Fecho", "inicio": 7.0, "fim": 8.0},
                                    {"palavra": "final.", "inicio": 8.0, "fim": 9.0},
                                ],
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            argumentos = [
                "ajustar_cortes.py",
                "--arquivo",
                str(candidatas),
                "--transcricao",
                str(transcricao),
            ]
            with (
                patch.object(sys, "argv", argumentos),
                patch("sys.stdout", new_callable=StringIO),
            ):
                from trabalho.ajustar_cortes import main

                self.assertEqual(main(), 0)

            resultado = json.loads(candidatas.read_text(encoding="utf-8"))

        candidata = resultado["candidatas"][0]
        self.assertEqual(candidata["inicio"], 0.7)
        self.assertEqual(candidata["fim"], 9.3)
        self.assertIn("Gancho forte.", candidata["ajuste_corte"]["texto_ajustado"])


if __name__ == "__main__":
    sys.exit(unittest.main())
