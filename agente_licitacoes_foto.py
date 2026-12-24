#!/usr/bin/env python3
"""Agente de licitações de fotografia em prefeituras (fonte: PNCP, API pública).

Uso:
  python agente_licitacoes_foto.py                 # Brasil inteiro
  python agente_licitacoes_foto.py --uf SP PR      # só alguns estados

Precisa apenas de Python 3.8+. Não usa bibliotecas externas nem chave.
"""
import argparse, csv, json, re, sys, time, traceback, unicodedata
import urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

API = "https://pncp.gov.br/api/consulta/v1/contratacoes/proposta"
PASTA = Path(__file__).resolve().parent
HISTORICO = PASTA / "licitacoes_vistas.json"

# Termos pesquisados (sem acento). Edite à vontade.
TERMOS = r"fotograf|fotojornal|cobertura fotografica|ensaio fotografico|filmagem|audiovisual"
# Indícios de que é compra de equipamento, e não contratação de serviço
EQUIPAMENTO = r"aquisicao.{0,80}(camera|maquina fotografica|equipamento|material|lente|tripe)"


def normalizar(texto):
    sem_acento = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore")
    return sem_acento.decode().lower()


def baixar(params):
    url = API + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json",
                                               "User-Agent": "agente-licitacoes"})
    for tentativa in range(5):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                if r.status == 204:
                    return {}
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):
                raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            pass
        time.sleep(3 * (tentativa + 1))
    return None  # falhou após todas as tentativas


def analisar(c):
    """Devolve um resumo se for de prefeitura/município e do ramo; senão None."""
    orgao = c.get("orgaoEntidade") or {}
    if orgao.get("esferaId") != "M":
        return None
    objeto = c.get("objetoCompra") or ""
    texto = normalizar(objeto + " " + (c.get("informacaoComplementar") or ""))
    if not re.search(TERMOS, texto):
        return None
    fim = c.get("dataEncerramentoProposta") or ""
    if fim and fim < datetime.now().isoformat():
        return None
    local = c.get("unidadeOrgao") or {}
    return {
        "id": c.get("numeroControlePNCP"),
        "tipo": "Equipamento" if re.search(EQUIPAMENTO, texto) else "Serviço/outros",
        "encerra": fim.replace("T", " ")[:16],
        "uf": local.get("ufSigla", ""),
        "municipio": local.get("municipioNome", ""),
        "orgao": orgao.get("razaoSocial", ""),
        "modalidade": c.get("modalidadeNome", ""),
        "valor_estimado": c.get("valorTotalEstimado") or "",
        "objeto": " ".join(objeto.split()),
        "link": "https://pncp.gov.br/app/editais/{}/{}/{}".format(
            orgao.get("cnpj"), c.get("anoCompra"), c.get("sequencialCompra")),
    }


def buscar(uf, dias):
    achados, falhas, pagina = {}, 0, 1
    params = {"dataFinal": (date.today() + timedelta(days=dias)).strftime("%Y%m%d"),
              "tamanhoPagina": 50}
    if uf:
        params["uf"] = uf
    total = 1
    while pagina <= total:
        dados = baixar({**params, "pagina": pagina})
        if dados is None:
            falhas += 1
            if pagina == 1:
                break
        else:
            total = dados.get("totalPaginas", 0)
            for c in dados.get("data", []):
                item = analisar(c)
                if item:
                    achados[item["id"]] = item
        print(f"\r{uf or 'Brasil'}: página {pagina}/{total} | {len(achados)} encontradas",
              end="", flush=True)
        pagina += 1
        time.sleep(0.3)
    print()
    return achados, falhas


def main():
    ap = argparse.ArgumentParser(description="Licitações de fotografia em aberto")
    ap.add_argument("--uf", nargs="*", default=[], help="siglas, ex.: SP PR MS")
    ap.add_argument("--dias", type=int, default=180, help="horizonte de encerramento")
    args = ap.parse_args()

    achados, falhas = {}, 0
    for uf in [u.upper() for u in args.uf] or [None]:
        a, f = buscar(uf, args.dias)
        achados.update(a)
        falhas += f

    try:
        vistas = set(json.loads(HISTORICO.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        vistas = set()

    lista = sorted(achados.values(), key=lambda x: x["encerra"] or "9999")
    for item in lista:
        item["nova"] = "SIM" if item["id"] not in vistas else ""

    saida = PASTA / f"licitacoes_foto_{date.today()}.csv"
    campos = ["nova", "tipo", "encerra", "uf", "municipio", "orgao",
              "modalidade", "valor_estimado", "objeto", "link", "id"]
    with open(saida, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos, delimiter=";")
        w.writeheader()
        w.writerows(lista)
    HISTORICO.write_text(json.dumps(sorted(vistas | set(achados))), encoding="utf-8")

    for item in [i for i in lista if i["nova"]]:
        print(f"\n[NOVA] {item['municipio']}/{item['uf']} | encerra {item['encerra']}"
              f"\n  {item['objeto'][:160]}\n  {item['link']}")
    print(f"\n{len(lista)} licitações em aberto. Planilha: {saida}")
    if falhas:
        print(f"ATENÇÃO: {falhas} página(s) falharam. O resultado está incompleto; rode de novo.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nBusca interrompida.")
    except Exception:
        erro = traceback.format_exc()
        print("\nOCORREU UM ERRO:\n" + erro)
        try:
            (PASTA / "erro.txt").write_text(erro, encoding="utf-8")
        except OSError:
            pass
    finally:
        if sys.stdin and sys.stdin.isatty():
            input("\nPressione Enter para fechar...")
