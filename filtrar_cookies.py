"""Gera cookies_youtube.txt só com os cookies do YouTube, pequeno o bastante para a
variável YT_COOKIES do Vercel (limite de 64 KB).

Uso: python filtrar_cookies.py [cookies.txt]
"""
import os
import sys


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(here, "cookies.txt")
    if not os.path.isfile(src):
        sys.exit(f"Arquivo não encontrado: {src}\nColoque o cookies.txt exportado na pasta do app.")

    with open(src, encoding="utf-8", errors="ignore") as f:
        text = f.read()
    keep = []
    for line in text.splitlines():
        domain = line.split("\t", 1)[0].removeprefix("#HttpOnly_").lstrip(".")
        if line.count("\t") >= 6 and (domain == "youtube.com" or domain.endswith(".youtube.com")):
            keep.append(line)

    if not keep:
        sys.exit("Nenhum cookie do YouTube encontrado. Exporte de novo com o youtube.com aberto e logado.")
    names = {line.split("\t")[5] for line in keep}
    if not names & {"SID", "__Secure-3PSID", "LOGIN_INFO", "SAPISID"}:
        print("Aviso: não achei cookies de login. Confira se você estava logado no YouTube ao exportar.")

    out = os.path.join(os.path.dirname(os.path.abspath(src)), "cookies_youtube.txt")
    data = "# Netscape HTTP Cookie File\n" + "\n".join(keep) + "\n"
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(data)
    print(f"{len(keep)} cookies do YouTube salvos em {out} ({len(data.encode()) / 1024:.1f} KB).")
    print("Copie todo o conteúdo desse arquivo para a variável YT_COOKIES no Vercel.")


if __name__ == "__main__":
    main()
