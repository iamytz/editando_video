import json
import sys
import tempfile
import unittest
from io import BytesIO, StringIO
from pathlib import Path
from unittest.mock import patch

from trabalho.avaliar_janelas import main, pontuar_transcricao, validar_avaliacao


class AvaliarJanelasTests(unittest.TestCase):
    def test_validar_avaliacao_rejeita_nota_fora_da_faixa(self):
        conteudo = json.dumps(
            {
                "gancho": 11,
                "surpresa_choque": 5,
                "emocao": 5,
                "clareza_fora_contexto": 5,
                "titulo": "Momento inesperado",
            }
        )

        with self.assertRaisesRegex(ValueError, "inteiro entre 0 e 10"):
            validar_avaliacao(conteudo)

    def test_pontuar_transcricao_envia_json_e_retorna_avaliacao(self):
        avaliacao = {
            "gancho": 8,
            "surpresa_choque": 7,
            "emocao": 6,
            "clareza_fora_contexto": 9,
            "titulo": "A surpresa no final",
        }
        resposta = BytesIO(
            json.dumps(
                {"message": {"content": json.dumps(avaliacao)}}
            ).encode("utf-8")
        )

        with patch(
            "trabalho.avaliar_janelas.urlopen", return_value=resposta
        ) as abrir:
            resultado = pontuar_transcricao(
                "Aconteceu algo inesperado.", "qwen3:8b", "http://localhost:11434/", 30
            )

        requisicao = abrir.call_args.args[0]
        payload = json.loads(requisicao.data.decode("utf-8"))
        self.assertEqual(requisicao.full_url, "http://localhost:11434/api/chat")
        self.assertEqual(payload["format"], "json")
        self.assertFalse(payload["think"])
        self.assertEqual(payload["model"], "qwen3:8b")
        self.assertEqual(payload["messages"][-1]["content"], "Aconteceu algo inesperado.")
        self.assertEqual(resultado, avaliacao)

    def test_pontuar_transcricao_nao_envia_transcricao_vazia(self):
        with self.assertRaisesRegex(ValueError, "não contém transcrição"):
            pontuar_transcricao("  ", "qwen3:8b", "http://localhost:11434", 30)

    def test_main_salva_avaliacao_em_cada_candidata(self):
        avaliacao = {
            "gancho": 8,
            "surpresa_choque": 7,
            "emocao": 6,
            "clareza_fora_contexto": 9,
            "titulo": "A surpresa no final",
        }
        with tempfile.TemporaryDirectory() as diretorio:
            caminho = Path(diretorio) / "janelas.json"
            caminho.write_text(
                json.dumps(
                    {
                        "candidatas": [
                            {"id": "candidata_001", "transcricao": "Primeiro trecho"},
                            {"id": "candidata_002", "transcricao": "Segundo trecho"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            argumentos = ["avaliar_janelas.py", "--arquivo", str(caminho)]
            with (
                patch.object(sys, "argv", argumentos),
                patch(
                    "trabalho.avaliar_janelas.pontuar_transcricao",
                    return_value=avaliacao,
                ),
                patch("sys.stdout", new_callable=StringIO),
            ):
                self.assertEqual(main(), 0)

            resultado = json.loads(caminho.read_text(encoding="utf-8"))

        self.assertEqual(len(resultado["candidatas"]), 2)
        esperado = {**avaliacao, "modelo": "qwen3:8b"}
        self.assertEqual(resultado["candidatas"][0]["avaliacao_llm"], esperado)
        self.assertEqual(resultado["candidatas"][1]["avaliacao_llm"], esperado)

    def test_main_ignora_transcricao_vazia_e_continua_avaliando(self):
        avaliacao = {
            "gancho": 8,
            "surpresa_choque": 7,
            "emocao": 6,
            "clareza_fora_contexto": 9,
            "titulo": "A surpresa no final",
        }
        with tempfile.TemporaryDirectory() as diretorio:
            caminho = Path(diretorio) / "janelas.json"
            caminho.write_text(
                json.dumps(
                    {
                        "candidatas": [
                            {"id": "candidata_001", "transcricao": "Primeiro trecho"},
                            {"id": "candidata_002", "transcricao": "  "},
                            {"id": "candidata_003", "transcricao": "Terceiro trecho"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            argumentos = ["avaliar_janelas.py", "--arquivo", str(caminho)]
            with (
                patch.object(sys, "argv", argumentos),
                patch(
                    "trabalho.avaliar_janelas.pontuar_transcricao",
                    return_value=avaliacao,
                ) as pontuar,
                patch("sys.stdout", new_callable=StringIO),
                patch("sys.stderr", new_callable=StringIO),
            ):
                self.assertEqual(main(), 0)

            resultado = json.loads(caminho.read_text(encoding="utf-8"))

        self.assertEqual(pontuar.call_count, 2)
        self.assertEqual(
            resultado["candidatas"][1]["avaliacao_llm"],
            {
                "status": "ignorada",
                "motivo": "janela sem transcrição",
                "modelo": "qwen3:8b",
            },
        )
        self.assertEqual(
            resultado["candidatas"][2]["avaliacao_llm"],
            {**avaliacao, "modelo": "qwen3:8b"},
        )


if __name__ == "__main__":
    unittest.main()
