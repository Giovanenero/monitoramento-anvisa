import os, json
from pymongo import MongoClient
from dotenv import load_dotenv
import math
import numpy as np

from produtos_saude import main as extract_produtos_saude
from fiscalizacao import main as extract_fiscalizacao
from produtos_cannabis import main as extract_produtos_cannabis
from produtos_alimentos import main as extract_produtos_alimentos
from produtos_cosmeticos import main as extract_produtos_cosmeticos
from produtos_medicamentos import main as extract_produtos_medicamentos
from produtos_ensaios_clicnicos import main as extract_produtos_ensaios_clinicos
from produtos_saneantes import main as extract_produtos_saneantes
from produtos_tabaco import main as extract_produtos_tabaco
from dashboard import salve_dashboard as extract_dashboard

load_dotenv()

HOST = os.getenv('HOST')
DATA_DIR = 'backend/data'

with open('files/cnaes.json', 'r') as f:
    CNAES = json.load(f)

with open('files/municipios.json', 'r') as f:
    MUNICIPIOS = json.load(f)

def get_empresas(cnpjs: list[str], chunk_size=10_000) -> list[dict]:
    with MongoClient(HOST) as client:
        db = client['RECEITA_FEDERAL']
        
        collection = db['EMPRESAS_ATIVAS']
        emp = {}
        for chunk in [cnpjs[i:i + chunk_size] for i in range(0, len(cnpjs), chunk_size)]:
            empresas = collection.find({'CNPJ': {'$in': chunk}}, {
                '_id': 0,
                'RAZAO_SOCIAL': 1,
                'NOME_FANTASIA': 1,
                'DATA_DE_INICIO_ATIVIDADE': 1,
                'TIPO_DE_LOGRADOURO': 1,
                'LOGRADOURO': 1,
                'NUMERO': 1,
                'BAIRRO': 1,
                'UF': 1,
                'MUNICIPIO': 1,
                'CNAES': 1,
                'CNPJ': 1
            })

            for e in empresas:
                cnpj = e['CNPJ']
                emp[cnpj] = e
                emp[cnpj]['CNAES'] = [CNAES[c] for c in str(e['CNAES']).split(',') if c in CNAES]
                emp[cnpj]['MUNICIPIO'] = MUNICIPIOS.get(str(e['MUNICIPIO']), None)


        collection = db['CNPJ_GEO']
        for chunk in [cnpjs[i:i + chunk_size] for i in range(0, len(cnpjs), chunk_size)]:
        
            empresas = collection.find({'CNPJ': {'$in': chunk}}, {'_id': 0, 'LAT': 1, 'LNG': 1, 'CNPJ': 1})

            for e in empresas:
                cnpj = e['CNPJ']
                if cnpj in emp:
                    emp[cnpj]['LAT'] = e['LAT']
                    emp[cnpj]['LNG'] = e['LNG']
    
    with open('files_anvisa/empresas.json', 'w', encoding='utf-8') as f:
        json.dump(emp, f, ensure_ascii=False, indent=4)

    return emp


def clean_nan(obj):

    # dict
    if isinstance(obj, dict):
        return {
            k: clean_nan(v)
            for k, v in obj.items()
        }

    # list
    elif isinstance(obj, list):
        return [
            clean_nan(v)
            for v in obj
        ]

    # numpy types
    elif isinstance(obj, np.generic):
        obj = obj.item()

    # float nan / inf
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None

    return obj


