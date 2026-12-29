# vibelle-instagram

Robô que publica o @sejavibelle no horário da grade, pela API oficial do Instagram.

- `agenda.json`: o que sai, quando (horário de São Paulo), tipo e legenda.
- `media/`: as artes (JPEG) e os Reels (MP4). Precisam estar públicas para a Meta buscar.
- `publicados.json`: registro do que já saiu (o robô atualiza sozinho).
- O GitHub Actions roda a cada 15 minutos. Segredo necessário: `IG_TOKEN`.

## Aprovação
Só sai o que tiver `"aprovado": true` no agenda.json. Tudo entra como `false` até o Pereira aprovar.

## Fluxo DESPERTAR (ligado em 29/12/2026; para desligar, "ligado": false em despertar.json)
`despertar.py` + `despertar.json`: quem comenta "Despertar" recebe no direct uma única mensagem, com o link de A Carta (sejavibelle.com.br/acarta), e uma resposta pública. `relogio.yml` (com `relogio.sh`) procura comentários a cada 4 minutos enquanto `ligado` for true; com false ele para sozinho. Com o relógio em marcha, não use o modo `rodar` à mão. O estado fica cifrado no ramo `despertar-estado`. Testes sem rede: `python3 -m unittest discover testes`.
