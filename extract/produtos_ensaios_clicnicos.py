import os
import json
import time
import requests
import pandas as pd

REQUEST_TIMEOUT_SECONDS = 15
API_BASE_URL = "https://consultas.anvisa.gov.br"

HOST = os.getenv("HOST")

MAX_RETRIES = 3
SESSION_RENEW_EVERY = 500

DEFAULT_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Authorization": "Guest",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/147 Safari/537.36"
    ),
    "Referer": "https://consultas.anvisa.gov.br/",
    "Origin": "https://consultas.anvisa.gov.br",
    "Cache-Control": "no-cache",
    "Pragma": "no-cache",
}


def create_session() -> requests.Session:

    session = requests.Session()

    session.headers.update(DEFAULT_HEADERS)

    response = session.get(
        f"{API_BASE_URL}/",
        timeout=REQUEST_TIMEOUT_SECONDS
    )

    response.raise_for_status()

    return session


def recreate_session(old_session: requests.Session | None):

    try:
        if old_session:
            old_session.close()
    except Exception:
        pass

    print("♻️ Recriando sessão...")

    return create_session()


def safe_get_json(session: requests.Session, url: str, params: dict | None = None):

    last_exception = None

    for attempt in range(MAX_RETRIES):

        try:

            response = session.get(url, params=params, timeout=REQUEST_TIMEOUT_SECONDS)

            response.raise_for_status()
            content_type = response.headers.get("content-type", "").lower()

            if "application/json" not in content_type:
                raise Exception(f"Resposta inválida: {content_type}")

            return response.json()

        except Exception as e:

            last_exception = e

            print(
                f"⚠️ Tentativa "
                f"{attempt+1}/{MAX_RETRIES} "
                f"falhou: {e}"
            )

            time.sleep(2)

    raise last_exception


def get_ensaios_clinico(session, ddcmcode, coce) -> tuple[str, dict] | None:
    params = {
        "ddcmcoce": ddcmcode,
        "coce": coce,
    }

    url = f"{API_BASE_URL}/api/ensaio/ensaio"

    response_json = safe_get_json(session=session, url=url, params=params)

    cnpj = response_json.get('cnpj', None)

    if not cnpj: 
        return None, None

    doc = {
        'DDCMCOCE': response_json.get('idDDCM', None),
        'ID_COCE': response_json.get('id', None),
        'PROCESSO': response_json.get('processo', None),
        'NM_PRODUTO': response_json.get('nomeProduto', None),
        'FASE_ESTUDO': response_json.get('faseEstudo', None),
        'DOENCA': response_json.get('cid10', None),
        'SITUACAO': response_json.get('situacao', None),
        'CNPJ': response_json.get('cnpj', None),
        'MOTIVO_PESQUISA': response_json.get('motivoPesquisa', None),
        'TIPO_ESTUDO': response_json.get('tipoEstudo', None),
        'TIPO_MEDICAMENTO': response_json.get('tipoMedicamento', None),
        'CLASSE_TERAPEUTICA': response_json.get('classeTerapeutica', None),
        'INSTITUICOES_PESQUISA': [
            {
                'INSTITUTO': i.get('instituto', None),
                'QUANTIDADE_PACIENTES': i.get('numeroPacientes', None)
            }
            for i in (response_json.get('instituicoesPesquisa') or [])
        ],
    }

    return cnpj, doc


def get_ensaios_clinicos() -> list[dict] | None:

    params = {
        "filter[situacoesEstudo]": "2,6,4,3,7,1,5",
        "count": 50000,
        "page": 1,
    }

    url = f"{API_BASE_URL}/api/ensaio/ensaios"

    result = {}
    session = create_session()
    request_counter = 0

    try:

        while True:

            print(f"📄 Página {params['page']}")

            response_json = safe_get_json(session=session, url=url, params=params)

            content = response_json.get("content", [])

            if not content:
                break

            print(f"✅ {len(content)} ensaios clínicos encontrados na página {params['page']}")

            for i, c in enumerate(content):
                print(f"   - Processando ensaio clínico {i+1}/{len(content)} (DDCM: {c.get('idDDCM', None)}, COCE: {c.get('id', None)})")
                if (request_counter > 0 and request_counter % SESSION_RENEW_EVERY == 0):
                    session = recreate_session(session)
                
                ddcmcode = c.get("idDDCM", None)
                coce = c.get("id", None)
                if not ddcmcode or not coce:
                    print(f"   - Pular ensaio clínico {i+1}/{len(content)} (DDCM: {ddcmcode}, COCE: {coce})")
                    continue

                cnpj, doc = get_ensaios_clinico(session=session, ddcmcode=ddcmcode, coce=coce)
                if cnpj and doc:
                    if cnpj not in result:
                        result[cnpj] = []

                    result[cnpj].append(doc)

                request_counter += 1

            params["page"] += 1

        return result
    finally:

        try:
            session.close()
        except Exception:
            pass
    
    return None


def main():

    print('Iniciando extração de ensaios clínicos...')

    ensaios = get_ensaios_clinicos()

    if not ensaios:
        print("Nenhum ensaio clínico encontrado.")
        return

    with open("files_anvisa/ensaio_clinico.json", "w", encoding="utf-8") as f:
        json.dump(ensaios, f, ensure_ascii=False, indent=4)

    print("Extração de ensaios clínicos concluída!")

if __name__ == "__main__":
    main()