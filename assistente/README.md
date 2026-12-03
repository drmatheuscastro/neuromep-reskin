# Assistente Neuro+ para o Neuro-MEP-Micro

App que fica ao lado do Neuro-MEP.NET e ensina, em tempo real, quem nunca fez o exame a fazer ENMG e potenciais evocados no Neuro-MEP-Micro.

- **Sequência por membro inteiro:** 1º motor, 2º sensitivo, 3º onda F e reflexo H, 4º agulha. Os evocados (PEV, PESS, PEATE) ficam numa aba própria.
- **Ficha de cada nervo:** onde colar G1, G2 e terra, com o nome anatômico, a explicação para leigo e a medida com fita métrica; onde dar o choque; ajuste exato do aparelho e as teclas na ordem, com o desenho do painel e a tecla acesa.
- **Leitura da onda ao vivo:** mede latência e amplitude, e diz PODE GUARDAR, CONFERIR ou REFAZER.
- **Alerta vermelho que não trava:** chiado de tomada, terra fora do lugar, choque fraco, onda cortada, linha torta, artefato, agulha superficial... Cada alerta diz o que é, como corrigir e qual tecla apertar.
- **Chat de neurofisiologista** que conhece o aparelho de cabo a rabo (Claude), com segunda opinião opcional de ChatGPT, Gemini e Grok. Sem internet, responde pela base do app.
- **Câmera no tripé (fase 2):** confere pela foto se os eletrodos e a caneta estão no lugar.
- **Calibrar teclas:** algumas teclas do painel foram deduzidas pelas fotos. Na tela "Calibrar teclas" você aperta cada uma no aparelho e confirma.
- **Tela clara ou escura:** o botão de meia-lua no topo alterna automático, claro e escuro (fica guardado). No escuro o traçado vira um osciloscópio, para sala de exame com pouca luz. A coluna da esquerda mostra quantos nervos do membro já foram feitos.

## Como abrir

Dois cliques em `iniciar_assistente.pyw` (ou `iniciar_assistente.bat` para ver o console). Abre numa janela própria em http://127.0.0.1:8765. Só precisa do Python 3.10 ou mais novo, sem instalar nada.

Para treinar sem paciente, escolha um defeito em "Onda agora" e toque em **Simular**.

## Chaves das IAs

As chaves nunca ficam em arquivo. Crie variáveis de ambiente no Windows (Iniciar, digite "variáveis de ambiente", Variáveis de usuário, Novo):

| Variável | Para quê |
|---|---|
| `ANTHROPIC_API_KEY` | chat principal e câmera (Claude) |
| `OPENAI_API_KEY`, `GEMINI_API_KEY`, `XAI_API_KEY` | segunda opinião (opcional) |
| `NEUROPLUS_MODELO` | modelo da Claude (padrão `claude-opus-5-5`) |
| `NEUROPLUS_PORTA` | porta (padrão 8765) |
| `NEUROPLUS_PASTA_TRACOS` | pasta vigiada das ondas |

Se o pacote `anthropic` estiver instalado (`pip install anthropic`) o app usa ele; senão, fala direto com a API.

## Ligar ao Neuro+

Veja `integracao/LEIA-ME.md`.

## Pastas

- `base/` aparelho, teclas, nervos, evocados, glossário e erros (JSON, fácil de editar)
- `motor/` leitura da onda e regras dos alertas
- `chat/` chat, segunda opinião e câmera
- `web/` a tela do app
- `testes/` simulador e testes (`python -m unittest discover -s testes`)

A agulha é ato médico: o app orienta e lê o sinal, quem decide é o médico.
