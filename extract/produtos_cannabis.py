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


def get_cannabis() -> list[dict] | None:

    params = {
        "filter[prescricoes]": "537,538",
        "count": 50000,
        "page": 1,
    }

    url = f"{API_BASE_URL}/api/consulta/cannabis/produtos"

    result = []
    session = create_session()
    request_counter = 0

    try:

        while True:

            if (request_counter > 0 and request_counter % SESSION_RENEW_EVERY == 0):
                session = recreate_session(session)

            print(f"📄 Página {params['page']}")

            response_json = safe_get_json(session=session, url=url, params=params)

            content = response_json.get("content", [])

            if not content:
                break
            
            result += [
                {
                    'NM_PRODUTO': c.get('produto', {}).get('nome', None),
                    'NR_PROCESSO': c.get('produto', {}).get('numeroRegistro', None),
                    'VENCIMENTO': c.get('produto', {}).get('mesAnoVencimentoFormatado', None),
                    'PRINCIPIO_ATIVO': c.get('produto', {}).get('principioAtivo', None),
                    'SITUACAO': c.get('produto', {}).get('situacaoApresentacao', None),
                    'DT_REGISTRO': c.get('produto', {}).get('dataRegistro', None),
                    'CNPJ': c.get('empresa', {}).get('cnpj', None),
                    'PROCESSO': c.get('processo', {}).get('numero', None)
                }
                for c in content
            ]

            request_counter += 1
            params["page"] += 1
        
        return result

    finally:

        try:
            session.close()
        except Exception:
            pass
    
    return None


def validate_cannabis(cannabis: list[dict]) -> dict:

    df = pd.DataFrame(cannabis)
    df['DT_REGISTRO'] = pd.to_datetime(
        df['DT_REGISTRO'],
        errors='coerce',
        utc=True
    )    
    df['DT_REGISTRO'] = df['DT_REGISTRO'].dt.strftime('%m/%Y')

    columns = df.columns
    for col in columns:
        df[col] = df[col].str.lower()

    cannabis = {
        cnpj: grupo.drop(columns=["CNPJ"]).to_dict(orient="records")
        for cnpj, grupo in df.groupby("CNPJ")
    }

    return cannabis


def main():

    print("Iniciando extração de produtos à base de cannabis...")

    cannabis = get_cannabis()
    cannabis = validate_cannabis(cannabis)

    if not cannabis:
        print("Nenhum cannabis encontrado.")
        return

    with open("files_anvisa/cannabis.json", "w", encoding="utf-8") as f:
        json.dump(cannabis, f, ensure_ascii=False, indent=4)

    print("Extração de produtos à base de cannabis concluída!")

if __name__ == "__main__":
    main()