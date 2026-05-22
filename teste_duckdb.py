import duckdb
import json
import pandas as pd

conn = duckdb.connect(":memory:")

def criando_empresas(data: dict):
    conn.execute("""
        CREATE TABLE EMPRESAS_RF (
            RAZAO_SOCIAL VARCHAR,
            DATA_DE_INICIO_ATIVIDADE INTEGER,
            TIPO_DE_LOGRADOURO VARCHAR,
            LOGRADOURO VARCHAR,
            NUMERO VARCHAR,
            BAIRRO VARCHAR,
            UF VARCHAR,
            MUNICIPIO VARCHAR,
            CNAES VARCHAR[],
            NOME_FANTASIA VARCHAR,
            CNPJ VARCHAR,
            LAT VARCHAR,
            LNG VARCHAR,
        )
    """)

    df = pd.DataFrame(data.values(), columns=[
        'RAZAO_SOCIAL',
        'DATA_DE_INICIO_ATIVIDADE',
        'TIPO_DE_LOGRADOURO',
        'LOGRADOURO',
        'NUMERO',
        'BAIRRO',
        'UF',
        'MUNICIPIO',
        'CNAES',
        'NOME_FANTASIA',
        'CNPJ',
        'LAT',
        'LNG'
    ])

    conn.register("df_empresas", df)

    conn.execute("""
        INSERT INTO EMPRESAS_RF
        SELECT RAZAO_SOCIAL,
            DATA_DE_INICIO_ATIVIDADE,
            TIPO_DE_LOGRADOURO,
            LOGRADOURO,
            NUMERO,
            BAIRRO,
            UF,
            MUNICIPIO,
            CNAES,
            NOME_FANTASIA,
            CNPJ,
            LAT,
            LNG
        FROM df_empresas
    """)

    conn.execute("""
        ALTER TABLE EMPRESAS_RF
        ADD COLUMN TEXTO_BUSCA VARCHAR
    """)

    conn.execute("""
        UPDATE EMPRESAS_RF
        SET TEXTO_BUSCA =
            LOWER(
                COALESCE(RAZAO_SOCIAL, '') || ' ' ||
                COALESCE(NOME_FANTASIA, '')
            )
    """)

    print('Criando índice de busca...')

    conn.execute("""
        PRAGMA create_fts_index(
            'EMPRESAS_RF',
            'CNPJ',
            'TEXTO_BUSCA'
        )
    """)