def run():

    cnpjs = set()

    extract_produtos_saude()
    with open('files_anvisa/produtos_saude.json', 'r', encoding='utf-8') as f:
        produtos_saude = json.load(f)
        cnpjs_saude = list(produtos_saude.keys())
    
    cnpjs.update(cnpjs_saude)
    
    # =========================================================

    extract_produtos_cannabis()
    with open('files_anvisa/cannabis.json', 'r', encoding='utf-8'   ) as f:
        produtos_cannabis = json.load(f)
        cnpjs_cannabis = list(produtos_cannabis.keys())

    cnpjs.update(cnpjs_cannabis)

    # =========================================================


    extract_produtos_alimentos()
    with open('files_anvisa/alimentos.json', 'r', encoding='utf-8') as f:
        produtos_alimentos = json.load(f)
        cnpjs_alimentos = list(produtos_alimentos.keys())

    cnpjs.update(cnpjs_alimentos)

    # =========================================================

    extract_produtos_cosmeticos()
    with open('files_anvisa/cosmeticos.json', 'r', encoding='utf-8') as f:
        produtos_cosmeticos = json.load(f)
        cnpjs_cosmeticos = list(produtos_cosmeticos.keys())

    cnpjs.update(cnpjs_cosmeticos)

    # =========================================================

    extract_produtos_medicamentos()
    with open('files_anvisa/medicamentos.json', 'r', encoding='utf-8') as f:
        produtos_medicamentos = json.load(f)
        cnpjs_medicamentos = list(produtos_medicamentos.keys())

    cnpjs.update(cnpjs_medicamentos)

    # =========================================================

    extract_produtos_ensaios_clinicos()
    with open('files_anvisa/ensaio_clinico.json', 'r', encoding='utf-8') as f:
        produtos_ensaios_clinicos = json.load(f)
        cnpjs_ensaios_clinicos = list(produtos_ensaios_clinicos.keys())

    cnpjs.update(cnpjs_ensaios_clinicos)

    # =========================================================

    extract_produtos_saneantes()
    with open('files_anvisa/saneantes.json', 'r', encoding='utf-8') as f:
        produtos_saneantes = json.load(f)
        cnpjs_saneantes = list(produtos_saneantes.keys())

    cnpjs.update(cnpjs_saneantes)

    # =========================================================

    extract_produtos_tabaco()
    with open('files_anvisa/tabacos.json', 'r', encoding='utf-8') as f:
        produtos_tabaco = json.load(f)
        cnpjs_tabaco = list(produtos_tabaco.keys())

    cnpjs.update(cnpjs_tabaco)

    # =========================================================

    extract_fiscalizacao()
    with open('files_anvisa/produtos_irregulares.json', 'r', encoding='utf-8') as f:
        produtos_irregulares = json.load(f)
        cnpjs_irregulares = list(produtos_irregulares.keys())

    cnpjs.update(cnpjs_irregulares)

    with open('files_anvisa/funcionamento.json', 'r', encoding='utf-8') as f:
        produtos_funcionamento = json.load(f)
        cnpjs_funcionamento = list(produtos_funcionamento.keys())

    cnpjs.update(cnpjs_funcionamento)

    with open('files_anvisa/certificacoes.json', 'r', encoding='utf-8') as f:
        produtos_certificacoes = json.load(f)
        cnpjs_certificacoes = list(produtos_certificacoes.keys())

    cnpjs.update(cnpjs_certificacoes)

    # =========================================================

    emp = get_empresas(cnpjs=list(cnpjs))
    for cnpj in emp.keys():
        emp[cnpj]['PRODUTOS_SAUDE'] = produtos_saude.get(cnpj, [])
        emp[cnpj]['PRODUTOS_CANNABIS'] = produtos_cannabis.get(cnpj, [])
        emp[cnpj]['PRODUTOS_ALIMENTOS'] = produtos_alimentos.get(cnpj, [])
        emp[cnpj]['PRODUTOS_COSMETICOS'] = produtos_cosmeticos.get(cnpj, [])
        emp[cnpj]['PRODUTOS_MEDICAMENTOS'] = produtos_medicamentos.get(cnpj, [])
        emp[cnpj]['PRODUTOS_ENSAIOS_CLINICOS'] = produtos_ensaios_clinicos.get(cnpj, [])
        emp[cnpj]['PRODUTOS_SANEANTES'] = produtos_saneantes.get(cnpj, [])
        emp[cnpj]['PRODUTOS_TABACO'] = produtos_tabaco.get(cnpj, [])
        emp[cnpj]['PRODUTOS_IRREGULARES'] = produtos_irregulares.get(cnpj, [])
        emp[cnpj]['FUNCIONAMENTO'] = produtos_funcionamento.get(cnpj, [])
        emp[cnpj]['CERTIFICACOES'] = produtos_certificacoes.get(cnpj, [])

    emp = clean_nan(emp)

    with open('backend/data/data.json', 'w', encoding='utf-8') as f:
        json.dump(emp, f, ensure_ascii=False, indent=4)

    print(f'Foram encontrados {len(cnpjs)} CNPJs únicos.')
    extract_dashboard()

    # =========================================================

    #data = list(emp.values())
    #exemplo = data[:10_000]
    #exemplo += [emp['43461789000190']]
    #examplo = list(emp.values())[:10_000]
    
    #with open('project/exemplo.json', 'w', encoding='utf-8') as f:
    #    json.dump(exemplo, f, ensure_ascii=False, indent=4)



if __name__ == '__main__':

    run()