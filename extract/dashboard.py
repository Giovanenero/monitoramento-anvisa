import json
import calendar
from datetime import date, datetime, timedelta
import json

DATA_DIR = 'backend/data'


def parse_vencimento(valor):
    if not valor:
        return None
    texto = str(valor).strip()
    partes = texto.split('/')
    if len(partes) != 2:
        return None
    try:
        mes = int(partes[0])
        ano = int(partes[1])
        ultimo_dia = calendar.monthrange(ano, mes)[1]
    except (ValueError, IndexError, calendar.IllegalMonthError):
        return None
    return date(ano, mes, ultimo_dia)


def coletar_vencendo(hoje, produtos, campo_vencimento=None):
    vencendo_30 = 0
    vencendo_60 = 0
    for p in produtos:
        if campo_vencimento:
            venc_val = p.get(campo_vencimento)
        else:
            venc_val = p.get('VENCIMENTO') or p.get('DT_VENCIMENTO')

        venc_data = parse_vencimento(venc_val)
        if not venc_data:
            continue
        dias = (venc_data - hoje).days
        if dias < 0:
            continue

        if 0 <= dias <= 30:
            vencendo_30 += 1
        elif 30 < dias <= 60:
            vencendo_60 += 1

    return vencendo_30, vencendo_60


def produtos(emp:dict):
    hoje = date.today()

    produtos_saude = emp.get('PRODUTOS_SAUDE', [])
    produtos_cannabis = emp.get('PRODUTOS_CANNABIS', [])
    produtos_alimentos = emp.get('PRODUTOS_ALIMENTOS', [])
    produtos_cosmeticos = emp.get('PRODUTOS_COSMETICOS', [])
    produtos_medicamentos = emp.get('PRODUTOS_MEDICAMENTOS', [])
    produtos_saneantes = emp.get('PRODUTOS_SANEANTES', [])
    produtos_tabacos = emp.get('PRODUTOS_TABACO', [])

    vencendo_30 = 0
    vencendo_60 = 0

    for lista, campo in [
        (produtos_saude, None),
        (produtos_cannabis, None),
        (produtos_alimentos, None),
        (produtos_cosmeticos, None),
        (produtos_medicamentos, None),
        (produtos_saneantes, None),
        (produtos_tabacos, 'DT_VENCIMENTO'),
    ]:
        venc_30, venc_60 = coletar_vencendo(hoje, lista, campo)
        vencendo_30 += venc_30
        vencendo_60 += venc_60

    total_ativos_saude = sum(1 for p in produtos_saude if p.get('SITUACAO', '').lower().strip() in ['ativo', 'válida', 'válido'])
    total_ativos_alimentos = sum(1 for p in produtos_alimentos if p.get('SITUACAO_REGISTRO', '').lower().strip() in ['ativo', 'válido'])
    total_ativos_cosmeticos = sum(1 for p in produtos_cosmeticos if p.get('SITUACAO', '').lower().strip() in ['ativo', 'válido'])
    total_ativos_cannabis = sum(1 for p in produtos_cannabis if p.get('SITUACAO', '').lower().strip() in ['ativo', 'válida', 'válido'])
    total_ativos_saneantes = sum(1 for p in produtos_saneantes if p.get('SITUACAO', '').lower().strip() in ['ativo', 'válido'])
    total_ativos_medicamentos = sum(1 for p in produtos_medicamentos if p.get('SITUACAO', '').lower().strip() in ['ativo', 'válido'])
    total_ativos_tabacos = sum(1 for p in produtos_tabacos if p.get('SITUACAO', '').lower().strip() in ['ativo', 'válido'])

    irregularidades = emp.get('PRODUTOS_IRREGULARES', [])
    certificados = sum(1 for c in emp.get('CERTIFICACOES', []) if c.get('STATUS', None) in ['válido', 'ativo'])
    funcionamentos = sum(1 for f in emp.get('FUNCIONAMENTO', []) if f.get('ATIVA', False) == True)

    return {
        'total': len(produtos_saude) + len(produtos_cannabis) + len(produtos_alimentos) + len(produtos_cosmeticos) + len(produtos_medicamentos) + len(produtos_saneantes) + len(produtos_tabacos),
        'total_ativos': total_ativos_saude + total_ativos_alimentos + total_ativos_cosmeticos + total_ativos_cannabis + total_ativos_saneantes + total_ativos_medicamentos + total_ativos_tabacos,
        'total_inativos': (len(produtos_saude) - total_ativos_saude) + (len(produtos_alimentos) - total_ativos_alimentos) + (len(produtos_cosmeticos) - total_ativos_cosmeticos) + (len(produtos_cannabis) - total_ativos_cannabis) + (len(produtos_saneantes) - total_ativos_saneantes) + (len(produtos_medicamentos) - total_ativos_medicamentos) + (len(produtos_tabacos) - total_ativos_tabacos),
        'produtos_irregulares': len(irregularidades),
        'certificados': certificados,
        'funcionamentos': funcionamentos,
        'produtos_vencendo_30_dias': vencendo_30,
        'produtos_vencendo_60_dias': vencendo_60,
    }


