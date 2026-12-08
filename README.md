# Editor de Vídeos com IA

Projeto em desenvolvimento para transformar vídeos longos em clipes curtos, identificando trechos promissores por meio de transcrição e análise de áudio e cenas. A proposta é automatizar o trabalho pesado e deixar a seleção final mais rápida e consistente.

> **Status:** pipeline inicial funcional. O projeto já baixa um vídeo, extrai o áudio, gera uma transcrição com timestamps por palavra, calcula sinais para localizar momentos de interesse e avalia visualmente as melhores janelas.

## Progresso

**Pipeline planejado: 70%**

`███████░░░` 7 de 10 etapas do plano concluídas

| Etapa | Status |
|---|---|
| Download do vídeo e extração do áudio | ✅ Implementado |
| Transcrição com timestamps por palavra | ✅ Implementado |
| Análise de sinais de áudio, fala e cenas | ✅ Implementado |
| Geração e classificação de janelas candidatas | ✅ Implementado |
| Avaliação de trechos com LLM local | ✅ Implementado |
| Análise visual das melhores candidatas | ✅ Implementado |
| Ajuste automático dos limites dos cortes | ✅ Implementado |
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
5. **Avaliação com LLM:** envia cada transcrição ao Ollama local e acrescenta ao JSON notas de gancho, surpresa/choque, emoção e clareza fora de contexto, além de um título curto.
6. **Avaliação visual:** seleciona as dez melhores avaliações textuais, extrai cinco frames de cada janela e pede a um modelo multimodal do Ollama notas de expressão, ação, impacto visual e adequação ao formato vertical.
7. **Ajuste dos limites:** move início e fim das finalistas para fronteiras de frase usando os timestamps por palavra e adiciona 0,3 segundo de folga.

As etapas de transcrição e análise salvam resultados em JSON, que podem ser reutilizados para evitar trabalho repetido.

## Tecnologias

- **Python 3.11+**
- **FFmpeg** para decodificar e extrair áudio
- **yt-dlp** para baixar vídeos
- **faster-whisper** para transcrição
- **NumPy** para cálculos de sinais
- **PySceneDetect** para detectar mudanças de cena
- **imageio-ffmpeg** para disponibilizar FFmpeg ao processo de download
- **Ollama** para avaliar localmente as transcrições com uma LLM

## Requisitos

- Python 3.11 ou superior
- FFmpeg instalado e disponível no `PATH`
- Ollama instalado e em execução para a etapa de avaliação com LLM
- Conexão com a internet para baixar um vídeo e, na primeira transcrição, obter o modelo do Whisper

Instale as dependências em um ambiente virtual:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install yt-dlp imageio-ffmpeg faster-whisper numpy "scenedetect[opencv]"
```

Com o Ollama em execução, baixe os dois modelos necessários para as etapas de avaliação:

```powershell
ollama pull qwen3:8b
ollama pull qwen2.5vl:7b
```

- `qwen3:8b`: avaliação textual das janelas candidatas. O modelo da biblioteca oficial tem quantização Q4_K_M e ocupa cerca de 5,2 GB.
- `qwen2.5vl:7b`: avaliação visual dos frames das janelas finalistas.

Confira se ambos foram instalados com `ollama list`. Para usar outro modelo já instalado, passe seu nome com `--modelo` no script correspondente.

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
python .\trabalho\avaliar_janelas.py
python .\trabalho\avaliar_visual.py
python .\trabalho\ajustar_cortes.py
```

Por padrão, a etapa 5 gera 30 janelas de 60 segundos (ajustadas às bordas do vídeo) em `trabalho/cenas/janelas_candidatas.json`. A duração pode ser configurada entre 30 e 90 segundos, e a quantidade entre 20 e 40:

```powershell
python .\trabalho\janelas_candidatas.py --duracao 45 --limite 25
```

A etapa 6 avalia as janelas sequencialmente e grava `avaliacao_llm` em cada candidata no mesmo JSON. Janelas sem transcrição são marcadas como ignoradas e não interrompem as demais avaliações. Ela também roda automaticamente por `main.py` e requer o serviço Ollama disponível em `http://localhost:11434`. Para escolher outro modelo ou endereço:

```powershell
python .\trabalho\avaliar_janelas.py --modelo llama3.1:8b
python .\trabalho\avaliar_janelas.py --ollama http://localhost:11434 --timeout 600
```

O passo 7 seleciona até dez candidatas com as maiores médias nas quatro notas textuais, extrai cinco frames igualmente espaçados e salva `avaliacao_visual` nas finalistas em `janelas_candidatas.json`. As notas visuais cobrem expressão forte, ação, cena chamativa e enquadramento vertical. O contexto do Ollama é configurado em 8192 tokens para comportar as imagens; reduza a quantidade de frames se a memória ficar limitada. Os frames ficam em `trabalho/cenas/frames_visuais/` (já ignorado pelo Git). Para escolher outro modelo, ajustar o contexto ou usar quatro/seis frames:

```powershell
python .\trabalho\avaliar_visual.py --modelo llava:7b --frames 4
python .\trabalho\avaliar_visual.py --contexto 12288
python .\trabalho\avaliar_visual.py --video "C:\caminho\video.mp4" --timeout 600
```

O passo 8 ajusta automaticamente início e fim das finalistas para as fronteiras completas de frase mais próximas, usando a transcrição por palavra e uma folga padrão de 0,3 segundo:

```powershell
python .\trabalho\ajustar_cortes.py
python .\trabalho\ajustar_cortes.py --folga 0.5
python .\trabalho\ajustar_cortes.py --todos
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
│   ├── avaliar_janelas.py    # Pontuação das transcrições via Ollama
│   ├── avaliar_visual.py     # Análise de frames das finalistas via Ollama
│   ├── ajustar_cortes.py     # Ajuste dos limites nas fronteiras de frase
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


## Modelo utilizado
qwen3:8b    500a1f067a9f    5.2 GB 