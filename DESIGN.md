---
name: Lazulify
description: Um player do Spotify para desktop, em ultramar noturno, com um único veio dourado marcando o que está tocando.
colors:
  ground: "#0a0f2c"
  rail: "#070b22"
  raised: "#131b4d"
  raised-2: "#1b2666"
  pop: "#0f1640"
  field: "#2b45e0"
  on-field: "#f4f6ff"
  ink: "#e8ecf7"
  mute: "#8e9ac9"
  faint: "#56629a"
  seam: "#1b2560"
  seam-strong: "#2c3988"
  accent: "#a3b3ff"
  focus: "#b9c5ff"
  danger: "#ff9b8a"
  vein: "#d8b456"
  calcita-ground: "#eef1fa"
  calcita-ink: "#0a0f2c"
  abissal-ground: "#04050d"
typography:
  display:
    fontFamily: "Bricolage Grotesque Variable, Onest Variable, system-ui, sans-serif"
    fontSize: "64px"
    fontWeight: 800
    lineHeight: 1.02
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Bricolage Grotesque Variable, Onest Variable, system-ui, sans-serif"
    fontSize: "32px"
    fontWeight: 700
    lineHeight: 1.1
    letterSpacing: "-0.015em"
  title:
    fontFamily: "Bricolage Grotesque Variable, Onest Variable, system-ui, sans-serif"
    fontSize: "24px"
    fontWeight: 700
    lineHeight: 1.15
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Onest Variable, Segoe UI Variable, Segoe UI, system-ui, sans-serif"
    fontSize: "14px"
    fontWeight: 400
    lineHeight: 1.45
  label:
    fontFamily: "Onest Variable, Segoe UI Variable, Segoe UI, system-ui, sans-serif"
    fontSize: "13px"
    fontWeight: 600
    lineHeight: 1
  lyric:
    fontFamily: "Onest Variable, Segoe UI Variable, Segoe UI, system-ui, sans-serif"
    fontSize: "20px"
    fontWeight: 600
    lineHeight: 1.32
rounded:
  s: "6px"
  m: "10px"
  l: "16px"
  pill: "20px"
spacing:
  rail: "280px"
  panel: "360px"
  bar: "88px"
  top: "64px"
components:
  button:
    backgroundColor: "transparent"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "18px"
    height: "36px"
    padding: "0 16px"
  button-primary:
    backgroundColor: "{colors.field}"
    textColor: "#ffffff"
    rounded: "18px"
    height: "36px"
    padding: "0 16px"
  play-disc:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.ground}"
    rounded: "50%"
    size: "40px"
  play-pill:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.ground}"
    rounded: "22px"
    height: "44px"
    padding: "0 24px 0 20px"
  chip:
    backgroundColor: "{colors.raised}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "16px"
    height: "32px"
    padding: "0 14px"
  chip-on:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.ground}"
  field:
    backgroundColor: "{colors.raised}"
    textColor: "{colors.ink}"
    rounded: "{rounded.pill}"
    height: "40px"
    padding: "0 12px 0 14px"
  track-row-playing:
    backgroundColor: "{colors.raised}"
    textColor: "{colors.vein}"
    rounded: "{rounded.m}"
  page-head:
    backgroundColor: "{colors.field}"
    textColor: "{colors.on-field}"
    rounded: "{rounded.l}"
---

# Design System: Lazulify

## Overview

**Creative North Star: "Lápis-lazúli"**

A pedra dá o sistema inteiro: um corpo de ultramar noturno, texto cor de calcita e um único veio de pirita. O veio é reservado ao que está tocando agora. A linha de progresso, a faixa atual na tabela, a linha da fila e o nome do aparelho ativo são os únicos lugares onde o dourado aparece, e é por isso que o olho acha a música em qualquer tela sem procurar.

Lazulify é uma ferramenta de uso diário, aberta por horas ao lado de outro trabalho. A interface segue o desenho que quem usa Spotify já conhece (barra lateral à esquerda, conteúdo no centro, fila ou letra à direita, transporte embaixo) e gasta a personalidade nos detalhes: o campo ultramar que abre cada álbum, artista e playlist, os títulos em Bricolage Grotesque, a letra sincronizada que ocupa a janela inteira. As únicas imagens são as capas de álbum e a foto que o artista escolheu para o topo da própria página; nada compete com elas. A organização (barra lateral com lugares, biblioteca e fixados, barra de ferramentas fina, cabeçalho com Tocar rotulado) segue o Sonora; a cor, a tipografia e o veio são do Lazulify.

