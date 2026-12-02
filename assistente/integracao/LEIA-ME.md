# Como ligar o Neuro+ ao Assistente

O Assistente lê cada onda que o Neuro-MEP-Micro gera e responde na hora: pode guardar, conferir ou refazer, com o alerta e a correção. Ele aceita a onda de três jeitos. Use o que for mais fácil no seu Neuro+.

## 1. Pelo próprio Neuro+ (o melhor)

Cole o conteúdo de `trecho_para_app_desktop.py` no `app_desktop.pyw`, troque o caminho da pasta e, a cada onda capturada, chame:

```python
from integracao.enviar_traco import enviar
r = enviar(amostras_uV, fs=20000, pre_ms=2, estudo_id="mediano_motor", ponto="punho",
           intensidade_mA=25, sensibilidade="2 mV/div", varredura="2 ms/div")
```

## 2. Por pasta vigiada

Exporte a onda para a pasta `tracos_entrada` (ou outra, definida na variável `NEUROPLUS_PASTA_TRACOS`). O Assistente lê o arquivo sozinho em menos de um segundo. Vale `.json` (igual ao `exemplo_traco.json`) ou `.csv`/`.txt`:

- uma coluna: só a amplitude em µV, um valor por linha (aí informe `#fs=` e `#pre_ms=`);
- duas colunas: tempo em ms e amplitude em µV, separadas por `;`, `,` ou tab (o tempo negativo é o pré-estímulo).
- linhas começando com `#chave=valor` trazem os dados extras, como em `exemplo_traco.csv`.

## 3. Por HTTP

`POST http://127.0.0.1:8765/api/traco` com o JSON abaixo.

| Campo | Obrigatório | O que é |
|---|---|---|
| `amostras` | sim | lista de valores em µV, com o pré-estímulo no começo |
| `fs` | sim | amostras por segundo (Hz), por exemplo 20000 |
| `pre_ms` | sim | quantos ms de linha antes do choque |
| `estudo_id` | não | `mediano_motor`, `sural_sensitivo`, `agulha_mi`, `pess_mi`... (se faltar, usa o nervo aberto na tela) |
| `ponto` | não | ponto do choque: `punho`, `cotovelo`, `panturrilha`... |
| `tipo` | não | `motor`, `sensitivo`, `onda_f`, `reflexo_h`, `agulha`, `evocado` |
| `intensidade_mA`, `duracao_ms` | não | choque usado (com isso o app sabe se já é supramáximo) |
| `sensibilidade`, `varredura` | não | escala da tela, por exemplo `"2 mV/div"` e `"2 ms/div"` |
| `temperatura_C`, `distancia_cm` | não | pele e fita métrica |
| `limite_uV` | não | onde o amplificador satura (ajuda a achar onda cortada) |
| `fase` | agulha | `repouso`, `insercao` ou `contracao` |
| `replica`, `impedancias_kohm`, `ruido_residual_uV` | evocados | réplica 1 ou 2, impedância de cada eletrodo, ruído final |

A resposta traz `analise.veredito`, `analise.alertas` (cada um com `nivel`, `alerta`, `correcao` e `teclas`) e `analise.medidas`.

Para testar sem o aparelho: `python integracao/enviar_traco.py integracao/exemplo_traco.csv`.