def parse_mes_ano(valor):
    if not valor:
        return None
    texto = str(valor).strip()
    partes = texto.split('/')
    if len(partes) != 2:
        return None
    try:
        mes = int(partes[0])
        ano = int(partes[1])
        if mes < 1 or mes > 12:
            return None
    except ValueError:
        return None
    return ano, mes


def parse_data_alerta(valor):
    if not valor:
        return None
    texto = str(valor).strip()
    if '/' in texto:
        partes = texto.split('/')
        if len(partes) == 3:
            try:
                dia = int(partes[0])
                mes = int(partes[1])
                ano = int(partes[2])
                return date(ano, mes, dia)
            except ValueError:
                return None
        if len(partes) == 2:
            try:
                mes = int(partes[0])
                ano = int(partes[1])
                ultimo_dia = calendar.monthrange(ano, mes)[1]
                return date(ano, mes, ultimo_dia)
            except ValueError:
                return None
    try:
        return datetime.fromisoformat(texto).date()
    except ValueError:
        return None


def salve_dashboard():

    with open(f"{DATA_DIR}/data.json", 'r', encoding='utf-8') as f:
        data = json.load(f)

    hoje = date.today()
    #hoje = hoje - timedelta(days=14)

    meses = []
    ano = hoje.year
    mes = hoje.month
    for _ in range(24):
        meses.append((ano, mes))
        mes -= 1
        if mes == 0:
            mes = 12
            ano -= 1

    meses_validos = {f"{a:04d}-{m:02d}" for a, m in meses}
    evolucao_irregularidades = {k: 0 for k in sorted(meses_validos)}


    dashboard = {
        'empresas': len(data),
        'produtos': {
            'total': 0,
            'ativos': 0,
            'inativos': 0,
            'irregulares': 0,
        },
        'certificados_validos': 0,
        'funcionamentos_ativos': 0,
        'categoria': {
            'saude': 0,
            'cannabis': 0,
            'alimentos': 0,
            'cosmeticos': 0,
            'medicamentos': 0,
            'saneantes': 0,
            'tabacos': 0
        },
        'top_empresas': [],
        'evolucao_irregularidades': {

        },
        'produtos_vencendo': {
            '30_dias': 0,
            '60_dias': 0,
        },
        'concentracao_territorial': {

        },
        'irregularidades_hoje_detalhes': []
    }

    ufs_validas = {
        'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS',
        'MG', 'PA', 'PB', 'PR', 'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC',
        'SP', 'SE', 'TO'
    }


    top_empresas = []

    categorias = [
        ('saude', 'PRODUTOS_SAUDE'),
        ('cannabis', 'PRODUTOS_CANNABIS'),
        ('alimentos', 'PRODUTOS_ALIMENTOS'),
        ('cosmeticos', 'PRODUTOS_COSMETICOS'),
        ('medicamentos', 'PRODUTOS_MEDICAMENTOS'),
        ('saneantes', 'PRODUTOS_SANEANTES'),
        ('tabacos', 'PRODUTOS_TABACO')
    ]

    for emp in data.values():
        prod = produtos(emp)
        uf = emp.get('UF', None)
        if uf:
            uf = str(uf).strip().upper()
            if uf in ufs_validas:
                dashboard['concentracao_territorial'][uf] = dashboard['concentracao_territorial'].get(uf, 0) + 1
        
        dashboard['produtos']['total'] += prod['total']
        dashboard['produtos']['ativos'] += prod['total_ativos']
        dashboard['produtos']['inativos'] += prod['total_inativos']
        dashboard['produtos']['irregulares'] += prod['produtos_irregulares']
        
        dashboard['certificados_validos'] += prod['certificados']
        dashboard['funcionamentos_ativos'] += prod['funcionamentos']

        dashboard['produtos_vencendo']['30_dias'] += prod['produtos_vencendo_30_dias']
        dashboard['produtos_vencendo']['60_dias'] += prod['produtos_vencendo_60_dias']

        nome = emp.get('RAZAO_SOCIAL', None)
        if nome:
            top_empresas.append((nome, prod['total']))

        irregularidades = emp.get('PRODUTOS_IRREGULARES', [])
        for irreg in irregularidades:
            meses_ir = set()
            medidas = irreg.get('MEDIDAS_CAUTELARES', [])

            for m in medidas:
                # Extraindo o mês/ano para a evolução
                key = parse_mes_ano(m.get('DT_PUBLICACAO'))
                if key:
                    mes_ano_str = f"{key[0]:04d}-{key[1]:02d}"
                    meses_ir.add(mes_ano_str)

                # Verificando as do dia de hoje para os detalhes
                dt_publicacao = parse_data_alerta(m.get('DT_PUBLICACAO', None))

                #if dt_publicacao == hoje:
                if dt_publicacao.strftime("%m/%Y") == hoje.strftime("%m/%Y"):
                    dashboard['irregularidades_hoje_detalhes'].append({
                        'RAZAO_SOCIAL': nome,
                        'TIPO_PRODUTO': irreg.get('TIPO_PRODUTO', None),
                        'RISCO': irreg.get('RISCO', None),
                        'ASSUNTO': m.get('ASSUNTO', None),
                        'SITUACAO_MEDIDA': m.get('SITUACAO_MEDIDA', None),
                        'DT_PUBLICACAO': m.get('DT_PUBLICACAO', None),
                    })

            # Caso o produto não tenha medidas cautelares, usamos a data da própria irregularidade
            if not meses_ir:
                key = parse_mes_ano(irreg.get('PUBLICACAO') or irreg.get('DT_PUBLICACAO') or irreg.get('DATA'))
                if key:
                    mes_ano_str = f"{key[0]:04d}-{key[1]:02d}"
                    meses_ir.add(mes_ano_str)
                    
            # Adiciona 1 para cada mês único em que esse produto sofreu alguma ação
            for mes_key in meses_ir:
                if mes_key in evolucao_irregularidades:
                    evolucao_irregularidades[mes_key] += 1


        for categoria, campo in categorias:
            dashboard['categoria'][categoria] += len(emp.get(campo, []))


    top_empresas.sort(key=lambda item: item[1], reverse=True)
    dashboard['top_empresas'] = [{nome: quantidade} for nome, quantidade in top_empresas[:10]]

    dashboard['evolucao_irregularidades'] = evolucao_irregularidades


    with open(f"{DATA_DIR}/dashboard.json", 'w') as f:
        json.dump(dashboard, f, indent=4)
    
    
if __name__ == "__main__":
    salve_dashboard()