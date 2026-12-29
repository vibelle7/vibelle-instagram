#!/bin/bash
# Chamado por relogio.yml. Sai com erro (o GitHub avisa por e-mail) quando um envio precisa de conferência humana.
case "${ENSAIO:-0}" in 1|2|3) ensaio=$ENSAIO; intervalo=15; duracao=40 ;; *) ensaio=0; intervalo=${INTERVALO:-240}; duracao=${DURACAO:-19800} ;; esac
ligado() { python3 -c 'import json,sys; sys.exit(json.load(open("despertar.json"))["ligado"] is not True)'; }
proxima() { gh workflow run relogio.yml --ref main -f "ensaio=$1" >/dev/null && echo "próxima rodada chamada"; }
seguidas=0; aviso=0
while [ $SECONDS -lt $duracao ]; do
  # Lê de novo a chave geral: desligar vale já na próxima volta.
  git fetch -q --depth=1 origin main && git reset -q --hard FETCH_HEAD || echo "sem rede para conferir a chave geral"
  if ! ligado && [ $ensaio = 0 ]; then echo "desligado: relógio parado"; exit $aviso; fi
  if python3 despertar.py; then
    seguidas=0; [ $aviso = 1 ] && break
  else
    aviso=1; seguidas=$((seguidas + 1))
    # Falha repetida: para sem chamar a próxima, para não encher de avisos. O horário recomeça depois.
    [ $seguidas -ge 3 ] && exit 1
  fi
  sleep $intervalo
done
if [ $ensaio != 0 ]; then proxima $((ensaio - 1)); else proxima 0; fi || aviso=1
exit $aviso
