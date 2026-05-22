import json
import os, re, time, requests
from datetime import datetime
import pandas as pd

REQUEST_TIMEOUT_SECONDS = 60
API_BASE_URL = "https://consultas.anvisa.gov.br"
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


def get_cosmeticos(tipo:str) -> list[dict] | None:

    params = {
        "count": 25_000,
        "filter[dataFinal]": datetime.now().isoformat(),
        "filter[dataInicial]": "1900-01-01T03:06:28.000Z",
        "page": 1,
    }

    url = f"{API_BASE_URL}/api/consulta/cosmeticos/{tipo}"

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
                    'NM_PRODUTO': c.get("nomeProduto", None),
                    'CNPJ': c.get("cnpjEmpresa", None),
                    'PROCESSO': c.get('processo', None),
                    'SITUACAO': c.get('situacaoProdutoFormatado', None),
                    'TIPO_PETICAO': c.get('tipoPeticao', None),
                    'VENCIMENTO': c.get('vencimento', None),
                    'TIPO_PRODUTO': tipo,
                }
                for c in content
            ]

            request_counter += 1
            params["page"] += 1
        
        return result

    except Exception as e:

        print(f"❌ Erro ao obter dados: {e}")

    finally:

        try:
            session.close()
        except Exception:
            pass
    
    return None


def validate_cosmesticos(cosmeticos: list[dict]) -> list[dict]:

    df = pd.DataFrame(cosmeticos)
    df['VENCIMENTO'] = pd.to_datetime(
        df['VENCIMENTO'],
        errors='coerce',
        utc=True
    )  
    df['VENCIMENTO'] = pd.to_datetime(df['VENCIMENTO'], errors='coerce').dt.strftime('%m/%Y')
        
    columns = df.columns
    for col in columns:
        df[col] = df[col].str.lower()

    cosmeticos = {
        cnpj: grupo.drop(columns=["CNPJ"]).to_dict(orient="records")
        for cnpj, grupo in df.groupby("CNPJ")
    }

    return cosmeticos

def main():

    print('Iniciando extração de produtos cosméticos...')
    cosmeticos = []
    cosmeticos_registrados = get_cosmeticos(tipo='registrados')
    cosmeticos_regularizados = get_cosmeticos(tipo='regularizados')

    cosmeticos += cosmeticos_registrados
    cosmeticos += cosmeticos_regularizados

    cosmeticos = validate_cosmesticos(cosmeticos)

    with open("files_anvisa/cosmeticos.json", "w", encoding="utf-8") as f:
        json.dump(cosmeticos, f, ensure_ascii=False, indent=4)

    print("Extração de produtos cosméticos concluída!")

if __name__ == "__main__":
    main()

