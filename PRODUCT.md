# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

delegated: o dono pediu "rápido, personalizável e lindo" sem escolher tecnologia. Escolhido: backend em Python 3.11 (onde a SpotAPI vive) com aiohttp, interface em React + TypeScript + Vite, exibida numa janela nativa via pywebview (WebView2 no Windows). A mesma interface abre em `localhost` no navegador para desenvolvimento.

## Users

O dono do projeto e alguns amigos, cada um no próprio PC com a própria conta do Spotify. Deixam o Lazulify aberto enquanto ouvem música: procuram, montam fila, acompanham letra, trocam de aparelho. Não é um produto público.

## Product Purpose

Um cliente desktop do Spotify refeito: navegar o catálogo e a biblioteca, comandar a reprodução, ver letras sincronizadas, uma tela imersiva, estatísticas de escuta e controle total pelo teclado. Sucesso é o dono preferir abrir o Lazulify ao app oficial porque ele responde mais rápido e é mais bonito.

## Positioning

Um cliente próprio construído sobre a SpotAPI (endpoints do web player, sem chave de API), com velocidade de resposta e personalização como diferenciais frente ao app oficial.

## Operating Context

- Windows 10/11, janela desktop que fica aberta por horas, muitas vezes em segundo plano.
- O som sai de um player oficial do Spotify: o web player embutido numa janela do Lazulify, ou qualquer aparelho com Spotify aberto (PC, celular, caixa), escolhido por um seletor de dispositivo.
- Interface em português do Brasil.

## Capabilities and Constraints

- A SpotAPI observa e comanda players existentes via Spotify Connect; ela não decodifica nem transmite áudio. O Lazulify nunca toca a faixa por conta própria.
- **Fora de escopo, por decisão:** baixar ou extrair faixas do Spotify (o áudio é protegido por DRM). Download offline continua sendo o do app oficial.
- Catálogo público (busca, álbuns, artistas, playlists, paradas) funciona sem login. Biblioteca, curtidas, fila, comandos de reprodução e estatísticas exigem a sessão do próprio usuário (`sp_dc`), obtida por login feito por ele na página oficial do Spotify.
- Letras: LRCLIB primeiro (público); letras do Spotify só com conta que tenha direito a elas.
- Os endpoints são não oficiais e podem mudar quando o Spotify mudar o web player.
- A SpotAPI é GPL-3.0; o Lazulify, ao ser distribuído, segue a mesma licença.
- Prioridades confirmadas pelo dono: letras sincronizadas, tela imersiva, estatísticas e descoberta, atalhos de teclado e paleta de comandos, personalização da aparência.
- Em aberto: suporte a arquivos de música locais (MP3/FLAC) do próprio usuário.

## Brand Commitments

- Nome: **Lazulify** (da pasta Lazuliapps).
- Pedido do dono, nas palavras dele: "literalmente o Spotify refeito só que melhor e lindo", "so cool and fast".
- Referência citada pelo dono como "um grande exemplo": [Sonora](https://github.com/sonorahq/sonora). Vale como régua de acabamento e de recursos, não como aparência a copiar: estrutura familiar (barra lateral, conteúdo, painel direito que alterna fila e letra, barra do player), tema adaptativo opcional pela cor da capa, letra em tela cheia com linhas inativas desfocadas, tabelas de faixas ordenáveis com contagem de reproduções, e tudo personalizável.

## Evidence on Hand

- Sem logo, sem identidade visual e sem capturas de tela ainda.
- Conteúdo real disponível: capas, nomes, artistas, contagens e cores extraídas vindos do catálogo do Spotify em tempo de execução.
- Não há usuários, números de uso nem depoimentos; nada disso deve ser inventado.

## Product Principles

1. Responder na hora: todo comando reflete na tela antes de o Spotify confirmar; nada de espera sem motivo.
2. O teclado alcança tudo o que o mouse alcança.
3. A aparência é do usuário: tema, cor e densidade são ajustáveis.
4. Dizer a verdade sobre os limites: se não há aparelho tocando, ou a sessão caiu, a tela diz isso e diz o que fazer.
5. A música é o conteúdo; a interface sai da frente.
