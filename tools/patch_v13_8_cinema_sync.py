#!/usr/bin/env python3
"""V13.8 · corrige o vídeo do telão que trava (fica só o áudio) no modo cinema.

No modo cinema o <video> sai do slide e vai para #cinema. A sincronização do telão
procurava o vídeo dentro do slide (e calculava o índice pelo .slide ancestral), então:
  - o telão recebia "play" mas não achava o player e ficava parado no frame inicial;
  - o apresentador parava de mandar a correção de deriva de 1 s durante o cinema;
  - ao sair do cinema, o telão não pausava o vídeo dele.

Uso:
  python tools/patch_v13_8_cinema_sync.py docs/payload.bin docs/payload.bin   (pede a senha; recifra com ela)
  python tools/patch_v13_8_cinema_sync.py ENTRADA.html SAIDA.html             (HTML local, fora do repositório)
"""
import getpass, os, sys
from pathlib import Path
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC


def derive(secret, salt):
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=600000).derive(secret.encode('utf-8'))

PATCHES = [
    # 1) helpers: find a slide's player even while it is in #cinema, and the slide of a player
    ("const cine={queued:null,on:false,frame:null,ph:null,gloss:null,glossHome:null,raf:0,slide:-1};",
     "const cine={queued:null,on:false,frame:null,ph:null,gloss:null,glossHome:null,raf:0,slide:-1};\n"
     "// V13.8 · in cinema mode the player lives in #cinema, outside its slide\n"
     "function slideVideo(i){const v=$('slides').children[i]?.querySelector('video');if(v)return v;"
     "const f=cine.frame;return f&&cine.slide===i?f.querySelector('video'):null}\n"
     "function videoSlide(v){const s=v.closest('.slide');return s?Number(s.dataset.index):cine.slide}"),
    # 2) presenter → telão: slide index of a player that is in #cinema
    ("const s=v.closest('.slide');\n telaoSend({kind:'video',index:Number(s?.dataset.index),",
     "telaoSend({kind:'video',index:videoSlide(v),"),
    # 3) 1 s drift correction keeps running during cinema
    ("setInterval(()=>{activeSlide()?.querySelectorAll('video').forEach(v=>{if(!v.paused)videoState(v)})},1000);",
     "setInterval(()=>{const v=slideVideo(idx);if(v&&!v.paused)videoState(v)},1000);"),
    # 4) telão finds its player in #cinema
    ("const v=$('slides').children[d.index]?.querySelector('video');if(!v)return;\n  const drift",
     "const v=slideVideo(d.index);if(!v)return;\n  const drift"),
    # 5) leaving cinema also pauses the telão player (its pause message may arrive after the frame moved)
    (" if(!TELAO){v.pause();telaoSend({kind:'cinema',on:false,index:cine.slide,mode})}",
     " v.pause();if(!TELAO)telaoSend({kind:'cinema',on:false,index:cine.slide,mode});"),
]


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    secret = None
    if src.suffix == '.bin':
        data = src.read_bytes()
        if data[:4] != b'RDR1':
            raise SystemExit('Arquivo não está no formato RDR1.')
        secret = getpass.getpass('Senha de acesso: ')
        try:
            html = AESGCM(derive(secret, data[4:20])).decrypt(data[20:32], data[32:], None).decode('utf-8')
        except Exception:
            raise SystemExit('Senha incorreta (ou arquivo corrompido).')
    else:
        html = src.read_text(encoding='utf-8')
    if 'function slideVideo(' in html:
        raise SystemExit('Este HTML já tem a correção V13.8.')
    for i, (old, new) in enumerate(PATCHES, 1):
        n = html.count(old)
        if n != 1:
            raise SystemExit(f'Trecho {i} encontrado {n} vezes (esperado 1): o HTML não é a V13.7?')
        html = html.replace(old, new)
    if secret is not None:
        salt, nonce = os.urandom(16), os.urandom(12)
        out.write_bytes(b'RDR1' + salt + nonce + AESGCM(derive(secret, salt)).encrypt(nonce, html.encode('utf-8'), None))
    else:
        out.write_text(html, encoding='utf-8')
    print(f'{len(PATCHES)} correções aplicadas → {out}')


if __name__ == '__main__':
    main()
