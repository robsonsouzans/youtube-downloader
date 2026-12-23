# Ressoa

**Suas playlists do YouTube, offline.** Cole o link de um canal, playlist, vídeo ou Shorts, escolha o que quer e baixe em **MP3 (até 320 kbps)** ou **MP4 (até 4K)**. Os arquivos vão para a pasta **Downloads** de quem está usando, com uma subpasta por playlist.

Autor: **Robson Souza**

## O que ele faz

- **Reconhece o link sozinho.** Um canal traz todas as playlists e todos os vídeos. Também aceita playlist, vídeo, `youtu.be` e Shorts, e vários links de uma vez, um por linha.
- **Não baixa repetidas.** Pula o mesmo vídeo em várias playlists, o que já foi baixado antes e arquivos com o mesmo título que já estão na pasta.
- **Mostra o andamento em abas:** Em andamento, Fila, Concluídos, Erros e Pulados, com o motivo de cada erro em português.
- **Evita bloqueio do YouTube.** Baixa poucos vídeos por vez e faz pausas aleatórias. Se o YouTube pedir "confirme que você não é um robô", o lote pausa sozinho (5, 10, 20 e no máximo 30 minutos) e depois retoma.
- **MP3 com capa e dados embutidos.** MP4 em H.264 + AAC, que abre em qualquer player.

## Rodar no seu computador (recomendado)

Precisa de **Python 3.11 ou mais novo**. No Windows, dê dois cliques em `Iniciar.bat`: ele instala o FFmpeg e as dependências e abre `http://127.0.0.1:5000`.

Em outros sistemas:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python app.py
```

No modo local, o servidor grava direto em `~/Downloads/Ressoa`. Em **Ajustes** dá para trocar a pasta, o número de downloads simultâneos e usar o login do YouTube que já está no navegador (o Firefox é o mais confiável).

## Cookies do YouTube (menos bloqueios)

Com uma conta logada, o YouTube bloqueia bem menos. O Ressoa usa **apenas os cookies do youtube.com** e descarta o resto.

### 1. Exportar o cookies.txt

1. Use uma **conta Google secundária**, não a principal. O YouTube pode sinalizar contas que baixam muito.
2. Abra uma **janela anônima**, entre no **youtube.com** e faça login com essa conta.
3. Instale a extensão **"Get cookies.txt LOCALLY"** (código aberto, não envia nada para fora) e libere o uso dela na janela anônima.
4. Com o youtube.com aberto, clique na extensão e use **Export**, que exporta só o site atual. **Não use "Export All Cookies"**: esse botão exporta os logins de todos os sites que você usa e gera um arquivo enorme.
5. **Feche a janela anônima sem sair da conta.** Se você sair da conta, os cookies exportados param de valer.

### 2a. No seu computador

Coloque o `cookies.txt` na **mesma pasta do `Iniciar.bat` e do `app.py`** e reabra o Ressoa. Em **Ajustes → Cookies do YouTube**, deve aparecer "Ativos: N cookies do YouTube". Mesmo que o arquivo tenha cookies de outros sites, o app usa só os do YouTube.

### 2b. No Vercel

A variável `YT_COOKIES` aceita no máximo **64 KB**. Um arquivo com todos os cookies do navegador passa disso (fica perto de 1 MB) e dá erro ao salvar.

1. Coloque o `cookies.txt` na pasta do app e dê dois cliques em **`Cookies para Vercel.bat`**. Ou rode `python filtrar_cookies.py cookies.txt`.
2. Isso gera o `cookies_youtube.txt`, só com o YouTube (alguns KB), e abre o arquivo no Bloco de Notas.
3. No Vercel, vá em **Settings → Environment Variables → Add**. Em **Key**, digite `YT_COOKIES`. Em **Value**, cole **todo** o conteúdo do `cookies_youtube.txt`. Deixe o tipo **Secret** e marque Production (e Preview, se quiser).
4. Clique em **Save** e depois em **Deployments → ⋯ → Redeploy**. A variável só vale a partir de um deploy novo.
5. Abra o app. Em **Ajustes → Cookies do YouTube**, deve aparecer "Ativos: N cookies do YouTube lidos de YT_COOKIES".

**Segurança:** cookies são o seu login. Nunca envie o `cookies.txt` para o GitHub; o `.gitignore` já bloqueia `cookies*.txt`. Apague arquivos exportados com "Export All". Os cookies vencem: se os bloqueios voltarem, exporte de novo.

## Publicar no Vercel

1. Importe este repositório no Vercel. Não é preciso configurar nada: o `vercel.json` já aponta tudo para `api/index.py`.
2. Em **Settings → Environment Variables**, adicione `VERCEL_SUPPORT_LARGE_FUNCTIONS=1`. O FFmpeg e o runtime JavaScript deixam a função maior que o limite padrão de 250 MB.
3. Recomendado: `YT_COOKIES`, como explicado acima.
4. Opcional: `YT_PROXY` com um proxy HTTP próprio, se você tiver um.

No modo nuvem, cada arquivo é baixado pelo servidor e enviado ao navegador:
- No **Chrome e no Edge**, você escolhe a pasta Downloads uma vez. O app grava uma subpasta por playlist e pula o que já existe lá.
- Nos outros navegadores, os arquivos vão para os Downloads do navegador. O app lembra o que já baixou.
- No Vercel os arquivos saem sem a capa embutida, porque o FFmpeg embutido não traz o `ffprobe`. Áudio, vídeo e título funcionam normalmente.

> **Atenção:** o YouTube bloqueia com muito mais frequência pedidos que vêm de servidores em nuvem, como os do Vercel, do que pedidos de uma conexão de casa. Ele bloqueia o IP do servidor, e esperar não resolve. Por isso, no Vercel, o lote **para no primeiro bloqueio** e mostra o motivo, com um botão para tentar de novo mais tarde. Os cookies ajudam, mas não garantem. Para lotes grandes, use o modo local.

## Estrutura

| Arquivo | Para quê |
|---|---|
| `app.py` | Servidor Flask: leitura dos links, downloads, regras de repetidas e de bloqueio |
| `static/index.html` | Interface (tema Doca: doca flutuante e números em destaque) |
| `api/index.py` | Entrada do Vercel |
| `vercel.json` | Rotas, tempo máximo (300 s) e memória da função |
| `Iniciar.bat` | Atalho para rodar no Windows |
| `filtrar_cookies.py` / `Cookies para Vercel.bat` | Gera `cookies_youtube.txt` só com o YouTube, para o `YT_COOKIES` |

## Uso responsável

Baixe apenas conteúdo que é seu ou que você tem permissão para baixar. Baixar vídeos do YouTube pode violar os Termos de Serviço da plataforma e direitos autorais de terceiros.

## Licença

MIT © 2026 Robson Souza
