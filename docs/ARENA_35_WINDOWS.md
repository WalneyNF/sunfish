# Guia — Sunfish NNUE no Arena Chess GUI 3.5 (Windows)

## Requisitos

- Windows 10/11.
- Python 3.10+ instalado e disponível no PATH.
- Pacote do workflow **Windows — pacote para Arena 3.5** extraído em uma pasta permanente.
- Arena Chess GUI 3.5.

## 1. Instalar a dependência

Abra o Prompt de Comando e execute:

```bat
python -m pip install chess==1.9.4
```

## 2. Testar o inicializador

Na pasta extraída, execute:

```bat
arena_sunfish_nnue.bat
```

O processo deve iniciar e aguardar comandos UCI. O arquivo BAT define `SF_NET` para `net128.sfnn` dentro do pacote, portanto não é necessário editar caminhos absolutos.

## 3. Cadastrar no Arena

1. Abra o Arena.
2. Selecione **Engines → Install New Engine**.
3. Escolha `arena_sunfish_nnue.bat`.
4. Selecione o protocolo **UCI**.
5. Finalize o cadastro e selecione o motor.

Se o Arena não aceitar BAT como programa, cadastre `C:\Windows\System32\cmd.exe` e use como parâmetro:

```text
/c "D:\Engines\Sunfish-NNUE\arena_sunfish_nnue.bat"
```

Substitua o caminho de exemplo pela pasta real em que extraiu o pacote.

## 4. Teste de protocolo

O motor completo deve responder aos comandos `uci` e `isready`, aceitar `position startpos` e `position fen`, e retornar `bestmove` após `go`.

Para um teste simples no Prompt:

```bat
python -c "import subprocess; p=subprocess.run(['cmd','/c','arena_sunfish_nnue.bat'],input=b'uci\nisready\nposition startpos\ngo movetime 1000\nquit\n',capture_output=True,timeout=30); print(p.stdout.decode(errors='replace')); print(p.stderr.decode(errors='replace')); assert b'uciok' in p.stdout and b'readyok' in p.stdout and b'bestmove' in p.stdout"
```

Execute o comando na pasta que contém o BAT.

## 5. Instalar uma rede treinada por você

1. Treine e converta os pesos para `.sfnn`.
2. Execute `verify.py` e `shapecheck.py`.
3. Copie a rede validada para a pasta do motor.
4. Edite o BAT para apontar `SF_NET` para a nova rede.

Exemplo:

```bat
set "SF_NET=%~dp0net_teste.sfnn"
```

Não substitua a rede original antes de concluir os testes.

## 6. Importante: motor completo versus artefato TCEC

Use `nnue_4k\sunfish_nnue.py` com o driver `sunfish_ui\uci.py` incluído no pacote. Não use o arquivo shell compacto de competição TCEC para jogar no Arena com livros EPD/FEN: a versão compactada não implementa suporte a FEN.

O pacote do workflow é uma distribuição Python para Windows, não um executável nativo `.exe`. O Python precisa continuar instalado.
