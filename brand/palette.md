# Paleta MyOnlineRetail

Fonte única: [`tokens.json`](tokens.json). A tela React, o painel de sprints e os slides leem esses valores;
nenhuma cor fora daqui. Prévia visual: artboard «Paleta de cores» na prévia da tela.

| Token | Uso | Escuro | Claro |
|---|---|---|---|
| bg | fundo da tela | `#0E1116` | `#F6F7F9` |
| surface | cartões, balões do agente | `#161B22` | `#FFFFFF` |
| chip | etiquetas, seletores | `#1F2630` | `#E9EDF2` |
| line | bordas e divisórias | `#1F2630` | `#E2E6EC` |
| inputLine | borda de campo de texto | `#667085` | `#7B8594` |
| text | texto principal | `#E6EAF0` | `#12161C` |
| muted | texto de apoio | `#9AA4B2` | `#4A5563` |
| action / read | botão, link, operação READ | `#2DD4BF` | `#0F766E` |
| onAction | texto sobre action | `#0E1116` | `#FFFFFF` |
| write | operação WRITE, região do cliente | `#F5B544` | `#B45309` |
| userBubble | balão do visitante | `#134E4A` | `#CCF3EC` |
| success (proposta) | deu certo | `#4ADE80` | `#15803D` |
| danger (proposta) | erro | `#F87171` | `#B91C1C` |

Ícone do app: símbolo `#0D9488`, ponto `#D97706`. Fontes: Space Grotesk (títulos), Inter (texto), JetBrains Mono (dados).

Contraste medido (WCAG) sobre `bg`: todas as cores de texto passam de 4,5:1 (menor: `#B45309` e `#15803D` no claro, 4,68:1).
`line` é decorativa (1,2:1 a 1,5:1); campos usam `inputLine`.

**Pendente:** success e danger aguardam aprovação. A prévia ainda usa três tons fora da paleta
(`#2B3440` borda forte, `#11151B` painel lateral, `#13302E` item selecionado); no React viram `line`, `surface` e `userBubble`.
