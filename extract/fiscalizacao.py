import os
import json
import time
import requests
import pandas as pd
from bs4 import BeautifulSoup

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


def get_data(text:str):
    if not text:
        return None
    try:
        return '/'.join(text.split('-')[:2][::-1])
    except Exception:
        return None


def produto_irregular(session: requests.Session, processo: str):

    url = f"{API_BASE_URL}/api/dossie/dossie/{processo}"
    response = safe_get_json(session=session, url=url)
    
    return {
        #'CNPJ': response.get('empresa', {}).get('cnpj', None),
        'RISCO': response.get('risco', {}).get('descricao', '').lower(),
        'TIPO_PRODUTO': response.get('tipoProduto', {}).get('descricao', '').lower(),
        'PRODUTO': [
            {
                'NM_PRODUTO': produto.get('produto', '').lower(),
                'PROCESSO': produto.get('processoProduto', None)
            }
            for produto in response.get('produtos', [])
        ],
        'INFRACAO': response.get('infracao', '').lower(),
        'ASSUNTO': response.get('assunto', {}).get('descricao', '').lower(),
        'MEDIDAS_CAUTELARES': [
            {
                'EXPEDIENTE': m.get('expediente', None),
                'ACOES': [a.lower() for a in m.get('acoesAtividades', [])],
                'SITUACAO_MEDIDA': m.get('situacaoMedidaCautelar', '').lower(),
                'SITUACAO_DOCUMENTO': m.get('situacaoDocumento', '').lower(),
                'DT_PUBLICACAO': get_data(m.get('dataPublicacao', None)),
                'ASSUNTO': m.get('assunto', {}).get('descricao', '').lower(),
                'MOTIVACAO': BeautifulSoup(m.get('motivacao', None), 'html.parser').get_text(separator=' ', strip=True).lower()
            }
            for m in response.get('medidasCautelares', [])
        ]
    }


def get_produtos_irregulares():

    params = {
        "filter[tipoAssunto]": "1",
        "count": 50000,
        "page": 1,
    }

    url = f"{API_BASE_URL}/api/dossie/dossie"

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

            print(f"🔍 Processos encontrados: {len(content)}")

            for i, c in enumerate(content):
                cnpj = c.get('empresa', {}).get('cnpj', None)
            
                if not cnpj:
                    continue

                if cnpj not in result:
                    result[cnpj] = []

                processo = c.get('processo', {}).get('numero', None)
                print(f"{i+1}/{len(content)} - Processo: {processo} - CNPJ: {cnpj}")

                if processo:
                    if (request_counter > 0 and request_counter % SESSION_RENEW_EVERY == 0):
                        session = recreate_session(session)

                    doc = produto_irregular(session, processo)
                    request_counter += 1
                   
                    if doc:
                        result[cnpj].append(doc)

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


def get_funcionamento(processo: str, session: requests.Session):

    url = f"{API_BASE_URL}/api/empresa/funcionamento/{processo}"

    response_json = safe_get_json(session=session, url=url)

    return {
        "ATIVA": response_json.get("ativa"),
        "ATIVIDADES": response_json.get("atividades", {}),
        "AUTORIZACAO": response_json.get("autorizacao"),
        "CADASTRO": response_json.get("cadastro"),
        "DT_ATUALIZACAO": response_json.get("dataAtualizacao"),
        "DT_AUTORIZACAO": response_json.get("dataAutorizacao"),
        "ENDERECO_INTERNET": response_json.get("enderecoInternet"),
        "PROCESSO": response_json.get("numeroProcesso"),
        "TIPO_AUTORIZACAO": response_json.get("tipoAutorizacao", {}).get("descricao"),
    }


