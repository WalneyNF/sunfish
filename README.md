# Sunfish — motor de xadrez em Python

Fork de [thomasahle/sunfish](https://github.com/thomasahle/sunfish), mantido para estudo, experimentação e desenvolvimento de motores de xadrez.

**Idioma desta documentação:** português (Brasil). O código-fonte e os nomes técnicos permanecem em inglês para preservar compatibilidade com o projeto original.

## Manuais em HTML

A documentação prática do projeto está organizada na pasta [`manuais/`](manuais/index.html). Abra o [índice dos manuais](manuais/index.html) para consultar os guias de:

- Biblioteca PGN, filtros avançados e criação de datasets;
- preparação de posições com Stockfish e treinamento NNUE;
- configuração do motor e seleção de redes pelo `EvalFile` no Arena Chess GUI 3.5;
- arquitetura neural, pesos, forward pass e backpropagation;
- diagnóstico, validação e boas práticas experimentais.


## O que é o Sunfish?

Sunfish é um motor de xadrez pequeno, escrito em Python, que se comunica por meio do protocolo **UCI (Universal Chess Interface)**. Isso permite utilizá-lo em interfaces como Arena Chess GUI, Cute Chess, PyChess e BanksiaGUI.

O repositório contém duas implementações principais:

| Variante | Avaliação | Uso |
|---|---|---|
| Sunfish clássico | Tabelas posicionais (PST) e busca | Estudo do motor original e testes de busca |
| Sunfish NNUE 4K | Avaliação clássica + rede neural residual quantizada | Experimentos com avaliação neural |

A variante NNUE está em `nnue_4k/`. Ela utiliza uma rede 768 → N → 1, cuja saída residual complementa a avaliação clássica. O arquivo de pesos distribuído é `.sfnn`.

> **Importante sobre “4K”:** o nome identifica a linha experimental de compactação. No estado documentado neste repositório, o motor compactado fica na faixa de alguns KB, mas a rede NNUE distribuída tem vários MB. Portanto, motor + pesos **não** cabem juntos no limite de 4.096 bytes. Não confunda o artefato compacto do motor clássico com a variante NNUE completa.

## Requisitos

- Windows 10/11 ou Linux.
- Python 3.10 ou superior.
- Para a interface UCI avançada e integração com GUIs: dependência `chess==1.9.4`.
- Para treinamento: PyTorch, utilitário de linha de comando `zstd` e um conjunto de avaliações Stockfish no formato JSONL comprimido com Zstandard (`.jsonl.zst`).

O motor Python não é um programa C/C++: não há compilação nativa obrigatória. O GitHub Actions executa testes, valida o protocolo e empacota os arquivos para distribuição.

## Usar no Arena Chess GUI 3.5 (Windows)

A maneira recomendada é usar a variante Python completa, não o pequeno artefato shell da competição 4K. A versão completa utiliza o driver UCI do projeto, que oferece suporte a posições FEN e aos comandos necessários para uma GUI de xadrez.

### 1. Baixar o pacote pronto

1. Abra a aba **Actions** deste repositório.
2. Selecione a execução mais recente de **Windows — pacote para Arena 3.5** que terminou com sucesso.
3. Na seção **Artifacts**, baixe `Sunfish-NNUE-Arena-Windows`.
4. Extraia o ZIP em uma pasta simples, por exemplo `D:\\Engines\\Sunfish-NNUE`.

O pacote inclui o motor, o driver UCI, a rede `net128.sfnn` e o arquivo de inicialização. O Python precisa estar instalado no computador; o pacote não é um executável nativo `.exe`.

### 2. Instalar a dependência

Abra o Prompt de Comando na pasta extraída e execute:

```bat
python -m pip install chess==1.9.4
```

Se o comando `python` não funcionar, instale o Python 3.10+ e marque a opção **Add Python to PATH** durante a instalação.

### 3. Testar antes de abrir o Arena

Execute:

```bat
arena_sunfish_nnue.bat
```

O motor deve permanecer aguardando comandos UCI. Para encerrar esse teste manual, digite `quit`.

Também é possível executar um teste automático pelo Prompt:

```bat
python -c "import subprocess; p=subprocess.run(['cmd','/c','arena_sunfish_nnue.bat'],input=b'uci\\nisready\\nposition startpos\\ngo movetime 1000\\nquit\\n',capture_output=True,timeout=30); print(p.stdout.decode(errors='replace')); print(p.stderr.decode(errors='replace')); assert b'uciok' in p.stdout and b'readyok' in p.stdout and b'bestmove' in p.stdout"
```

### 4. Cadastrar no Arena 3.5

1. Abra o Arena Chess GUI.
2. Entre em **Engines → Install New Engine** (o nome pode variar conforme o idioma).
3. Selecione o arquivo `arena_sunfish_nnue.bat` que veio no pacote.
4. Escolha o protocolo **UCI**.
5. Conclua a instalação e selecione o Sunfish NNUE na lista de motores.
6. Inicie uma partida de teste.

Se a sua instalação do Arena não iniciar arquivos BAT diretamente, cadastre:

- **Programa:** `C:\\Windows\\System32\\cmd.exe`
- **Parâmetros:** `/c "D:\\Engines\\Sunfish-NNUE\\arena_sunfish_nnue.bat"`

Ajuste o caminho para a pasta em que você extraiu o ZIP.

### 5. Qual arquivo devo escolher?

| Arquivo | Finalidade |
|---|---|
| `arena_sunfish_nnue.bat` | Inicializa a variante NNUE com a rede incluída |
| `nnue_4k\\sunfish_nnue.py` | Código do motor NNUE |
| `nnue_4k\\packed\\net128.sfnn` | Pesos neurais usados pelo motor |
| `sunfish.py` | Motor clássico |

**Não cadastre `tools/build/pack.sh`, `.sh` ou o artefato TCEC 4K no Arena do Windows.** Esses arquivos são voltados ao ambiente Unix/competição e a variante compactada tem um UCI reduzido, sem suporte a FEN. Para Arena, use o BAT da distribuição Windows.

Guia completo: [docs/ARENA_35_WINDOWS.md](docs/ARENA_35_WINDOWS.md).

## Como a rede NNUE é treinada?

O treinamento não consiste em alimentar o programa com PGNs diretamente. O treinador atual aprende a partir de posições com avaliações de referência do Stockfish, fornecidas em um dump JSONL comprimido com Zstandard.

Fluxo:

1. Obter um conjunto de avaliações Stockfish em formato compatível (`.jsonl.zst`).
2. Preparar o ambiente Python, PyTorch e o comando `zstd`.
3. Executar `nnue_4k/packed/train_packed.py` para ajustar os pesos.
4. Converter o modelo de treinamento para o formato de inferência `.sfnn`.
5. Executar a bateria de verificação.
6. Comparar o novo modelo contra o anterior em partidas controladas, com as mesmas condições.

A rede aprende um **resíduo de avaliação** em relação às tabelas posicionais do Sunfish. O treinamento usa avaliações Stockfish como alvo; isso é aprendizado supervisionado por avaliações, não treinamento por reforço jogando partidas.

### Ambiente de treinamento no Windows

Instale PyTorch para CPU seguindo a página oficial: [Instalação do PyTorch](https://pytorch.org/get-started/locally/). Depois instale as dependências Python:

```bat
python -m pip install chess==1.9.4
```

Instale também o executável de linha de comando `zstd` para Windows e adicione a pasta que contém `zstd.exe` ao PATH. O script de treinamento chama `zstd -d -c`; instalar somente um pacote Python chamado `zstandard` não substitui esse executável.

### Exemplo inicial de treinamento

Coloque o arquivo de dados compatível na raiz do repositório, com o nome `eval_slice.jsonl.zst`. A partir da raiz:

```bat
python nnue_4k\\packed\\train_packed.py --data eval_slice.jsonl.zst --N 128 --kb 1 --epochs 3 --batch 1024 --limit 1000000 --losspow 2.6 --factor 1 --cache cache_teste.pkl --out net_teste.pickle
```

Este é um **experimento pequeno para validar o ambiente**, não uma configuração de força de torneio. Ele pode consumir bastante memória, especialmente ao carregar as posições em tensores. Comece com um milhão de posições e monitore RAM e tempo.

Depois que o treinamento terminar:

```bat
python nnue_4k\\packed\\build_ext.py net_teste.pickle net_teste.sfnn
python nnue_4k\\packed\\verify.py nnue_4k\\sunfish_nnue.py net_teste.sfnn 60 10
python nnue_4k\\packed\\shapecheck.py nnue_4k\\sunfish_nnue.py net_teste.sfnn
```

O modelo só deve ser considerado candidato depois que a conversão e as verificações forem concluídas. Em seguida, faça partidas de teste contra a rede anterior e contra motores de referência. Uma loss de validação menor, isoladamente, não comprova aumento de Elo.

**Sobre PGN:** suas partidas PGN podem ser aproveitadas, mas precisam passar por uma etapa adicional: extrair posições, avaliá-las com Stockfish e convertê-las para o formato de dados que o treinador espera. O script atual não lê PGN diretamente.

O guia detalhado, incluindo os parâmetros do treinamento e cuidados com os dados, está em [nnue_4k/README.md](nnue_4k/README.md).

## Modificar o motor

- `sunfish.py`: implementação clássica, busca, protocolo básico e avaliação PST.
- `nnue_4k/sunfish_nnue.py`: implementação NNUE e integração dos pesos.
- `nnue_4k/packed/train_packed.py`: arquitetura e rotina de treinamento.
- `nnue_4k/packed/pnet.py`: construção, quantização e representação dos pesos.
- `nnue_4k/packed/verify.py`: verificações de consistência da rede.
- `sunfish_ui/uci.py`: driver UCI avançado usado pelas interfaces gráficas.

Preserve os arquivos originais ao experimentar. Crie uma cópia de pesos com outro nome e valide cada alteração antes de substituir a rede distribuída.

## GitHub Actions

O workflow **Windows — pacote para Arena 3.5**:

- roda em Windows hospedado pelo GitHub;
- instala Python;
- executa um teste UCI da variante NNUE;
- monta um ZIP com o motor, o driver, a rede e o BAT;
- publica o ZIP como artefato da execução.

O workflow não transforma o Python em um `.exe` nativo. Ele prepara uma distribuição Windows pronta para ser executada com Python instalado. O workflow de Release existente também mantém os artefatos de distribuição já definidos pelo projeto.

## Testes locais

Instale as dependências de desenvolvimento e execute:

```bash
python -m pip install chess==1.9.4 pytest flake8
python -m pytest
```

Para verificar especificamente a rede NNUE distribuída:

```bash
python nnue_4k/packed/verify.py nnue_4k/sunfish_nnue.py nnue_4k/packed/net128.sfnn 60 10
```

## Limitações conhecidas

- O Sunfish não implementa a regra de empate por 50 lances.
- O artefato TCEC compacto da variante NNUE não aceita posições FEN; use a variante completa para Arena e testes com livros EPD/FEN.
- O treinador atual usa avaliações Stockfish em JSONL/Zstandard; não importa PGN diretamente.
- A rede distribuída e o motor compacto não formam, atualmente, um pacote total de 4.096 bytes.

## Créditos e licença

Fork de [Thomas Ahle / Sunfish](https://github.com/thomasahle/sunfish). Licença GNU GPL v3. Consulte [LICENSE.md](LICENSE.md).

## Laboratório visual de redes neurais (Windows)

O primeiro módulo didático do **Sunfish Neural Studio** permite visualizar uma rede pequena e interativa, alterar entradas, pesos e bias e observar o cálculo forward pass em tempo real. Esta tela é educacional: ainda não carrega nem modifica os pesos NNUE reais do motor.

1. Baixe ou atualize o repositório.
2. Execute `start_neural_studio.bat` na raiz.
3. O navegador abrirá em `http://127.0.0.1:8765`.
4. Para encerrar, feche a janela do Prompt de Comando.

O módulo didático é acompanhado por um inspetor de contribuições compactadas, um fluxo local de preparação/treinamento com PGNs e um laboratório de pesos float para forward pass e backpropagation. Os experimentos ficam separados da rede usada pelo Arena.

### Inspecionar a rede NNUE usada pelo motor

O módulo `NNUE Weights Explorer` mostra contribuições das lanes compactadas por peça e casa. Ele não apresenta os pesos float originais da matriz de treinamento: o formato `.sfnn` já contém tabelas quantizadas/empacotadas para execução rápida.

1. Execute `export_nnue_inspection.bat` na raiz do repositório.
2. Informe o caminho completo de um arquivo `.sfnn` confiável (por exemplo, a rede distribuída no projeto).
3. O script gera `neural_studio/nnue-inspection.json`.
4. A página `neural_studio/nnue_weights.html` será aberta. Carregue o JSON gerado no seletor de arquivo.
5. Escolha a peça e o índice da lane para ver o mapa de contribuição nas 64 casas.

Por segurança, o exportador aceita somente `.sfnn`; não carrega arquivos `.pickle`, que podem executar código ao serem desserializados. Para redes com buckets, `--bucket-pair` pode ser usado diretamente no script para selecionar um par de buckets.

## Treinar a NNUE com suas próprias partidas PGN

O fluxo Treinar PGN prepara posições de partidas escolhidas pelo usuário, avalia cada posição com Stockfish e treina uma nova rede NNUE. A rede original distribuída no projeto não é sobrescrita.

### Requisitos
- Python 3.10 ou superior.
- PyTorch para CPU: python -m pip install torch --index-url https://download.pytorch.org/whl/cpu.
- Biblioteca de xadrez: python -m pip install chess==1.9.4.
- Executável zstd.exe no PATH.
- Executável Stockfish para Windows.

### Como executar
1. Extraia o ZIP atualizado do repositório.
2. Execute treinar_pgn.bat.
3. Informe um arquivo PGN ou uma pasta com PGNs.
4. Informe o caminho completo do stockfish.exe.
5. Escolha profundidade, limite de posições, épocas, threads e nome do experimento.
6. Acompanhe a extração e avaliação das posições no console.
7. Durante o treinamento, acompanhe loss de treino, validação, MAE em centipawns e saturação por época.
8. A rede compactada estará em training_runs\NOME\network.sfnn. Para testar sem substituir a rede original, execute arena_test_network.bat e informe esse caminho.

Cada experimento mantém seus próprios dados, cache, log, pesos intermediários e rede final. Não substitua nnue_4k\packed\net128.sfnn antes de testar a nova rede em partidas.

### Acompanhar o treinamento
Execute abrir_training_monitor.bat e carregue training_runs\NOME\telemetry\metrics.json. O monitor mostra curvas de loss, MAE, tabela por época e histograma/amostra dos pesos da matriz E exportados pelo treinamento.

### Como funciona o aprendizado com PGN
- O PGN fornece as posições das partidas selecionadas.
- O Stockfish calcula uma avaliação de referência para cada posição.
- O treinador ajusta os pesos da NNUE para aproximar essas avaliações, usando a loss de validação para selecionar a melhor época.
- Isso é aprendizado supervisionado por avaliação. Não é, por si só, imitação dos lances do jogador nem aprendizado por reforço.
- O treinador atual começa uma nova rede com inicialização aleatória; este fluxo não faz fine-tuning de uma rede .sfnn existente.

Configuração inicial recomendada para CPU: profundidade 8–10, até 20.000 posições, 3–5 épocas, batch 256 e 2 threads. Primeiro valide o processo com uma coleção pequena. A avaliação Stockfish de cada posição pode levar bastante tempo; profundidade e quantidade de posições aumentam diretamente o custo.
### Inspecionar o forward pass e a backpropagation com pesos reais
O treinamento também exporta training_runs\NOME\trained-network.json, contendo a matriz float E, bias, pesos de saída e tabelas PST. Execute abrir_training_monitor.bat e acesse http://127.0.0.1:8765/real_network_lab.html. Carregue esse JSON, informe uma FEN e a avaliação-alvo Stockfish em centipawns e clique em Executar forward + backprop.
O laboratório calcula as ativações reais dos neurônios, a avaliação PST + resíduo NNUE, a loss e gradientes de um exemplo para E, bias e v. Ele não atualiza pesos; quem realiza as atualizações é o train_packed.py. O exportador usa pickle gerado localmente pelo próprio treinamento: nunca forneça a ele um pickle baixado de origem desconhecida.

## Biblioteca permanente de partidas PGN (SQLite)

O módulo **Biblioteca de partidas** mantém um acervo local independente do motor e dos pesos NNUE. A importação não seleciona jogadores, resultados, datas nem limites de partidas: ela percorre todos os arquivos PGN da pasta (incluindo subpastas), um PGN individual ou todos os membros `.pgn` de um ZIP.

### Iniciar no Windows

1. Extraia/atualize o repositório.
2. Execute `abrir_biblioteca_pgn.bat`.
3. Informe o caminho completo de uma pasta com seus PGNs, de um arquivo `.pgn` ou de um `.zip`.
4. Clique em **Importar tudo**. A interface informa o andamento por arquivo; o console também mostra contagens durante a leitura.
5. Use os filtros depois da importação para pesquisar e preparar a seleção de treinamento.

O banco padrão é `chess_archive/library.sqlite3`. Ele mantém o PGN completo, tags (jogadores, evento, data, ECO, resultado e Elo), hash de deduplicação e vínculo com cada arquivo de origem. Ao importar novamente um arquivo, partidas já conhecidas não são duplicadas no catálogo, mas a nova origem fica registrada. Partidas com erros de parsing são contabilizadas separadamente; não são silenciosamente tratadas como partidas válidas.

### Selecionar partidas para treinamento

Na interface, aplique filtros e use **Exportar seleção para treino**. O sistema cria `training_runs/NOME/selected_games.pgn`, sem modificar o acervo. Esse PGN pode ser informado depois ao fluxo existente `treinar_pgn.bat`, que extrai posições e solicita avaliações do Stockfish. O limite de posições desse treinador é um parâmetro separado do número de partidas guardadas no banco.

### Importação pela linha de comando

```bat
python -m chess_archive.import_cli "D:\Partidas\PGN"
python -m chess_archive.import_cli "D:\colecao.zip"
```

A biblioteca usa SQLite com WAL e índices. Faça cópias de segurança do arquivo `library.sqlite3` com o servidor encerrado; os arquivos `-wal` e `-shm`, quando presentes, fazem parte do estado temporário do banco enquanto ele está aberto.


## Central de Treinamento avançado (SQLite)

A Biblioteca PGN possui uma segunda tela para montar experimentos sem alterar o acervo permanente.

1. Inicie `abrir_biblioteca_pgn.bat`.
2. Na Biblioteca, clique em **Novo treinamento avançado** (ou abra `http://127.0.0.1:8766/training`).
3. Escolha um preset ou adicione condições no construtor visual.
4. Combine as condições com `AND` (todas) ou `OR` (qualquer uma). A tabela mostra as partidas correspondentes, com paginação.
5. Consulte a SQL gerada e, se necessário, abra o modo SQL manual.
6. Crie o dataset. O sistema grava `train.pgn`, `validation.pgn`, `test.pgn`, `selection.sql` e `manifest.json` em `training_runs/NOME/`.

### Presets disponíveis

- Todas as partidas.
- Partidas decisivas e empates.
- Partidas longas (120+ meios-lances) e curtas (até 60 meios-lances).
- Partidas com ambos os jogadores em Elo 2500+.
- Partidas modernas (2010+) e grupos ECO A–E.

Os campos do construtor incluem jogadores, evento, local, ECO, resultado, data, Elo das brancas/pretas e quantidade de meios-lances. Operadores de texto e numéricos são validados; valores do construtor são enviados como parâmetros SQL, não concatenados na consulta.

### SQL manual e segurança

O modo manual aceita somente uma instrução `SELECT` ou `WITH ... SELECT`, exige uma coluna `id` e permite leitura apenas da tabela `games`. Comandos de escrita, múltiplas instruções, `PRAGMA`, `ATTACH` e acesso a outras tabelas são bloqueados pelo autorizador do SQLite. Use a SQL gerada como ponto de partida.

### Separação dos datasets

A seleção é dividida de forma determinística por fingerprint e seed: 80% treino, 10% validação e 10% teste. A mesma seleção com a mesma seed produz a mesma divisão. O manifesto registra consulta, parâmetros, seed, quantidades, arquivos e fingerprint. O limite atual é de um milhão de partidas por experimento.

- `train.pgn`: fonte para extração de posições e avaliação Stockfish.
- `validation.pgn`: conjunto reservado para acompanhar a generalização.
- `test.pgn`: conjunto reservado para avaliação final.

A criação do dataset não treina automaticamente a NNUE e não substitui os pesos usados pelo Arena. Depois, use o fluxo **Treinar PGN** com o arquivo de treino e mantenha validação/teste separados. Para comparar motores no Arena 3.5, instale a rede candidata em uma configuração separada e preserve a rede original.
