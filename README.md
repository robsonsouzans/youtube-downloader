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

## Publicar no Vercel

1. Importe este repositório no Vercel. Não é preciso configurar nada: o `vercel.json` já aponta tudo para `api/index.py`.
2. Em **Settings → Environment Variables**, adicione `VERCEL_SUPPORT_LARGE_FUNCTIONS=1`. O FFmpeg e o runtime JavaScript deixam a função maior que o limite padrão de 250 MB.
3. Opcional, mas recomendado: `YT_COOKIES` com o conteúdo de um `cookies.txt` (formato Netscape) de uma conta do YouTube. Isso reduz os bloqueios.
4. Opcional: `YT_PROXY` com um proxy HTTP próprio, se você tiver um.

No modo nuvem, cada arquivo é baixado pelo servidor e enviado ao navegador:
- No **Chrome e no Edge**, você escolhe a pasta Downloads uma vez. O app grava uma subpasta por playlist e pula o que já existe lá.
- Nos outros navegadores, os arquivos vão para os Downloads do navegador. O app lembra o que já baixou.
- No Vercel os arquivos saem sem a capa embutida, porque o FFmpeg embutido não traz o `ffprobe`. Áudio, vídeo e título funcionam normalmente.

> **Atenção:** o YouTube bloqueia com muito mais frequência pedidos que vêm de servidores em nuvem, como os do Vercel, do que pedidos de uma conexão de casa. Sem `YT_COOKIES`, é comum o modo nuvem receber o aviso "confirme que você não é um robô". Para lotes grandes, use o modo local.

## Estrutura

| Arquivo | Para quê |
|---|---|
| `app.py` | Servidor Flask: leitura dos links, downloads, regras de repetidas e de bloqueio |
| `static/index.html` | Interface (tema Doca: doca flutuante e números em destaque) |
| `api/index.py` | Entrada do Vercel |
| `vercel.json` | Rotas, tempo máximo (300 s) e memória da função |
| `Iniciar.bat` | Atalho para rodar no Windows |

## Uso responsável

Baixe apenas conteúdo que é seu ou que você tem permissão para baixar. Baixar vídeos do YouTube pode violar os Termos de Serviço da plataforma e direitos autorais de terceiros.

## Licença

MIT © 2026 Robson Souza
