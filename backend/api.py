import duckdb
from fastapi import FastAPI, Query
import json
import ast
import pandas as pd, numpy as np
from fastapi.middleware.cors import CORSMiddleware
from fastapi.encoders import jsonable_encoder
import math

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=True,
    allow_methods=['*'],
    allow_headers=['*'],
)

conn = duckdb.connect(':memory:')
DIR_DATA = 'data'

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
            LNG VARCHAR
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
    conn.execute("INSERT INTO EMPRESAS_RF SELECT * FROM df_empresas")
    conn.execute("ALTER TABLE EMPRESAS_RF ADD COLUMN TEXTO_BUSCA VARCHAR")
    conn.execute("UPDATE EMPRESAS_RF SET TEXTO_BUSCA = LOWER(COALESCE(RAZAO_SOCIAL, '')) || ' ' || LOWER(COALESCE(NOME_FANTASIA, ''))")
    conn.execute("PRAGMA create_fts_index('EMPRESAS_RF', 'CNPJ', 'TEXTO_BUSCA')")

def criando_empresas_com_produtos(data: dict):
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
            TEXTO_BUSCA VARCHAR,
            QTD_IRREGULARES INTEGER, 
            QTD_ATIVOS INTEGER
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
    
    colunas_json = {
        'PRODUTOS_SAUDE': 'NM_PRODUTO', 
        'PRODUTOS_CANNABIS': 'NM_PRODUTO', 
        'PRODUTOS_ALIMENTOS': 'NM_PRODUTO',
        'PRODUTOS_COSMETICOS': 'NM_PRODUTO', 
        'PRODUTOS_MEDICAMENTOS': 'NM_PRODUTO', 
        'PRODUTOS_SANEANTES': 'NM_PRODUTO',
        'PRODUTOS_TABACO': 'TIPO_PRODUTO'
    }

    def extrair_produtos(lista, campo):
        return " ".join(item.get(campo, "") for item in lista if isinstance(item, dict))
    
    def count_ativos(row):
        ativos = 0
        for col in colunas_json.keys():
            lista = row.get(col)
            if isinstance(lista, list):
                for item in lista:
                    if isinstance(item, dict):
                        sit = str(item.get('SITUACAO', item.get('SITUACAO_REGISTRO', ''))).upper()
                        if 'VÁLID' in sit or 'VALID' in sit or 'ATIV' in sit or 'VIGENTE' in sit:
                            ativos += 1
        return ativos

    df['QTD_ATIVOS'] = df.apply(count_ativos, axis=1)
    df['QTD_IRREGULARES'] = df['PRODUTOS_IRREGULARES'].apply(lambda x: len(x) if isinstance(x, list) else 0)

    for col, campo in colunas_json.items():
        df['TXT_' + col] = df[col].apply(lambda x: extrair_produtos(x, campo) if isinstance(x, list) else "")
    
    df['TEXTO_BUSCA'] = df[['TXT_' + c for c in colunas_json.keys()]].agg(' '.join, axis=1).str.lower().str.strip()
    df.drop(columns=['TXT_' + c for c in colunas_json.keys()], inplace=True)
    
    for col in list(colunas_json.keys()) + ['PRODUTOS_ENSAIOS_CLINICOS', 'PRODUTOS_IRREGULARES', 'FUNCIONAMENTO', 'CERTIFICACOES']:
        df[col] = df[col].apply(lambda x: json.dumps(x, ensure_ascii=False) if isinstance(x, (list, dict)) else x)
        
    conn.register("df_anvisa", df)
    conn.execute("""
        INSERT INTO EMPRESAS_ANVISA 
        SELECT CNPJ, PRODUTOS_SAUDE, PRODUTOS_CANNABIS, PRODUTOS_ALIMENTOS, 
               PRODUTOS_COSMETICOS, PRODUTOS_MEDICAMENTOS, PRODUTOS_ENSAIOS_CLINICOS, 
               PRODUTOS_SANEANTES, PRODUTOS_TABACO, PRODUTOS_IRREGULARES, 
               FUNCIONAMENTO, CERTIFICACOES, TEXTO_BUSCA, QTD_IRREGULARES, QTD_ATIVOS 
        FROM df_anvisa
    """)
    conn.execute("CREATE INDEX idx_cnpj ON EMPRESAS_ANVISA (CNPJ, TEXTO_BUSCA)")

@app.on_event('startup')
def startup():
    print("Loading data.json into DuckDB in memory...")
    try:
        with open(f"{DIR_DATA}/data.json", "r", encoding="utf-8") as f:
            data = json.load(f)
        criando_empresas(data)
        criando_empresas_com_produtos(data)
        print("Database loaded successfully.")
    except Exception as e:
        print("Erro load database", e)