Tudo que é aparência é escolha de quem usa: três temas (Lápis-lazúli, Abissal para telas OLED, Calcita claro), quatro cores de veio, barra lateral com fixados ou com a biblioteca inteira, densidade, tamanho e desfoque da letra e colunas da tabela.

**Key Characteristics:**
- Ultramar noturno como chão, nunca preto puro nem cinza neutro.
- Um veio dourado, usado só para o que está tocando.
- Estrutura familiar de player; a marca vive nos detalhes.
- Capas de álbum e a foto de topo do artista como únicas imagens.
- Denso e legível: tabelas de faixas com números tabulares, linhas de 56 px (42 px na densidade compacta).
- Movimento curto (140–240 ms), só para mudança de estado.

## Colors

Azul profundo em quatro degraus de luz, um azul saturado para os campos de cabeçalho e um único metal quente.

### Primary
- **Ultramar** (`field`, #2b45e0): o campo que abre álbuns, artistas, playlists e o destaque da página inicial; também o botão primário e a seleção de texto. Em cima dele o texto é sempre `on-field` (#f4f6ff), em qualquer tema.

### Secondary
- **Pirita** (`vein`, #d8b456): o que está tocando. Linha de progresso, título da faixa atual na tabela e na fila, equalizador, aparelho ativo. Quem usa pode trocar por Cobre (#e39a6b), Malaquita (#5fd1a5) ou Rubelita (#f08fb0); o papel não muda.

### Tertiary
- **Lápis claro** (`accent`, #a3b3ff): controles ligados (aleatório, repetir, painel aberto) e o coração de uma faixa curtida. Existe para que "ligado" não precise do dourado.

### Neutral
- **Noite lápis** (`ground`, #0a0f2c): fundo do conteúdo.
- **Trilho** (`rail`, #070b22): biblioteca, painel lateral e barra do player, um degrau mais fundo que o conteúdo.
- **Elevado** (`raised`, #131b4d; `raised-2`, #1b2666): campos de busca, chips, linha selecionada ou tocando.
- **Camada** (`pop`, #0f1640): menus, popovers e a paleta de comandos.
- **Calcita** (`ink`, #e8ecf7): texto principal e o disco de tocar.
- **Névoa** (`mute`, #8e9ac9): texto secundário, ícones em repouso.
- **Apagado** (`faint`, #56629a): só para marcas sem texto, como pontos e separadores decorativos.
- **Costura** (`seam`, #1b2560; `seam-strong`, #2c3988): divisores e contornos de botão.
- **Aviso** (`danger`, #ff9b8a): erros.

Os temas Abissal e Calcita trocam os neutros (`abissal-ground` #04050d, `calcita-ground` #eef1fa com `calcita-ink` #0a0f2c) e mantêm ultramar e veio. No tema claro o texto dourado escurece para manter o contraste.

### Named Rules
**A Regra do Veio.** Dourado significa "tocando agora" e mais nada. Não é cor de marca, de destaque, de link nem de botão.

**A Regra do Campo.** O ultramar saturado aparece em áreas grandes e raras: um cabeçalho por página. Dentro dele, o texto e os controles usam os tons de campo, não os do tema.

## Typography

**Display Font:** Bricolage Grotesque Variable (com Onest e system-ui de reserva)
**Body Font:** Onest Variable (com Segoe UI Variable e system-ui de reserva)

**Character:** Bricolage dá aos nomes de álbuns e artistas um peso de cartaz, com terminações um pouco irregulares; Onest é neutra, larga e muito legível em 13–14 px, onde vive quase todo o texto. As duas são servidas pelo próprio aplicativo.

### Hierarchy
- **Display** (800, 64px, 1.02, -0.025em): o nome do álbum, artista ou playlist dentro do campo ultramar. Cai para 44px e 32px quando o nome é longo; no máximo duas linhas.
- **Headline** (700, 32px, 1.1): título de páginas sem campo (Estatísticas, Configurações, resultados da busca).
- **Title** (700, 24px, 1.15): título de seção dentro de uma página.
- **Body** (400, 14px, 1.45): todo o texto de interface. Nomes de faixas e cartões usam 600.
- **Label** (600, 13px): botões, chips, abas, cabeçalhos de coluna.
- **Lyric** (600, 20px, 1.32 no painel; 17px ou 24px por preferência; 700 e 1,75× na tela imersiva): a letra sincronizada, em Onest.

### Named Rules
**A Regra do Título.** Bricolage é só para títulos. Botões, rótulos, linhas de tabela e letra usam Onest.

**A Regra dos Números.** Durações, contagens e posições usam algarismos tabulares, alinhados à direita nas colunas.

## Layout

Uma grade de aplicativo que ocupa a janela inteira: barra lateral (280px, recolhe para 76px), conteúdo fluido, painel lateral opcional (360px) e a barra do player (88px) de ponta a ponta embaixo. Só o conteúdo e as listas rolam; a janela nunca rola.

O conteúdo tem 28px de margem lateral. Cada página abre com um cabeçalho, as seções ficam a 36px uma da outra, e grades de cartões preenchem a largura com colunas de no mínimo 164px.

Abaixo de 1000px o trilho recolhe para ícones; abaixo de 1080px o painel lateral passa a flutuar sobre o conteúdo; abaixo de 820px a barra mostra só o essencial e a linha de progresso sobe para a borda superior da barra. A janela mínima é 900×600.

A densidade é uma preferência: conforto (linhas de 56px) ou compacta (42px, artista ao lado do título). A compacta também encurta o campo de cabeçalho: capa de 152px, título de 44px, botões de 38px.

A barra de cima responde à própria largura, não à da janela: abrir o painel lateral estreita o centro tanto quanto encolher a janela. Abaixo de 880px o rótulo "Comandos" e o nome da conta somem; abaixo de 700px o botão de comandos some (o atalho continua).

## Elevation & Depth

Profundidade vem de tom, não de sombra: trilho mais fundo, conteúdo no meio, superfícies elevadas um degrau mais claras. As regiões são separadas por uma costura de 1px.

### Shadow Vocabulary
- **Camada** (`0 16px 40px -10px rgb(2 4 16 / 0.75), 0 3px 8px rgb(2 4 16 / 0.4)`): menus, popovers, paleta de comandos, avisos. Só o que flutua.
- **Capa** (`0 18px 44px -14px rgb(2 4 16 / 0.8), 0 4px 10px rgb(2 4 16 / 0.35)`): a capa grande dentro do campo e na tela imersiva.

### Named Rules
**A Regra do Que Flutua.** Sombra só em coisas que estão acima da página e somem. Cartões, linhas e painéis não têm sombra.

## Shapes

Cantos suaves em três medidas: 6px para capas pequenas e miniaturas, 10px para linhas, itens de menu e cartões, 16px para o campo de cabeçalho e as camadas. Controles são pílulas (botões de 36px, chips de 32px, campos de 40px) e o botão de tocar é um disco (no campo de cabeçalho, uma pílula com rótulo). Fotos de artista são círculos; capas são sempre quadradas.

Contornos têm 1px e usam a costura. A faixa tocando é marcada por fundo, texto dourado e equalizador, nunca por uma barra lateral colorida.

## Components

### Buttons
- **Shape:** pílula (36px de altura, raio 18px), rótulo 600 de 14px.
- **Padrão:** contorno de 1px em `seam-strong`, fundo transparente; ao passar o ponteiro, véu de 6% e contorno em `mute`.
- **Primário:** fundo ultramar, texto branco. Um por tela, no máximo.
- **Quieto:** sem contorno, texto `mute` que vira `ink`.
- **Ligado:** contorno e texto em `accent`.
- **Disco de tocar:** círculo calcita de 40px com ícone noite; cresce 6% ao passar o ponteiro e encolhe 4% ao pressionar. Vive nos cartões, na barra do player e nos álbuns de Arquivos locais.
- **Tocar do cabeçalho:** pílula calcita de 44px com ícone e o rótulo "Tocar" (vira "Pausar" quando aquele álbum, artista ou playlist é o que toca), rótulo 700 de 15px. É calcita, não ultramar: não conta como o botão primário da tela. Ao lado, botões redondos de 44px com contorno: ordem aleatória, salvar, e o menu `…` sem contorno.
- **Foco:** contorno de 2px em `focus`, afastado 2px, em todos os controles.

### Chips
- **Style:** 32px de altura, fundo `raised`, texto `ink` 600 de 13px.
- **State:** selecionado inverte para fundo `ink` e texto `ground`. Usados para filtros (biblioteca, busca, período das estatísticas, discografia).

### Cards
- **Corner Style:** capa com raio 10px; o cartão em si não tem fundo.
- **Background:** nenhum em repouso; véu de 6% ao passar o ponteiro.
- **Behavior:** o disco de tocar aparece sobre a capa ao passar o ponteiro ou focar. O nome fica dourado quando aquele álbum ou playlist é o que está tocando.

### Inputs / Fields
- **Style:** pílula de 40px, fundo `raised`, sem contorno em repouso, ícone à esquerda.
- **Focus:** contorno de 1px em `focus`; o ícone passa de `mute` para `ink`.

### Navigation
- **Capa de perto:** a capa do cabeçalho é um botão (cursor de lupa); abre a imagem no maior tamanho que existe sobre um véu da cor do fundo a 92%, com o nome, as medidas e três controles em linha: Salvar, Copiar (botões de contorno, nenhum primário) e fechar. Fica acima da página e da tela imersiva, abaixo de menus e avisos. Clique fora ou `Esc` fecha e o foco volta para a capa.
- **Marca:** o desenho da logo (feito pelos amigos), recortado e sem fundo, com 32px ao lado do nome na barra lateral; o mesmo recorte é o ícone da janela, da barra de tarefas e da aba. Nada de ladrilho ou moldura em volta: o símbolo é o desenho.
- **Barra lateral:** três grupos que rolam juntos. Lugares (Início, Buscar, Recentes, Estatísticas) e Biblioteca (Músicas curtidas, Álbuns, Artistas, Playlists, Arquivos locais) são itens de 36px com ícone e rótulo 600; o atual ganha fundo `raised`. Fixados é uma lista de capas de 44px com nome e tipo, na ordem que a pessoa escolher (como fixou, por nome, por tipo). Os nomes dos grupos são rótulos de 11px em maiúsculas: nomeiam um grupo de navegação, não ficam acima de um título. Recolhida, a barra mostra só ícones e capas, com uma costura entre os grupos. Quem prefere pode trocar os fixados pela biblioteca inteira, com chips de tipo e filtro presos no topo da lista.
- **Fixar:** sempre pelo menu (botão direito em um cartão ou item, ou `…` no cabeçalho), com o rótulo dizendo o estado: "Fixar na barra lateral" ou "Tirar dos fixados". Sem ícone de alfinete solto pela interface.
- **Barra de cima:** voltar, avançar e atualizar à esquerda da busca; à direita, conta, configurações e o botão que abre e fecha o painel lateral. Atualizar gira uma vez e mantém na tela o que já estava até a resposta nova chegar.
- **Abas do painel:** Fila e Letra, como pílulas; a ativa usa fundo `raised`.

### Tabela de faixas
Linhas de 56px (50px em álbuns, 42px na densidade compacta) com raio 10px. Colunas: posição, título com capa e artistas, álbum, data, reproduções (com uma barra fina proporcional à mais tocada da lista), duração. Cabeçalhos ordenam ao clicar, e dizem isso antes do clique: toda coluna ordenável mostra um par de setas apagado, que dá lugar à seta da direção quando a coluna está em uso. Passar o ponteiro troca o número por um botão de tocar e revela coração e menu; duplo clique toca. A faixa atual tem fundo `raised`, título dourado e equalizador no lugar do número.

### Campo de cabeçalho
Álbum, artista e playlist abrem com o campo ultramar: capa de 220px (foto redonda para artista), título em Bricolage Grotesque, uma linha de fatos e as ações (Tocar, ordem aleatória, salvar ou seguir, `…`). Quando o artista tem foto de topo no Spotify, ela ocupa o campo inteiro no lugar da foto redonda, sob um véu que vai do chão do campo (94%) a quase transparente (14%) de baixo para cima; o nome e as ações ficam sobre a parte escura, sempre em texto claro, em qualquer tema. Sem a foto, o campo é o de sempre.

### Páginas de biblioteca e Recentes
Título simples, sem campo: são listas da pessoa, não uma obra. Álbuns, Artistas e Playlists mostram a contagem em `mute`, um filtro, chips de ordem (Recentes, Nome, Artista ou Criador) e a grade de cartões; enquanto as páginas seguintes chegam, a contagem diz "até agora, carregando o resto". Recentes tem duas seções: a tabela das faixas tocadas neste computador (com "Limpar a lista" como botão de texto) e os cartões do que a conta tocou.

### Letra
Linhas em 700, a atual em calcita plena; as distantes perdem opacidade e, se a preferência estiver ligada, nitidez (até 1,35px de desfoque, nunca na linha atual nem sob o ponteiro ou o foco). Um trecho instrumental de 3 segundos ou mais vira três notas (`Music2`) que acendem uma a uma conforme o trecho passa; pausas curtas são só um respiro. Sem letra em nenhuma fonte, o aviso tracejado explica onde foi procurado e oferece dois botões padrão, "Procurar no Genius" e "Procurar no Letras", com o ícone de link externo: eles abrem o navegador, não buscam nada por conta própria.

### Quando uma parte quebra
Um erro de programação em uma página ou no painel não apaga a janela: aquela parte mostra o aviso tracejado ("Esta página parou de funcionar"), com Tentar de novo e Recarregar o Lazulify, e o resto segue funcionando. Trocar de página limpa o aviso.

### Arquivos locais
A única página sem campo ultramar: ela mostra arquivos do computador, não o catálogo. Abre com título simples, uma linha de fatos em `mute` (faixas, álbuns, duração, espaço em disco) e a linha da pasta entre duas costuras de 1px: ícone de pasta, caminho inteiro em `ink` (quebra em vez de cortar) e as ações Abrir pasta, Escolher pasta e Atualizar, mais Usar pasta padrão quando a pasta não é a padrão. Escolher pasta abre o seletor de pastas do próprio sistema: é o único diálogo do aplicativo, e é do Windows, não nosso. No navegador, onde esse seletor não existe, o botão se chama Trocar pasta e abre um campo no próprio lugar, com o erro embaixo, em `danger`.

Cada álbum é uma seção a 36px da anterior: capa de 72px com raio 6px, título 700 de 22px em Bricolage Grotesque, uma linha de fatos (artista, ano, faixas e duração, formatos) e o disco de tocar de 40px ao lado do texto. Abaixo, a tabela de faixas sem cabeçalho. Faixas sem álbum se juntam no fim, em "Faixas soltas". Com mais de 20 álbuns só os que estão perto da tela são desenhados.

Pasta ausente, pasta vazia, filtro sem resultado e arquivos ilegíveis usam o aviso tracejado de sempre, com a frase que diz o que fazer. Quando um arquivo local toca, o seletor de aparelhos mostra "Este computador" e o veio segue as mesmas regras de qualquer faixa.

### Linha do veio (assinatura)
A linha de progresso: trilho de 5px em 14% de calcita, preenchida por um gradiente de pirita que termina num ponto de brilho. A cabeça só cresce ao passar o ponteiro, focar ou arrastar.

### Tela imersiva
Ocupa a janela inteira e é sempre noturna, em qualquer tema: capa à esquerda, letra sincronizada à direita, com as linhas distantes desfocadas e a linha atual em calcita plena. Os controles somem depois de 3,5 segundos sem movimento.

## Do's and Don'ts

### Do:
- **Do** usar o veio (#d8b456 ou a cor escolhida) só para indicar o que está tocando.
- **Do** abrir cada página de álbum, artista e playlist com um único campo ultramar, com o estado ("Tocando agora em…") como uma linha abaixo do título. Arquivos locais, as páginas de biblioteca e Recentes ficam de fora: lá o título é simples.
- **Do** pôr a ação de fixar em menus, com o rótulo dizendo o que vai acontecer.
- **Do** manter os neutros azulados: `ground`, `rail`, `raised` e `seam` têm sempre matiz de lápis.
- **Do** usar `accent` (#a3b3ff) para controles ligados e o coração curtido.
- **Do** mostrar esqueletos enquanto carrega e manter os resultados anteriores na tela até os novos chegarem.
- **Do** dar a todo estado vazio uma frase que diga o que fazer em seguida.
- **Do** respeitar `prefers-reduced-motion` e a preferência de movimento do aplicativo.

### Don't:
- **Don't** usar dourado em botões, links, selos ou títulos.
- **Don't** marcar a faixa atual com uma barra colorida em um dos lados.
- **Don't** pôr um rótulo pequeno em maiúsculas acima de um título.
- **Don't** usar texto com gradiente nem gradientes decorativos. Gradiente só em dois lugares: a linha do veio e o campo de cabeçalho, que escurece do ultramar até o chão (ou, sobre a foto de topo de um artista, do chão até a foto).
- **Don't** pôr sombra em cartões, linhas ou painéis.
- **Don't** usar `faint` (#56629a) para texto que precise ser lido.
- **Don't** abrir janelas modais para configurações; só a paleta de comandos e a tela imersiva ficam acima da página.
