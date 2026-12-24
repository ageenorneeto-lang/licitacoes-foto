import html, json, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import agente_licitacoes_foto as ag

UFS = ["SP", "PR", "MG"]  # acrescente estados, ex.: ["SP", "PR", "MS"]

achados, falhas = {}, 0
for uf in UFS:
    a, f = ag.buscar(uf, 180)
    achados.update(a)
    falhas += f
if falhas and not achados:
    sys.exit("O PNCP não respondeu. A página anterior foi mantida.")

arq = Path("vistas.json")
vistas = json.loads(arq.read_text()) if arq.exists() else {}
agora = datetime.now(timezone(timedelta(hours=-3)))
for i in achados:
    vistas.setdefault(i, agora.date().isoformat())
arq.write_text(json.dumps(vistas))

e = lambda v: html.escape(str(v))
cartoes = "".join(
    f"<article><b>{'NOVA · ' if vistas[x['id']] == agora.date().isoformat() else ''}"
    f"{e(x['municipio'])}/{e(x['uf'])}</b> · {e(x['tipo'])}<br>Encerra: {e(x['encerra'])}"
    f"<br>Valor estimado: {e(x['valor_estimado'] or 'não informado')}"
    f"<p>{e(x['objeto'])}</p><a href='{e(x['link'])}'>Abrir edital</a></article>"
    for x in sorted(achados.values(), key=lambda x: x["encerra"] or "9999"))
aviso = "<p><b>Atenção: busca incompleta nesta atualização.</b></p>" if falhas else ""

Path("site").mkdir(exist_ok=True)
Path("site/index.html").write_text(f"""<!doctype html><html lang="pt-BR"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Licitações de Fotografia</title>
<style>body{{font-family:sans-serif;max-width:720px;margin:auto;padding:16px}}
article{{border:1px solid #ccc;border-radius:8px;padding:12px;margin:12px 0}}
input{{width:100%;padding:10px;box-sizing:border-box}}</style>
<h1>Licitações de Fotografia</h1>
<p>{len(achados)} em aberto · atualizado em {agora:%d/%m/%Y %H:%M}</p>{aviso}
<input placeholder="Filtrar por cidade ou palavra" oninput="for(const a of document.querySelectorAll('article'))a.hidden=!a.textContent.toLowerCase().includes(this.value.toLowerCase())">
{cartoes}</html>""", encoding="utf-8")
