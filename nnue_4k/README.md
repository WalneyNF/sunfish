# Sunfish NNUE — treinamento, validação e uso

Esta pasta contém uma variante do Sunfish cuja avaliação soma as tabelas posicionais clássicas (PST) a um resíduo aprendido por uma rede neural compacta.

Este guia explica o que a rede aprende, quais dados são aceitos, como executar um treinamento, como validar os pesos e como utilizar o motor completo no Arena Chess GUI 3.5 no Windows.

## 1. Como funciona a avaliação

A avaliação é:

```text
score(posição) = PST(posição) + clip(NNUE(posição), -600, +600)
```

- **PST:** avaliação clássica do Sunfish, mantida fixa durante o treinamento.
- **NNUE:** rede neural que aprende um ajuste residual à avaliação clássica.
- **768 → N → 1:** 768 características de peças/casas, uma camada oculta com N unidades e uma saída.
- **Antissimetria:** a mesma saída é usada para as duas perspectivas com sinais opostos, de modo que inverter as cores inverte o sinal da avaliação.

A rede não substitui a busca de jogadas. Ela melhora a avaliação das posições que a busca examina.

## 2. Como o modelo é treinado

O treinador está em `packed/train_packed.py`. Ele realiza aprendizado supervisionado a partir de avaliações de referência do Stockfish.

### Dados de entrada

O parâmetro `--data` recebe um arquivo `.jsonl.zst` contendo registros JSON Lines. O código espera, em cada registro, campos equivalentes a:

- `fen`: posição FEN;
- `evals`: lista de avaliações;
- `depth`: profundidade da avaliação;
- `pvs`: variantes principais;
- `cp`: avaliação em centipawns;
- `line`: sequência de lances da variante.

O treinador seleciona a avaliação de maior profundidade e utiliza a primeira PV. Posições sem avaliação em centipawns ou acima do limite de `--cpmax` são descartadas. Com `--quiet 1` (padrão), posições cuja primeira jogada da PV seja captura ou promoção também são excluídas.

**PGN não é formato de entrada deste treinador.** Para aproveitar uma coleção PGN, primeiro extraia posições e avalie-as com Stockfish; depois gere JSONL com a estrutura esperada e comprima com Zstandard.

### Preparar o Windows

1. Instale Python 3.10 ou superior.
2. Instale PyTorch para CPU pela página oficial: https://pytorch.org/get-started/locally/.
3. Instale o utilitário de linha de comando Zstandard para Windows (`zstd.exe`) e inclua sua pasta no PATH.
4. Abra o terminal na raiz do repositório.
5. Verifique:

```bat
python --version
python -c "import torch; print(torch.__version__); print('CUDA:', torch.cuda.is_available())"
zstd --version
```

O código executa `subprocess.Popen(["zstd", "-d", "-c", caminho])`. Portanto, o executável `zstd` precisa estar acessível no PATH. O pacote Python `zstandard`, sozinho, não atende a essa chamada.

Para o primeiro teste, use `--workers 0`. O caminho de múltiplos processos do script usa explicitamente o contexto `fork`, que não é a opção compatível com o Windows.

### Exemplo de treinamento pequeno

Disponibilize um dump compatível chamado `eval_slice.jsonl.zst` na raiz do repositório e execute:

```bat
python nnue_4k\packed\train_packed.py --data eval_slice.jsonl.zst --N 128 --kb 1 --epochs 3 --batch 1024 --limit 1000000 --losspow 2.6 --factor 1 --cache cache_teste.pkl --out net_teste.pickle
```

Este comando é uma configuração inicial para verificar o pipeline. Não representa uma receita comprovada de Elo. O uso de memória depende do número de posições efetivamente aceitas e do número de características por posição. Monitore a memória e reduza `--limit` ou `--batch` se necessário.

### Parâmetros principais

| Parâmetro | Significado |
|---|---|
| `--data` | Dump de avaliações Stockfish `.jsonl.zst` |
| `--N` | Número de unidades na camada oculta |
| `--kb` | Configuração de buckets do rei; 1 é a configuração básica |
| `--epochs` | Quantas épocas de treinamento |
| `--batch` | Quantas posições por lote |
| `--limit` | Limite de posições lidas |
| `--lr` | Taxa de aprendizado |
| `--quiet` | Filtra posições táticas quando habilitado |
| `--cpmax` | Limite absoluto da avaliação-alvo em centipawns |
| `--factor` | Ativa fatores virtuais por tipo de peça |
| `--losspow` | Expoente da função de perda |
| `--cache` | Cache das características já processadas |
| `--workers` | Processos usados na leitura; mantenha 0 no Windows |
| `--threads` | Número de threads CPU do PyTorch |

**Nota sobre configurações avançadas:** `--kb > 1`, `--nb`, `--phase` e outras extensões possuem caminhos de exportação específicos. Não assuma que toda combinação gera diretamente uma rede compatível com o artefato compacto. Comece com `--kb 1` e a configuração básica até validar o pipeline.

## 3. Converter o treinamento para a rede do motor