def criando_empresas_com_produtos(data: dict):
    try:
        conn.execute("""
            CREATE TABLE EMPRESAS_ANVISA (
                CNPJ VARCHAR,
                PRODUTOS_SAUDE JSON,
                PRODUTOS_CANNABIS JSON,
                PRODUTOS_ALIMENTOS JSON,
                PRODUTOS_COSMETICOS JSON,
                PRODUTOS_MEDICAMENTOS JSON,
                PRODUTOS_ENSAIOS_CLINICOS JSON,
                PRODUTOS_SANEANTES JSON,
                PRODUTOS_TABACO JSON,
                PRODUTOS_IRREGULARES JSON,
                FUNCIONAMENTO JSON,
                CERTIFICACOES JSON,
                TEXTO_BUSCA VARCHAR
            )
        """)
        
        df = pd.DataFrame(data.values(), columns=[
            'CNPJ',
            'PRODUTOS_SAUDE',
            'PRODUTOS_CANNABIS',
            'PRODUTOS_ALIMENTOS',
            'PRODUTOS_COSMETICOS',
            'PRODUTOS_MEDICAMENTOS',
            'PRODUTOS_ENSAIOS_CLINICOS',
            'PRODUTOS_SANEANTES',
            'PRODUTOS_TABACO',
            'PRODUTOS_IRREGULARES',
            'FUNCIONAMENTO',
            'CERTIFICACOES'
        ])

        # parse JSON uma única vez
        colunas_json = {
            'PRODUTOS_SAUDE': {'campo': 'NM_PRODUTO', 'prefixo': 'TXT_SAUDE'},
            'PRODUTOS_CANNABIS': {'campo': 'NM_PRODUTO', 'prefixo': 'TXT_CANNABIS'},
            'PRODUTOS_ALIMENTOS': {'campo': 'NM_PRODUTO', 'prefixo': 'TXT_ALIMENTOS'},
            'PRODUTOS_COSMETICOS': {'campo': 'NM_PRODUTO', 'prefixo': 'TXT_COSMETICOS'},
            'PRODUTOS_MEDICAMENTOS': {'campo': 'NM_PRODUTO', 'prefixo': 'TXT_MEDICAMENTOS'},
            'PRODUTOS_SANEANTES': {'campo': 'NM_PRODUTO', 'prefixo': 'TXT_SANEANTES'},
            'PRODUTOS_TABACO': {'campo': 'TIPO_PRODUTO', 'prefixo': 'TXT_TABACO'}
        }


        # função genérica
        def extrair_produtos(lista, campo):
            return " ".join(
                item.get(campo, "")
                for item in lista
                if isinstance(item, dict)
            )
        
        for col, value in colunas_json.items():
            df[value['prefixo']] = df[col].apply(
                    lambda x: extrair_produtos(x, value['campo'])
                )

        # concatena tudo
        df['TEXTO_BUSCA'] = (
            df[
                [
                    'TXT_SAUDE',
                    'TXT_CANNABIS',
                    'TXT_ALIMENTOS',
                    'TXT_COSMETICOS',
                    'TXT_MEDICAMENTOS',
                    'TXT_SANEANTES',
                    'TXT_TABACO'
                ]
            ]
            .fillna('')
            .agg(' '.join, axis=1)
            .str.lower()
            .str.strip()
        )

        df.drop(columns=[
            'TXT_SAUDE',
            'TXT_CANNABIS',
            'TXT_ALIMENTOS',
            'TXT_COSMETICOS',
            'TXT_MEDICAMENTOS',
            'TXT_SANEANTES',
            'TXT_TABACO'
        ], inplace=True)

        # Converter colunas de listas/dicionários para strings JSON para evitar erro de tipos no DuckDB
        colunas_json = [
            'PRODUTOS_SAUDE', 'PRODUTOS_CANNABIS', 'PRODUTOS_ALIMENTOS', 
            'PRODUTOS_COSMETICOS', 'PRODUTOS_MEDICAMENTOS', 'PRODUTOS_ENSAIOS_CLINICOS', 
            'PRODUTOS_SANEANTES', 'PRODUTOS_TABACO', 'PRODUTOS_IRREGULARES', 
            'FUNCIONAMENTO', 'CERTIFICACOES'
        ]
        
        for col in colunas_json:
            df[col] = df[col].apply(lambda x: json.dumps(x, ensure_ascii=False) if isinstance(x, (list, dict)) else x)

        conn.register("df_anvisa", df)

        conn.execute("""
            INSERT INTO EMPRESAS_ANVISA
            SELECT * FROM df_anvisa
        """)

        conn.execute("""
            CREATE INDEX idx_cnpj ON EMPRESAS_ANVISA (CNPJ, TEXTO_BUSCA)
        """)
        
        print("Empresas com produtos criadas com sucesso.")

    except Exception as e:
        print(f"Erro ao criar tabela de empresas com produtos: {e}")


def query_emp(text):
    return conn.execute("""
        SELECT *
        FROM EMPRESAS_RF
        WHERE TEXTO_BUSCA ILIKE ?
    """, [f"%{text.lower()}%"]).df()


def query_emp_produtos_cnpj(cnpj):
    return conn.execute("""
        SELECT *
        FROM EMPRESAS_ANVISA
        WHERE CNPJ = ?
    """, [cnpj]).df()


def quer_emp_produtos(text):
    return conn.execute("""
        SELECT *
        FROM EMPRESAS_ANVISA
        WHERE TEXTO_BUSCA ILIKE ?
    """, [f"%{text.lower()}%"]).df()


criando_empresas()
criando_empresas_com_produtos()


resultado = query_emp('flo')
resultado.drop(columns=['TEXTO_BUSCA'], inplace=True)
data_emp = resultado.to_dict(orient='records')


resultado = query_emp_produtos_cnpj('00003390000153')
resultado = resultado.to_dict(orient='records')
resultado

resultado = quer_emp_produtos('coca')
resultado

resultado = resultado.to_dict(orient='records')
resultado

def main():
    with open("data.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    criando_empresas(data)
    criando_empresas_com_produtos(data)

if __name__ == "__main__":
    main()