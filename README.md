# Editor de Vídeos com IA

Projeto em desenvolvimento para transformar vídeos longos em clipes curtos, identificando trechos promissores por meio de transcrição e análise de áudio e cenas. A proposta é automatizar o trabalho pesado e deixar a seleção final mais rápida e consistente.

> **Status:** pipeline inicial funcional. O projeto já baixa um vídeo, extrai o áudio, gera uma transcrição com timestamps por palavra e calcula sinais para localizar momentos de interesse.

## Progresso

**Pipeline planejado: 40%**

`████░░░░░░` 4 de 10 etapas do plano concluídas

| Etapa | Status |
|---|---|
| Download do vídeo e extração do áudio | ✅ Implementado |
| Transcrição com timestamps por palavra | ✅ Implementado |
| Análise de sinais de áudio, fala e cenas | ✅ Implementado |
| Geração e classificação de janelas candidatas | ✅ Implementado |
| Avaliação de trechos com LLM local | ⬜ Planejado |
| Análise visual das melhores candidatas | ⬜ Planejado |
| Ajuste automático dos limites dos cortes | ⬜ Planejado |
| Edição vertical com legendas e normalização | ⬜ Planejado |
| Processamento em lote com retomada de tarefas | ⬜ Planejado |
| Relatório dos clipes e respectivas pontuações | ⬜ Planejado |

O download é uma etapa auxiliar e não está incluído na contagem das dez etapas do plano.

## Como funciona hoje

Ao executar `main.py`, o programa roda sequencialmente:

1. **Download e áudio:** solicita um link, baixa o vídeo e extrai sua faixa de áudio.
2. **Transcrição:** usa `faster-whisper` para produzir segmentos e timestamps por palavra.
3. **Análise de sinais:** calcula indicadores de energia, explosões de volume, ritmo e densidade da fala e cortes de cena. Combina os indicadores disponíveis e salva os picos candidatos para inspeção.
4. **Janelas candidatas:** cria janelas centradas nos picos, classifica-as pela média dos sinais e pela nota do pico, e inclui a transcrição correspondente. Se houver menos de 20 picos, complementa a seleção com os melhores pontos ainda não cobertos do sinal geral.

As etapas de transcrição e análise salvam resultados em JSON, que podem ser reutilizados para evitar trabalho repetido.

## Tecnologias

- **Python 3.11+**
- **FFmpeg** para decodificar e extrair áudio
- **yt-dlp** para baixar vídeos
- **faster-whisper** para transcrição
- **NumPy** para cálculos de sinais
- **PySceneDetect** para detectar mudanças de cena
- **imageio-ffmpeg** para disponibilizar FFmpeg ao processo de download

O uso de Ollama e modelos de linguagem ou visão faz parte da proposta futura; ainda não é necessário para executar o pipeline atual.

## Requisitos

- Python 3.11 ou superior
- FFmpeg instalado e disponível no `PATH`
- Conexão com a internet para baixar um vídeo e, na primeira transcrição, obter o modelo do Whisper

Instale as dependências em um ambiente virtual:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install yt-dlp imageio-ffmpeg faster-whisper numpy "scenedetect[opencv]"
```

## Como executar

Com o ambiente virtual ativado e o FFmpeg instalado:

```powershell
python main.py
```

Informe o link do vídeo quando solicitado. O fluxo interrompe a execução se uma etapa retornar erro.

### Executar etapas individualmente

Os scripts também podem ser chamados separadamente a partir da raiz do projeto:

```powershell
python .\trabalho\download_video.py
python .\trabalho\trasncrever_audio.py
python .\trabalho\sinais_baratos.py
python .\trabalho\janelas_candidatas.py
```

Por padrão, a etapa 5 gera 30 janelas de 60 segundos (ajustadas às bordas do vídeo) em `trabalho/cenas/janelas_candidatas.json`. A duração pode ser configurada entre 30 e 90 segundos, e a quantidade entre 20 e 40:

```powershell
python .\trabalho\janelas_candidatas.py --duracao 45 --limite 25
```

Opções úteis da transcrição:

```powershell
python .\trabalho\trasncrever_audio.py --modelo small --idioma pt
python .\trabalho\trasncrever_audio.py --audio "C:\caminho\audio.mp3" --forcar
```

Opções úteis da análise:

```powershell
python .\trabalho\sinais_baratos.py --sem-cenas
python .\trabalho\sinais_baratos.py --picos 60
python .\trabalho\sinais_baratos.py --video "C:\caminho\video.mp4"
```

Consulte `--help` nos scripts de transcrição e análise para ver as opções disponíveis.

## Estrutura do projeto

```text
.
├── entrada/                  # Reservada para vídeos de entrada em lote
├── saida/                    # Reservada para clipes e relatórios finais
├── trabalho/
│   ├── download_video.py     # Download do vídeo e extração do áudio
│   ├── trasncrever_audio.py  # Transcrição com timestamps por palavra
│   ├── sinais_baratos.py     # Análise de áudio, fala e cenas
│   ├── janelas_candidatas.py # Geração das janelas para avaliação
│   ├── video/                # Vídeo de trabalho (gerado)
│   ├── audio/                # Áudio extraído (gerado)
│   ├── texto/                # Transcrição JSON (gerada)
│   ├── sinais/               # Sinais, picos e cache de cenas (gerados)
│   └── cenas/                # Janelas candidatas geradas
├── ideia_principal.md        # Visão do pipeline completo
└── main.py                   # Orquestra as etapas atuais
```

Os diretórios `entrada/` e `saida/` já existem, mas o fluxo atual ainda não os utiliza. Os artefatos intermediários são escritos em `trabalho/`; as janelas candidatas ficam em `trabalho/cenas/`.

## Próximas funcionalidades

- Classificar os trechos pela força do gancho, emoção, surpresa e clareza usando uma LLM local via Ollama.
- Analisar alguns frames dos melhores trechos com um modelo de visão.
- Refinar início e fim dos cortes usando os timestamps da transcrição.
- Exportar clipes verticais em 9:16, com áudio normalizado e legendas.
- Processar vários vídeos, retomando automaticamente tarefas já concluídas.
- Gerar um relatório com timestamps, notas e justificativas dos trechos selecionados.
- Remover caminhos absolutos do código e documentar as dependências em um arquivo de requisitos.

## Limitações conhecidas

- O download atual grava em um caminho absoluto configurado no script; pode ser necessário ajustar esse caminho em outra máquina.
- Os sinais e picos ajudam a localizar momentos interessantes, mas ainda não produzem clipes automaticamente.
- A detecção de cenas é opcional; sem PySceneDetect, os demais sinais continuam disponíveis.
- O pipeline processa um vídeo por execução e ainda não possui fila, retomada geral ou relatório final.

## Referência

O plano detalhado das etapas e decisões técnicas está em [`ideia_principal.md`](./ideia_principal.md).