# ─────────────────────────────────────────────
# DASHBOARD — aggregated KPIs consumed by the frontend
# ─────────────────────────────────────────────
@app.get('/api/dashboard')
async def dashboard():
    try:
        # Try to load supplemental dashboard.json if present (evolucao, top_empresas, etc.)
        try:
            with open(f"{DIR_DATA}/dashboard.json", "r", encoding="utf-8") as f:
                dash_extra = json.load(f)
                return dash_extra
        except Exception:
            dash_extra = {}

    except Exception as e:
        print("Erro dashboard", e)
        return {}

# ─────────────────────────────────────────────
# MAPA — geographic pins with optional filters
# Frontend sends: qEmp, qProd, uf, cat, situ
# ─────────────────────────────────────────────
@app.get('/api/empresas/mapa')
async def mapa(
    qEmp:  str = Query(''),
    qProd: str = Query(''),
    uf:    str = Query(''),
    cat:   str = Query(''),
    situ:  str = Query(''),
):
    query = """
        SELECT r.CNPJ, r.RAZAO_SOCIAL, r.MUNICIPIO, r.UF, r.LAT, r.LNG, 
               COALESCE(a.QTD_IRREGULARES, 0) as _irregCount, 
               COALESCE(a.QTD_ATIVOS, 0) as _activeCount
        FROM EMPRESAS_RF r
        LEFT JOIN EMPRESAS_ANVISA a ON r.CNPJ = a.CNPJ
        WHERE r.LAT IS NOT NULL AND r.LNG IS NOT NULL
    """
    
    params = []
    if uf:
        query += " AND r.UF = ?"
        params.append(uf)
    if qEmp:
        query += " AND (r.TEXTO_BUSCA ILIKE ? OR r.CNPJ ILIKE ?)"
        params.extend([f"%{qEmp.lower()}%", f"%{qEmp}%"])
    if qProd:
        query += " AND a.TEXTO_BUSCA ILIKE ?"
        params.append(f"%{qProd.lower()}%")
    if cat:
        # cat is a product column key like PRODUTOS_MEDICAMENTOS
        safe_cat = cat.upper().replace(' ', '_')
        allowed = {'PRODUTOS_SAUDE','PRODUTOS_CANNABIS','PRODUTOS_ALIMENTOS','PRODUTOS_COSMETICOS',
                   'PRODUTOS_MEDICAMENTOS','PRODUTOS_SANEANTES','PRODUTOS_TABACO','PRODUTOS_ENSAIOS_CLINICOS'}
        if safe_cat in allowed:
            query += f" AND json_array_length(a.{safe_cat}) > 0"

    if situ == 'ativos':
        query += " AND COALESCE(a.QTD_ATIVOS, 0) > 0"
    elif situ == 'inativos':
        query += " AND COALESCE(a.QTD_ATIVOS, 0) = 0"

    query += " LIMIT 2000"
    
    try:
        res = conn.execute(query, params).df()
        return res.to_dict(orient='records')
    except Exception as e:
        print("Erro mapa", e)
        return []

# ─────────────────────────────────────────────
# SEARCH — quick autocomplete (min 3 chars enforced on API too)
# ─────────────────────────────────────────────
@app.get('/api/empresas/search')
async def search(q: str = Query('')):
    if not q or len(q.strip()) < 3:
        return []
    query = """
        SELECT CNPJ, RAZAO_SOCIAL, NOME_FANTASIA, MUNICIPIO, UF
        FROM EMPRESAS_RF
        WHERE TEXTO_BUSCA ILIKE ? OR CNPJ ILIKE ?
        LIMIT 15
    """
    df = conn.execute(query, [f"%{q.lower()}%", f"%{q}%"]).df()
    df = df.replace({np.nan: None})
    return df.to_dict(orient='records')

