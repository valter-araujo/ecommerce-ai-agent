# Marca MyOnlineRetail

Loja fictícia do SA Challenge. Um logo só, usado em todo o projeto (tela da demo, painel de sprints, slides).

| Arquivo | Uso |
|---|---|
| `myonlineretail-on-dark.svg` | logo horizontal, fundo transparente, para tela escura |
| `myonlineretail-on-light.svg` | logo horizontal, fundo transparente, para tela clara |
| `myonlineretail-icon.svg` | só o símbolo, quadrado, transparente; favicon e avatar (legível a 32 px) |
| `tokens.json`, `palette.md` | paleta de cores e fontes do projeto (fonte única) |

Os SVGs não dependem de fonte: o texto está em contornos (Space Grotesk 500 em «My», 700 em «OnlineRetail»).
Não precisa de rede para renderizar.

**Cores** (tokens da prévia da tela da demo):

| | Escuro | Claro | Ícone |
|---|---|---|---|
| símbolo (M + pino) | `#2DD4BF` | `#0F766E` | `#0D9488` |
| ponto | `#F5B544` | `#B45309` | `#D97706` |
| «My» | `#9AA4B2` | `#4A5563` | — |
| «OnlineRetail» | `#E6EAF0` | `#12161C` | — |

**No React** (Vite): `import logoDark from '../../brand/myonlineretail-on-dark.svg'` e `<img src={logoDark} alt="MyOnlineRetail" height={28}>`;
troque pelo `-on-light` no tema claro. Altura mínima recomendada do logo horizontal: 20 px.

**Mudar o logo:** edite `tools/build_logo.py` (geometria escrita à mão, não traçada do PNG do conceito) e rode o comando do topo do arquivo.

Fonte Space Grotesk © 2020 The Space Grotesk Project Authors, SIL Open Font License 1.1.
