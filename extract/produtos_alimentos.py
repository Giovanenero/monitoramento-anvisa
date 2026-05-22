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


def get_alimento_processo(processo: str, session: requests.Session) -> dict | None:

    try:

        url = f"{API_BASE_URL}/api/consulta/alimento/produtos/{processo}"
        response_json = safe_get_json(session=session, url=url)

        produto = response_json.get("produto", {})
        processo_json = response_json.get("processo", {})
        apresentacoes = response_json.get("apresentacoes", [])

        return {
            "NM_PRODUTO": produto.get("descricao", None),
            "VENCIMENTO": produto.get("mesAnoVencimentoFormatado", None),
            "SITUACAO_REGISTRO": produto.get("situacaoRegistro", None),
            "TIPO_REGULARIZACAO": produto.get("tipoRegularizacao", None),
            "PROCESSO": processo_json.get("numero", None),
            "SITUACAO_PROCESSO": processo_json.get("situacao", None),
            "DT_REGULARIZACAO_PROCESSO": processo_json.get("dataRegularizacao", None),
            "CATEGORIAS": [c.get("descricao") for c in response_json.get("categorias", [])],
            "MARCAS": [m.get("descricao") for m in response_json.get("marcas", [])],
            "REGISTRO": apresentacoes[0].get("registro") if apresentacoes else None,
            "DT_ATUALIZACAO": response_json.get("dataAtualizacao"),
        }

    except Exception as e:
        print(f"Erro ao obter detalhes do processo {processo}: {e}")
        return None


def get_alimentos():

    params = {
        "filter[categorias]": "462,463,4200047,4100191,4100190,4100116,4100114,4100113,4200020,4200030,4300164,4300208,4300207,4300203,4200039,4300032,4100174,4300204,4200038,4200111,4300033,4300085,4300086,4300078,4300088,4300087,4200081,4300034,4200082,301,1,2,202,641,321,303,742,424,401,4300035,4300189,4300083,525,524,661,628,283,4300178,242,1282,561,1283,422,4100115,4300167,4300161,4300017,4100085,627,981,701,626,426,1262,1242,683,123,901,282,4100018,625,4300025,4100166,4200055,4100107,4300192,4300182,4300193,4300162,4100093,601,4300084,528,1082,542,702,22,4300180,161,744,1041,745,523,746,363,522,563,623,1222,482,4100034,1122,445,747,529,881,862,1202,921,181,201,685,446,763,4200071,4300031,4300194,4300051,4100042,241,741,447,281,364,4100026,4300173,4300141,4100050,362,581,684,562,1182,302,1142,4300190,4300076,4300188,4300206,4300205,4300184,4300186,4300185,4200012,4300131,4200123,541,203,221,162,941,526,483,141,429,982,501,842,481,1062,423,1001,222,503,102,284,801,507,341,922,421,428,1081,861,441,4100131,527,4200098,4300077,81,103,125,983,101,923,427,4300209,4300187,4300210,4300030,400009,4300079,4300080,4300081,4300082,4300170,402,403,41,841,822,1061,961,261,1021,4100158,821,4100123,4300169,444,4300181,4300191,4300092,4300151,4200063,4100141,4300068,4300069,4100182,4100069,4100077,4300196,761,381,762,484,703,464,84,121,962,743,505,322,622,504,21,506,4300036,4300179,1162,721,4100204,4200101,4300101,4300163,4300160,4300168,781,4300090,4300041,86,621,465,521,85,430009,4300177,461,682,4300166,443,624,425,582,61,361,442,83,82,4300165,4300009,4000009,508,502,681,223,543,124,122,4200060,1102",
        "count": 50000,
        "page": 1,
    }

    url = f"{API_BASE_URL}/api/consulta/alimento/produtos"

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
                    'CNPJ': c.get("detentorRegistro", {}).get("cnpj", None),
                    'NM_PRODUTO': c.get("produto", {}).get("descricao", None),
                    'SITUACAO_REGISTRO': c.get("produto", {}).get("situacaoRegistro", None),
                    'TIPO_REGULARIZACAO': c.get("produto", {}).get("tipoRegularizacao", None),
                    'VENCIMENTO': c.get("produto", {}).get("mesAnoVencimentoFormatado", None),
                    'PROCESSO': c.get("processo", {}).get("numero", None),
                    'SITUACAO_PROCESSO': c.get("processo", {}).get("situacao", None),
                    'DT_ATUALIZACAO': c.get("dataAtualizacao", None),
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


def validate_alimentos(alimentos: list[dict]) -> list[dict]:
    df = pd.DataFrame(alimentos)
  
    df['DT_ATUALIZACAO'] = pd.to_datetime(df['DT_ATUALIZACAO'], errors='coerce').dt.strftime('%m/%Y')
        
    columns = df.columns
    for col in columns:
        df[col] = df[col].str.lower()

    alimentos = {
        cnpj: grupo.drop(columns=["CNPJ"]).to_dict(orient="records")
        for cnpj, grupo in df.groupby("CNPJ")
    }

    return alimentos


def main():

    print("Iniciando extração de produtos alimentícios...")

    alimentos = get_alimentos()
    alimentos = validate_alimentos(alimentos)

    with open("files_anvisa/alimentos.json", "w", encoding="utf-8") as f:
        json.dump(alimentos, f, ensure_ascii=False, indent=4)

    print("Extração de produtos alimentícios concluída!")

if __name__ == "__main__":
    main()