O treinador gera um arquivo de trabalho `.pickle`. O motor não carrega esse arquivo diretamente. Converta para o formato `.sfnn`:

```bat
python nnue_4k\packed\build_ext.py net_teste.pickle net_teste.sfnn
```

O arquivo `.sfnn` contém os pesos quantizados e os metadados necessários para a inferência. O carregador do motor lê o caminho definido pela variável de ambiente `SF_NET`.

## 4. Validar antes de jogar

Execute:

```bat
python nnue_4k\packed\verify.py nnue_4k\sunfish_nnue.py net_teste.sfnn 60 10
python nnue_4k\packed\shapecheck.py nnue_4k\sunfish_nnue.py net_teste.sfnn
```

A verificação percorre posições de partidas aleatórias e testa, entre outras propriedades:

1. Integridade das faixas numéricas (lanes) da acumulação;
2. Igualdade entre a atualização incremental e o recálculo completo;
3. Correspondência entre a avaliação quantizada e a referência;
4. Antissimetria exata da avaliação.

O `shapecheck.py` mede a saturação da avaliação em um conjunto fixo de posições de partidas. É um filtro de formato/saúde da avaliação, não uma medição de Elo.

Se qualquer verificação falhar, não instale essa rede no Arena nem substitua os pesos distribuídos.

## 5. Comparar força: validação não é Elo

Uma loss de validação menor significa que o modelo se ajustou melhor ao alvo de avaliação usado no treinamento. Isso **não garante** que ele jogará melhor.

Para avaliar força prática:

- Use o mesmo controle de tempo para todos os motores.
- Use os mesmos conjuntos de aberturas e cores equilibradas.
- Faça número suficiente de partidas.
- Registre vitórias, empates, derrotas, desconexões, lances ilegais e quedas por tempo.
- Compare o novo modelo com a rede anterior e com o Sunfish clássico.
- Não use o artefato TCEC simplificado em partidas com livro EPD/FEN.

Mantenha cada modelo com um nome próprio, por exemplo `net_teste_001.sfnn`, e guarde os parâmetros do treinamento junto do resultado.

## 6. Usar o Sunfish NNUE no Arena Chess GUI 3.5

### Opção recomendada: pacote Windows do GitHub Actions

Baixe o artefato **Sunfish-NNUE-Arena-Windows** na execução mais recente e bem-sucedida do workflow **Windows — pacote para Arena 3.5**. Extraia, por exemplo, em:

```text
D:\Engines\Sunfish-NNUE
```

Instale a dependência:

```bat
python -m pip install chess==1.9.4
```

No Arena:

1. Abra **Engines → Install New Engine**.
2. Selecione `arena_sunfish_nnue.bat`.
3. Defina o protocolo **UCI**.
4. Conclua e selecione o motor.
5. Inicie uma partida de teste.

O BAT define `SF_NET` para a rede incluída no pacote e inicia `nnue_4k\sunfish_nnue.py` com o Python.

### Opção manual: repositório clonado

Na raiz do repositório, crie ou utilize este BAT:

```bat
@echo off
setlocal
set "SF_NET=%~dp0nnue_4k\packed\net128.sfnn"
python -u "%~dp0nnue_4k\sunfish_nnue.py"
endlocal
```

Cadastre esse BAT no Arena como motor UCI.

Para testar uma rede própria, altere o caminho de `SF_NET` para o arquivo `.sfnn` que passou nas verificações.

### Por que não usar o arquivo compactado de 4 KB?

O artefato gerado pelo empacotador TCEC remove partes da interface avançada. Ele implementa apenas o subconjunto UCI necessário à competição, incluindo `position startpos`, e não interpreta FEN. Um livro EPD/FEN pode fazer o motor analisar a posição inicial enquanto a GUI acredita que ele está analisando outra posição.

Para Arena 3.5, análise de posições, livros EPD e partidas de teste normais, use o motor Python completo com `sunfish_ui`, como no BAT acima.

## 7. Arquivos importantes

| Arquivo | Responsabilidade |
|---|---|
| `sunfish_nnue.py` | Motor NNUE e carregamento dos pesos |
| `packed/train_packed.py` | Treinamento da rede |
| `packed/pnet.py` | Features, quantização e representação dos pesos |
| `packed/build_ext.py` | Conversão para `.sfnn` |
| `packed/verify.py` | Verificação matemática e estrutural |
| `packed/shapecheck.py` | Verificação de saturação em posições de partidas |
| `packed/net128.sfnn` | Rede NNUE distribuída no repositório |

## 8. Limite real do projeto 4K

O nome `nnue_4k` não significa que o motor e a rede atualmente distribuídos caibam juntos em 4.096 bytes. A documentação e os dados do projeto registram que o código compactado fica próximo de 3,8 KB, enquanto a menor rede distribuída tem aproximadamente 7,5 MB. O limite total de 4 KB permanece como objetivo experimental, não como característica da versão atual.

## 9. Licença

Este projeto mantém a licença GNU GPL v3 do Sunfish. Consulte o arquivo `LICENSE.md` na raiz do repositório.