# ─────────────────────────────────────────────
# IRREGULARES — paginated list of irregular products
# ─────────────────────────────────────────────
@app.get('/api/irregularidades')
async def irregularidades(
    empresa: str = Query(''),
    produto: str = Query(''),
    risco:   str = Query(''),
    page:    int = Query(1),
):
    try:

        if len(produto.strip()) >= 3:
            # will be filtered in Python below
            pass

        PAGE_SIZE = 50

        base_query = """
            SELECT
                r.RAZAO_SOCIAL,
                r.NOME_FANTASIA,
                r.CNPJ,
                r.UF,
                r.MUNICIPIO,
                a.PRODUTOS_IRREGULARES
            FROM EMPRESAS_RF r
            INNER JOIN EMPRESAS_ANVISA a ON r.CNPJ = a.CNPJ
            WHERE a.QTD_IRREGULARES > 0
        """
        params = []

        if empresa and len(empresa.strip()) >= 3:
            base_query += " AND (r.TEXTO_BUSCA ILIKE ? OR r.CNPJ ILIKE ?)"
            params.extend([f"%{empresa.lower()}%", f"%{empresa}%"])

        rows = conn.execute(base_query, params).fetchall()

        items = []
        for row in rows:
            razao, fantasia, cnpj, uf, mun, irreg_json = row
            try:
                irregulares = json.loads(irreg_json) if isinstance(irreg_json, str) else (irreg_json or [])
            except Exception:
                irregulares = []

            for ir in irregulares:
                if not isinstance(ir, dict):
                    continue
                ir_risco = str(ir.get('RISCO', ir.get('CLASSE_RISCO', ''))).upper()
                if risco and risco.upper() not in ir_risco:
                    continue

                # PRODUTO field: list of dicts with NM_PRODUTO
                prods_raw = ir.get('PRODUTO', [])
                if not isinstance(prods_raw, list):
                    prods_raw = []
                prod_names = [p.get('NM_PRODUTO', '') for p in prods_raw if isinstance(p, dict) and p.get('NM_PRODUTO')]
                prods_str = ' '.join(prod_names).lower()

                if produto and len(produto.strip()) >= 3 and produto.lower() not in prods_str:
                    continue

                # Risco as integer
                risco_int = 3 if 'III' in ir_risco else 2 if 'II' in ir_risco else 1 if 'I' in ir_risco else None

                doc = {
                    'RAZAO_SOCIAL':        razao,
                    'NOME_FANTASIA':       fantasia,
                    'UF':                  uf,
                    'MUNICIPIO':           mun,
                    'CNPJ':                cnpj,
                    'PRODUTOS':            prod_names,
                    'RISCO':               risco_int,
                    'TIPO_PRODUTO':        ir.get('TIPO_PRODUTO', ''),
                    'INFRACAO':            ir.get('INFRACAO', ''),
                    'ASSUNTO':             ir.get('ASSUNTO', ''),
                    'MEDIDAS_CAUTELARES':  ir.get('MEDIDAS_CAUTELARES', []),
                }
                items.append(doc)

        total = len(items)
        start = (page - 1) * PAGE_SIZE
        page_items = items[start:start + PAGE_SIZE]

        return {'items': page_items, 'total': total, 'page': page, 'page_size': PAGE_SIZE}
    except Exception as e:
        print("Erro irregularidades", e)
        return {'items': [], 'total': 0, 'page': page, 'page_size': 50}

# ─────────────────────────────────────────────
# EMPRESA DETAIL — full record by CNPJ
# ─────────────────────────────────────────────
@app.get('/api/empresas/{cnpj}')
async def get_empresa(cnpj: str):
    query = """
        SELECT r.*, a.PRODUTOS_SAUDE, a.PRODUTOS_CANNABIS, a.PRODUTOS_ALIMENTOS, a.PRODUTOS_COSMETICOS,
               a.PRODUTOS_MEDICAMENTOS, a.PRODUTOS_ENSAIOS_CLINICOS, a.PRODUTOS_SANEANTES, a.PRODUTOS_TABACO,
               a.PRODUTOS_IRREGULARES, a.FUNCIONAMENTO, a.CERTIFICACOES,
               COALESCE(a.QTD_IRREGULARES, 0) as _irregCount,
               COALESCE(a.QTD_ATIVOS, 0) as _activeCount
        FROM EMPRESAS_RF r
        LEFT JOIN EMPRESAS_ANVISA a ON r.CNPJ = a.CNPJ
        WHERE r.CNPJ = ? 
        LIMIT 1
    """

    res = conn.execute(query, [cnpj]).df()

    if res.empty:
        return None

    res = res.replace({np.nan: None})

    dct = res.to_dict(orient='records')[0]

    json_keys = [
        'PRODUTOS_SAUDE',
        'PRODUTOS_CANNABIS',
        'PRODUTOS_ALIMENTOS',
        'PRODUTOS_COSMETICOS',
        'PRODUTOS_MEDICAMENTOS',
        'PRODUTOS_ENSAIOS_CLINICOS',
        'PRODUTOS_SANEANTES',
        'PRODUTOS_TABACO',
        'PRODUTOS_IRREGULARES',
        'CERTIFICACOES',
        'FUNCIONAMENTO'
    ]

    for k in json_keys:

        value = dct.get(k)

        if value is None:
            dct[k] = []
            continue

        if isinstance(value, str):

            try:
                parsed = json.loads(value)

            except Exception:
                try:
                    parsed = ast.literal_eval(value)
                except Exception:
                    parsed = []

            if isinstance(parsed, (list, dict)):
                dct[k] = parsed
            else:
                dct[k] = []

        elif isinstance(value, (list, dict)):
            dct[k] = value

        else:
            dct[k] = []

    # normalização final
    for k, v in dct.items():

        if isinstance(v, float) and math.isnan(v):
            dct[k] = None

        elif isinstance(v, np.generic):
            dct[k] = v.item()

        elif isinstance(v, np.ndarray):
            dct[k] = v.tolist()

        elif isinstance(v, pd.Timestamp):
            dct[k] = v.isoformat()

        elif isinstance(v, set):
            dct[k] = list(v)

    return jsonable_encoder(dct)