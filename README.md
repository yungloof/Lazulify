# Lazulify

Um player do Spotify para desktop: rápido, personalizável e bonito. Ultramar noturno, com um único veio dourado marcando o que está tocando.

O Lazulify navega o catálogo e a sua biblioteca, comanda a reprodução em qualquer aparelho com Spotify, toca os arquivos de música que você já tem no computador, mostra letra sincronizada, tem uma tela imersiva, estatísticas de escuta e controle completo pelo teclado. Ele é construído sobre a [SpotAPI](https://github.com/Aran404/SpotAPI) e roda inteiro no seu computador.

## Instalar

Precisa de Windows 10 ou 11 e de Python 3.11 ou mais novo. O WebView2, que desenha a janela, já vem com o Windows atualizado.

```powershell
py -3.11 -m venv .venv
```

```powershell
.venv\Scripts\python.exe -m pip install -e ".[desktop]"
```

A interface já vem compilada em `lazulify/web`, então quem só usa não precisa do Node.

## Abrir

Dê dois cliques em `Lazulify.cmd`, ou rode:

```powershell
.venv\Scripts\python.exe -m lazulify
```

Para conhecer o aplicativo sem conta, com reprodução simulada e sem som:

```powershell
.venv\Scripts\python.exe -m lazulify --demo
```

| Opção | O que faz |
| --- | --- |
| `--demo` | Reprodução simulada, sem conta e sem áudio. |
| `--serve` | Só o servidor local, sem janela. Com `--open`, abre no navegador. |
| `--port N` | Porta local preferida (padrão 47800). |
| `--dev` | Aceita a interface servida pelo Vite, para desenvolvimento. |
| `--verbose` | Mais detalhes no terminal. |

## Entrar com sua conta

Em **Configurações › Conta**, clique em **Entrar com Spotify**. Abre uma janela com a página oficial de login do Spotify; você digita sua senha lá, não no Lazulify. Depois do login a janela fecha sozinha.

O Lazulify lê dessa janela só a sessão (`sp_dc`) e a entrega à SpotAPI na memória. Ela fica guardada no perfil privado do aplicativo, em `%APPDATA%\Lazulify\webview`, do mesmo jeito que um navegador guarda um login. **Sair da conta**, nas Configurações, apaga essa sessão. Cada pessoa usa a própria conta no próprio computador.

Se o login com Google ou Facebook não abrir dentro da janela, entre com e-mail e senha do Spotify.

## Onde o som sai

O Lazulify não decodifica áudio do Spotify. O som do Spotify sempre sai de um player oficial, e você escolhe qual no seletor de aparelhos (tecla `D`):

- **Motor de áudio embutido.** O web player oficial do Spotify roda numa janela oculta do próprio Lazulify e aparece como um aparelho. Liga e desliga em Configurações › Áudio.
- **Qualquer aparelho com Spotify aberto.** Celular, o aplicativo oficial no PC, caixa de som, TV.

O que a sua conta pode ou não fazer no web player do Spotify vale aqui também.

Os seus próprios arquivos são a exceção: eles tocam direto neste computador, sem passar pelo Spotify. Veja **Arquivos locais**, logo abaixo.

## Arquivos locais

A página **Arquivos locais** toca músicas que já estão no seu computador: MP3, FLAC, Ogg Vorbis, Opus, M4A, AAC e WAV.

- **A pasta.** O padrão é `Music\Lazulify` dentro da sua pasta de usuário (a pasta Músicas do Windows). **Escolher pasta** abre o seletor de pastas do Windows para você apontar qualquer outra; subpastas entram junto. **Abrir pasta** mostra a pasta no Explorador, **Atualizar** lê tudo de novo e **Usar pasta padrão** desfaz a troca. Sem a janela do aplicativo (`--serve`), o botão vira **Trocar pasta** e você cola o caminho.
- **Tags e capa.** Título, artista, álbum, número da faixa, ano e capa vêm das tags de cada arquivo. Sem capa embutida, vale um `cover.jpg`, `folder.jpg` ou `front.jpg` na mesma pasta.
- **Arquivo sem tags.** O nome vem do arquivo (`07 Nome da faixa.mp3`) e da pasta (`Artista - Álbum`). A página avisa quantas faixas foram lidas assim.
- **Arquivo corrompido.** Fica fora da lista e aparece num aviso no fim da página. O resto da pasta é lido normalmente.
- **Quanto tem.** O topo da página mostra faixas, álbuns, duração e espaço em disco.

Não existe banco de dados: a pasta é o índice. A primeira leitura abre cada arquivo (alguns segundos em bibliotecas com milhares de faixas); depois disso só os arquivos novos ou alterados são relidos.

### Uma origem por faixa

Antes de tocar qualquer faixa, o Lazulify pergunta ao servidor local de onde vem o som e toca a resposta:

- `local`: existe um arquivo na sua pasta. Toca neste computador, pelo próprio Lazulify, e aparece como **Este computador** no seletor de aparelhos.
- `web`: não existe. Toca pelo Spotify, como sempre.

Isso vale para o aplicativo inteiro. Se você pedir no Spotify uma música que também está na sua pasta (mesmo artista e título, duração parecida), é o seu arquivo que toca, com a capa, a letra e o coração da faixa do Spotify.

Limites de hoje:

- A origem é decidida quando você escolhe uma faixa. Se você manda tocar um álbum ou playlist inteiro do Spotify, ou quando o Spotify avança sozinho para a próxima, as faixas tocam pelo Spotify mesmo que você tenha o arquivo.
- A fila é de quem está tocando. Arquivos locais não entram na fila do Spotify, e quando uma faixa da fila local só existe no Spotify, o Spotify assume dali em diante.
- Arquivos locais não têm coração nem página de álbum ou artista: isso pertence ao catálogo do Spotify.
- A letra de um arquivo local vem primeiro do próprio arquivo (veja Letra, abaixo).

## Navegar

A barra lateral tem três partes, no desenho do [Sonora](https://github.com/sonorahq/sonora):

- **Lugares:** Início, Buscar, Recentes e Estatísticas.
- **Biblioteca:** Músicas curtidas, Álbuns, Artistas, Playlists e Arquivos locais. Álbuns, Artistas e Playlists abrem em grade, com filtro por nome e ordem por recentes, nome ou artista/criador. Bibliotecas grandes carregam página a página, sem travar a tela.
- **Fixados:** o que você escolheu deixar a um clique. Clique com o botão direito em um álbum, playlist ou artista (ou use o menu `…` da página) e escolha **Fixar na barra lateral**. O que já está fixado no Spotify entra sozinho na primeira vez. Os fixados ficam só neste computador e podem ser ordenados pela ordem em que você fixou, por nome ou por tipo.

Prefere a lista completa da biblioteca na barra, como no Spotify? Troque em **Configurações › Aparência › Barra lateral**.

**Recentes** mostra as faixas que tocaram no Lazulify (do Spotify e dos seus arquivos, guardadas só neste computador, até 150) e, com conta, os álbuns, playlists e artistas que a sua conta tocou em qualquer aparelho.

As páginas de álbum, artista e playlist abrem com **Tocar**, tocar em ordem aleatória (a primeira faixa é a primeira da lista; as seguintes vêm embaralhadas), salvar e o menu `…`. Artistas que têm foto de capa no Spotify aparecem com ela no topo. Na barra de cima, a seta circular pede de novo tudo que está na tela, e o último botão abre e fecha o painel de fila e letra.

**Capa de perto.** Clique na capa de um álbum ou playlist (ou na foto de um artista) para vê-la grande; nos cartões e nas faixas, o botão direito tem **Ver capa**. Capas de álbum abrem em 2000 px quando o Spotify tem esse tamanho. **Salvar** grava o arquivo na sua pasta de Downloads, com o nome do álbum, sem substituir nada que já esteja lá. **Copiar** põe a imagem na área de transferência, pronta para colar. `Esc` fecha.

## Letra

A ordem é sempre a mesma, e para na primeira letra com marcação de tempo:

1. **A letra da sua conta no Spotify**, ou, para um arquivo local, **a letra que vem com ele**: um `.lrc` com o mesmo nome ao lado do arquivo, ou a letra gravada nas tags.
2. **LRCLIB**, base aberta mantida pela comunidade.
3. **KuGou**, serviço chinês de música com muitas letras sincronizadas, inclusive brasileiras. Ele guarda várias transcrições da mesma música: tradução para o chinês de música que não é chinesa é descartada, e transcrição feita por máquina só entra quando não existe uma feita por gente, com o crédito "KuGou (transcrição automática)".
4. **NetEase Cloud Music**, que tem muito pop internacional sincronizado. Responde de forma irregular.
5. **lyrics.ovh**, só o texto, sem tempo. Entra quando ninguém mais tem a letra.

KuGou e NetEase só valem quando título, artista e duração (com 3 segundos de folga) batem com a faixa; se não batem, o resultado é descartado. As linhas de crédito que esses serviços põem no começo (produtor, compositor, "Título - Artista") são retiradas.

Se a letra oficial existe mas não tem marcação de tempo, o Lazulify ainda procura uma sincronizada nas fontes seguintes e fica com a oficial se não achar. Para essas fontes vão apenas o nome da faixa, o artista, o álbum e a duração. Nada da sua conta é enviado.

**Genius e Letras não são consultados pelo Lazulify.** Os dois só respondem a navegadores (devolvem uma verificação anti-robô para qualquer outro programa), e contornar isso não é algo que este projeto faz. Quando nenhuma fonte tem a letra, o aviso traz os botões **Procurar no Genius** e **Procurar no Letras**, que abrem a busca no seu navegador.

Em **Configurações › Letra** você liga e desliga cada fonte e o desfoque das linhas distantes. Trechos instrumentais longos aparecem como três notas que acendem conforme o trecho passa.

## Atalhos

| Tecla | Ação |
| --- | --- |
| `Espaço` | Tocar ou pausar |
| `Ctrl` `→` / `Ctrl` `←` | Próxima / anterior |
| `Shift` `→` / `Shift` `←` | Avançar / voltar 5 segundos |
| `Ctrl` `↑` / `Ctrl` `↓` | Volume |
| `M` | Mudo |
| `C` | Curtir a faixa atual |
| `S` / `R` | Aleatório / repetir |
| `L` / `Q` | Letra / fila |
| `F` | Tela imersiva |
| `D` | Aparelhos |
| `Ctrl` `K` | Paleta de comandos |
| `/` | Buscar |
| `Ctrl` `B` | Recolher a barra lateral |
| `Ctrl` `,` | Configurações |
| `Alt` `←` / `Alt` `→` | Voltar / avançar |

A paleta de comandos (`Ctrl` `K`) faz tudo isso e também busca músicas, artistas, álbuns e playlists.

## Personalizar

Em **Configurações › Aparência**: três temas (Lápis-lazúli, Abissal para telas OLED, Calcita claro), quatro cores para o veio (Pirita, Cobre, Malaquita, Rubelita), cor de fundo que acompanha a capa, barra lateral com fixados ou com a biblioteca inteira, densidade das listas e dos cabeçalhos, tamanho da letra, movimento reduzido e as colunas da tabela de faixas. Em **Configurações › Letra**: as fontes de letra e o desfoque das linhas distantes.

## O que ele não faz

- **Não baixa faixas do Spotify.** O áudio do Spotify é protegido, e extrair esses arquivos seria burlar essa proteção. Para ouvir sem internet, use o download do aplicativo oficial. A página Arquivos locais toca só o que já é seu.
- **Não é um produto do Spotify**, nem tem relação com a empresa.
- A SpotAPI usa os mesmos endereços que o web player do Spotify, sem chave oficial. O Spotify pode mudar esses endereços sem aviso, e aí alguma tela para de funcionar até a SpotAPI ser atualizada. Usar um cliente não oficial pode contrariar os termos de uso do Spotify; use com a sua própria conta e por sua conta.

## Desenvolver

A interface fica em `frontend/` (React, TypeScript, Vite) e precisa do Node 22 ou mais novo.

```powershell
npm --prefix frontend install
```

Em um terminal, o servidor local em modo demonstração:

```powershell
.venv\Scripts\python.exe -m lazulify --serve --demo --dev
```

Em outro, a interface com recarga automática, em http://localhost:5173:

```powershell
npm --prefix frontend run dev
```

Para gerar a interface que o aplicativo usa de verdade:

```powershell
npm --prefix frontend run build
```

### Empacotar para Windows

Para mandar o Lazulify a quem não tem Python: gere a interface (o comando acima), instale o PyInstaller no ambiente e rode o script de empacotamento na raiz do projeto.

```powershell
.venv\Scripts\python.exe -m pip install pyinstaller
```

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

Em menos de um minuto sai `dist\Lazulify\Lazulify.exe`, numa pasta de cerca de 35 MB, sem janela de terminal. Para compartilhar, compacte a pasta `dist\Lazulify` inteira: o `.exe` não funciona sem a pasta `_internal` ao lado.

Quem recebe precisa de Windows 10 ou 11 de 64 bits com o WebView2 Runtime da Microsoft, que já vem no Windows 11 e no Windows 10 atualizado. As configurações de cada pessoa ficam em `%APPDATA%\Lazulify`, fora da pasta. O executável não é assinado, então o Windows pode pedir confirmação na primeira abertura.

Se o app empacotado não abrir, veja `%APPDATA%\Lazulify\lazulify.log` ou rode `packaging\build.ps1 -Console`, que gera em `dist\Lazulify-console` um gêmeo com terminal para ler o erro.

### Instalador

O instalador é o que o LazuliHub baixa e atualiza. Empacote primeiro com `packaging\build.ps1` e depois rode:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\installer.ps1
```

Saem em `dist\instalador` o `Lazulify-Setup-<versão>.exe`, de cerca de 14 MB, e o `latest.yml` que o Hub lê (`version`, `path` e `sha512`); os dois vão juntos para a pasta de downloads. A versão vem de `lazulify\__init__.py`. Precisa do NSIS 3 (`makensis`) no PATH, em Arquivos de Programas ou na cópia que o Tauri guarda em `%LOCALAPPDATA%\tauri\NSIS`.

O instalador é por usuário, em português, não pede senha de administrador e instala em `%LOCALAPPDATA%\Programs\Lazulify`, com atalhos no Menu Iniciar e na área de trabalho. Instalar por cima atualiza: se o Lazulify estiver aberto, o assistente pede para fechar e tentar de novo. A pasta `%APPDATA%\Lazulify` nunca é tocada, nem na desinstalação. O instalador não é assinado.

### Como é por dentro

| Caminho | O que é |
| --- | --- |
| `lazulify/service.py` | O núcleo: sessão, catálogo, biblioteca, cache. |
| `lazulify/players.py` | Reprodução: Spotify Connect de verdade e o player simulado. |
| `lazulify/sources.py` | A origem de cada faixa: `resolve_source(track)` devolve um `Source` (`local` ou `web`). Também é a biblioteca da pasta de música. |
| `lazulify/tags.py` | Leitura de tags e capas com mutagen. É o único módulo que conhece o mutagen. |
| `lazulify/server.py` | API local (`/api/*`), os arquivos de música (`/media/<caminho>`, com `Range`) e o canal de eventos (`/ws`), só em `127.0.0.1`. |
| `lazulify/desktop.py` | A janela nativa, o login, o motor de áudio e o seletor de pasta do sistema. |
| `lazulify/covers.py` | Salvar uma capa: de onde a imagem pode vir (só dos servidores de imagem do Spotify ou do próprio arquivo local), o nome do arquivo e a pasta de Downloads. |
| `lazulify/lyrics.py` | Letras: a ordem das fontes (Spotify ou arquivo, LRCLIB, KuGou, NetEase, lyrics.ovh), a conferência de cada resposta e o cache em disco. |
| `frontend/src/` | A interface: `views/` são as telas, `components/` as peças, `lib/` o estado. |
| `frontend/src/lib/pins.ts`, `recent.ts` | Os fixados da barra lateral e o histórico do que tocou aqui, guardados no navegador da janela. |
| `frontend/src/lib/engines.ts` | Os dois motores de som (Spotify e o `<audio>` da janela) e o ponto único que resolve a origem e entrega a faixa ao motor certo. |
| `packaging/` | A receita do PyInstaller (`lazulify.spec`), o ponto de entrada do executável (`launcher.py`), o script que gera `dist\Lazulify` (`build.ps1`) e o instalador NSIS com o `latest.yml` do LazuliHub (`installer.nsi`, `installer.ps1`). |
| `scripts/make_icon.py` | Gera o ícone do aplicativo (`icon.png` e `icon.ico`) a partir do desenho em `scripts/logo.png`, recortando o fundo. Precisa do Pillow, só para rodar o script. |
| `DESIGN.md`, `PRODUCT.md` | O sistema visual e o contexto do produto. |

## Licença

GPL-3.0-or-later, a mesma da SpotAPI.