def get_funcionamentos():

    url = f"{API_BASE_URL}/api/empresa/funcionamento"

    params = {
        "filter[uf]": (
            "99,AC,AL,AM,AP,BA,CE,DF,ES,EX,"
            "GO,MA,MG,MS,MT,PA,PB,PE,PI,"
            "PR,RJ,RN,RO,RR,RS,SC,SE,SP,TO"
        ),
        "page": 1,
        "count": 50_000,
    }

    result = []
    request_counter = 0
    session = create_session()

    try:

        while True:
            print(f"📄 Página {params['page']}")

            if request_counter > 0 and request_counter % SESSION_RENEW_EVERY == 0:
                session = recreate_session(session)

            response_json = safe_get_json(session=session, url=url, params=params)

            funcionamentos = response_json.get("content", [])

            if not funcionamentos:
                break

            result += [
                {
                    'CNPJ': f.get('cnpj', None),
                    'ATIVA': f.get('ativa', None),
                    'AUTORIZACAO': f.get('autorizacao', None),
                    'CADASTRO': f.get('cadastro', None),
                    'DT_ATUALIZACAO': f.get('dataAtualizacao', None),
                    'DT_AUTORIZACAO': f.get('dataAutorizacao', None),
                    'ENDERECO_INTERNET': f.get('enderecoInternet', None),
                    'PROCESSO': f.get('numeroProcesso', None),
                    'TIPO_PRODUTO': f.get('tipoProduto', None),
                }
                for f in funcionamentos
                if f.get('cnpj', None) is not None
            ]

            params["page"] += 1
            request_counter += 1

        return result

    except Exception as e:

        print(f"❌ Erro ao obter dados: {e}")

    finally:

        try:
            session.close()
        except Exception:
            pass

    return None


def get_certificacoes():
    url = f"{API_BASE_URL}/api/certificado/cbpf"

    params = {
        "filter[contexto]": "certificado",
        "filter[status]": "0,1,2,3",
        "page": 1,
        "count": 50_000,
    }

    result = []
    session = create_session()
    request_counter = 0

    try:

        while True:

            print(f"📄 Página {params['page']}")

            if request_counter > 0 and request_counter % SESSION_RENEW_EVERY == 0:
                session = recreate_session(session)

            response_json = safe_get_json(session=session, url=url, params=params)

            content = response_json.get("content", [])

            if not content:
                break

            result += [
                {
                    'ASSUNTO': c.get('assunto', None),
                    'CNPJ': c.get('cnpj', None),
                    'DT_ATUALIZACAO': c.get('dataAtualizacao', None),
                    'DT_PUBLICACAO': c.get('dataPublicacao', None),
                    'DT_VALIDADE': c.get('dataValidade', None),
                    'EXPEDIENTE': c.get('numeroExpediente', None),
                    'PROCESSO': c.get('numeroProcesso', None),
                    'STATUS': c.get('status', None),
                    'TIPO_CERTIFICADO': c.get('tipoCertificado', None),
                }
                for c in content
                if c.get('cnpj', None) is not None
            ]

            params["page"] += 1
            request_counter += 1

        return result

    except Exception as e:

        print(f"❌ Erro ao obter dados: {e}")   
    
    finally:

        try:
            session.close()
        except Exception:
            pass
        
    

def validate_data(datas:list[dict], columns:list[str]) -> list[dict] | None:
    try:
        df = pd.DataFrame(datas)

        for column in columns:
            try:
                df[column] = pd.to_datetime(
                    df[column],
                    errors='coerce',
                    utc=True
                )  
            except:
                pass

            df[column] = pd.to_datetime(df[column], errors='coerce').dt.strftime('%m/%Y')

        columns = df.columns
        for col in columns:
            try:
                df[col] = df[col].str.lower()
            except:
                pass

        datas = {
            cnpj: grupo.drop(columns=["CNPJ"]).to_dict(orient="records")
            for cnpj, grupo in df.groupby("CNPJ")
        }

        return datas

    except Exception as e:
        print(f"❌ Erro ao validar dados: {e}")
    return None


def main():

    print('Iniciando extração de dados de fiscalização...')

    print('Extraindo produtos irregulares...')

    produtos_irregulares = get_produtos_irregulares()
    if produtos_irregulares:
        with open("files_anvisa/produtos_irregulares.json", "w", encoding="utf-8") as f:
            json.dump(produtos_irregulares, f, ensure_ascii=False, indent=4)

    print('Extraindo dados de funcionamento...')

    funcionamentos = get_funcionamentos()
    if funcionamentos:
        funcionamentos = validate_data(datas=funcionamentos, columns=["DT_ATUALIZACAO", "DT_AUTORIZACAO"])
        with open("files_anvisa/funcionamento.json", "w", encoding="utf-8") as f:
            json.dump(funcionamentos, f, ensure_ascii=False, indent=4)

    print('Extraindo certificações...')

    certificacoes = get_certificacoes()
    if certificacoes:
        certificacoes = validate_data(datas=certificacoes, columns=["DT_ATUALIZACAO", "DT_PUBLICACAO", "DT_VALIDADE"])
        with open("files_anvisa/certificacoes.json", "w", encoding="utf-8") as f:
            json.dump(certificacoes, f, ensure_ascii=False, indent=4)

    print('Extração de dados de fiscalização concluída.')

if __name__ == "__main__":
    main()