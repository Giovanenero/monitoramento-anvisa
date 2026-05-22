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


def get_tabacos() -> list[dict] | None:

    params = {
        "filter[situacao]": "S,N",
        "count": 50_000,
        "page": 1,
    }

    url = f"{API_BASE_URL}/api/tabaco/tabacos"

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
                    'CNPJ': c.get('cnpjEmpresa', None),
                    'DT_ATUALIZACAO': c.get('dataAtualizacao', None),
                    'DT_REGISTRO': c.get('dataRegistro', None),
                    'DT_VENCIMENTO': c.get('dataVencimento', None),
                    'DESTINO': c.get('destino', None),
                    'PROCESSO': c.get('processo', None),
                    'SITUACAO': c.get('situacaoProdutoDescricao', None),
                    'TIPO_PRODUTO': c.get('tipoProduto', None)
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


def validate_tabacos(tabacos: list[dict]) -> dict:

    df = pd.DataFrame(tabacos)

    columns = ['DT_ATUALIZACAO', 'DT_REGISTRO', 'DT_VENCIMENTO']
    for column in columns:
        try:
            df[column] = pd.to_datetime(
                df[column],
                errors='coerce',
                utc=True
            )
            df[column] = df[column].dt.strftime('%m/%Y')
        except Exception as e:
            print(f"Erro ao processar coluna {column}: {e}")

    df = df.fillna("", inplace=True)

    columns = df.columns
    for col in columns:
        df[col] = df[col].str.lower()

    tabacos = {
        cnpj: grupo.drop(columns=["CNPJ"]).to_dict(orient="records")
        for cnpj, grupo in df.groupby("CNPJ")
    }

    return tabacos


def main():

    print('Iniciando extração de produtos de tabaco...')

    tabacos = get_tabacos()
    tabacos = validate_tabacos(tabacos)  


    if not tabacos:
        print("Nenhum de tabaco encontrado.")
        return

    with open("files_anvisa/tabacos.json", "w", encoding="utf-8") as f:
        json.dump(tabacos, f, ensure_ascii=False, indent=4)

    print("Extração de produtos de tabaco concluída!")

if __name__ == "__main__":
    main()