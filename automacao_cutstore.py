import requests
import time

# ==============================================================================
# 1. CONFIGURAÇÕES DE SESSÕES E LOTES
# ==============================================================================
BASE_URL = "http://agent.cutstore.cn"
MARCA_DESEJADA = "Apple"

# Preencha apenas os sessionIds que deseja executar agora (deixe "" para pular)
SESSOES = {
    "AMETNANO@DATA": "",
    "AMET7H@DATA":   "",
    "AMETBR@DATA":   "",
    "Amet70@DATA":   ""
}

# Cadastre aqui todos os modelos do lote atual e seus respectivos PLT Codes
LOTES_MODELOS = {
    # "18 Pro Max": [52906, 00000],
}

# Parâmetros fixos da conta/agente
CAT_ONE = 6991998
AGENT_LIST = [903, 9549]
AGENT_ID = 903
SEC_AGENT_ID = 9549
TEMPO_ESPERA_SEGUNDOS = 3

# ==============================================================================
# 2. CORES E FUNÇÕES AUXILIARES
# ==============================================================================
AMARELO = "\033[33m"
VERDE = "\033[32m"
VERMELHO = "\033[31m"
AZUL = "\033[34m"
LARANJA = "\033[38;5;208m"
CIANO = "\033[36m"
RESET = "\033[0m"

def criar_headers(session_id):
    return {
        "Origin": BASE_URL,
        "Referer": f"{BASE_URL}/agent/",
        "sessionId": session_id,
        "Content-Type": "application/json"
    }

def requisicao_api(endpoint, payload, headers, descricao):
    url = f"{BASE_URL}{endpoint}"
    print(f"{AMARELO}{descricao}{RESET}")
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=15)
        data = response.json()
        if data.get("code") != 200:
            print(f"{VERMELHO}Erro ao {descricao.lower()}: {data}{RESET}")
            return None
        return data.get("data", {}).get("bussData", [])
    except Exception as e:
        print(f"{VERMELHO}Exceção ao {descricao.lower()}: {e}{RESET}")
        return None

def normalizar_plt_codes(numeros):
    if isinstance(numeros, (str, int)):
        numeros = [numeros]
    
    plt_codes = []
    for num in numeros:
        num_str = str(num).strip()
        if num_str.upper().startswith('L'):
            plt_codes.append(num_str.upper())
        else:
            plt_codes.append(f"L{num_str}")
    return plt_codes

def obter_id_marca(marcas, marca_nome):
    for m in marcas:
        if m.get("nameEn") == marca_nome:
            return m.get("id")
    return None

def obter_id_modelo(modelos, modelo_nome):
    for mod in modelos:
        if mod.get("nameEn") == modelo_nome or mod.get("nameCn") == modelo_nome:
            return mod.get("id")
    return None

def aguardar_proximo_insert():
    for i in range(TEMPO_ESPERA_SEGUNDOS, 0, -1):
        print(f"{AZUL}Aguardando {i}s...{RESET}", end="\r", flush=True)
        time.sleep(1)
    print(" " * 25, end="\r")

# ==============================================================================
# 3. PREPARAÇÃO DO CATÁLOGO (EXECUTA UMA VEZ)
# ==============================================================================
def preparar_itens_para_cadastro(headers_consulta, marca_nome, lotes_modelos, category_one_id):
    """Busca todos os IDs da marca, modelos e produtos de uma só vez."""
    itens_prontos = []
    erros_catalogo = []

    marcas = requisicao_api("/v3/api/sysCategoryTwo/find_list", {"categoryOneId": category_one_id}, headers_consulta, f"Buscando marca '{marca_nome}'...")
    if not marcas:
        return None, []

    category_two_id = obter_id_marca(marcas, marca_nome)
    if not category_two_id:
        print(f"{VERMELHO}Marca '{marca_nome}' não encontrada. Encerrando.{RESET}")
        return None, []

    modelos_api = requisicao_api("/v3/api/sysCategoryThree/find_list", {"categoryTwoId": category_two_id}, headers_consulta, "Buscando modelos da marca...")
    if not modelos_api:
        return None, []

    for modelo_nome, codigos_brutos in lotes_modelos.items():
        if not codigos_brutos:
            continue

        category_three_id = obter_id_modelo(modelos_api, modelo_nome)
        if not category_three_id:
            msg = f"Modelo '{modelo_nome}' não encontrado na API."
            print(f"{VERMELHO}{msg}{RESET}")
            erros_catalogo.append((modelo_nome, "TODOS", msg))
            continue

        produtos = requisicao_api("/v3/api/sysCategoryProduct/find_list", {"categoryThreeId": category_three_id}, headers_consulta, f"Mapeando PLT Codes do modelo '{modelo_nome}'...")
        if not produtos:
            continue

        mapa_produtos = {p["pltCode"]: p for p in produtos if "pltCode" in p}
        plt_codes = normalizar_plt_codes(codigos_brutos)

        for plt_code in plt_codes:
            if plt_code not in mapa_produtos:
                msg = "PLT Code não encontrado no catálogo deste modelo"
                print(f"{VERMELHO}[{modelo_nome}] {plt_code} - {msg}{RESET}")
                erros_catalogo.append((modelo_nome, plt_code, msg))
            else:
                itens_prontos.append({
                    "modelo": modelo_nome,
                    "plt_code": plt_code,
                    "category_two_id": category_two_id,
                    "category_three_id": category_three_id,
                    "produto": mapa_produtos[plt_code]
                })

    return itens_prontos, erros_catalogo

# ==============================================================================
# 4. EXECUÇÃO EM LOTE PARA TODAS AS SESSÕES
# ==============================================================================
def executar_lote():
    # Filtra apenas sessões que tiveram o token preenchido
    sessoes_ativas = {nome: sid.strip() for nome, sid in SESSOES.items() if sid.strip()}
    
    if not sessoes_ativas:
        print(f"{VERMELHO}Nenhum SESSION_ID foi preenchido em SESSOES. Encerrando.{RESET}")
        return

    # Usa a primeira sessão válida apenas para ler os IDs do catálogo
    primeira_sessao = next(iter(sessoes_ativas.values()))
    itens_prontos, erros_catalogo = preparar_itens_para_cadastro(
        criar_headers(primeira_sessao), MARCA_DESEJADA, LOTES_MODELOS, CAT_ONE
    )

    if not itens_prontos:
        print(f"{VERMELHO}Nenhum item válido encontrado para cadastrar.{RESET}")
        return

    url_insert = f"{BASE_URL}/v3/api/category/custom/product/insert"
    relatorio_geral = {}

    # Loop por cada conta/sistema
    for nome_sessao, session_id in sessoes_ativas.items():
        print(f"\n{CIANO}{'='*60}")
        print(f"INICIANDO CADASTROS NA CONTA: {nome_sessao}")
        print(f"{'='*60}{RESET}")

        headers_sessao = criar_headers(session_id)
        sucessos = []
        erros = []
        total_itens = len(itens_prontos)

        for index, item in enumerate(itens_prontos):
            prod = item["produto"]
            modelo_nome = item["modelo"]
            plt_code = item["plt_code"]

            payload_insert = {
                "id": "",
                "agentList": AGENT_LIST,
                "agentId": AGENT_ID,
                "secondAgentId": SEC_AGENT_ID,
                "threeAgentId": 0,
                "type": "out",
                "categoryOneId": CAT_ONE,
                "categoryTwoId": item["category_two_id"],
                "categoryThreeId": item["category_three_id"],
                "categoryProductId": prod["id"],
                "enable": 0,
                "sort": 0,
                "nameCn": prod.get("nameCn", ""),
                "nameEn": prod.get("nameEn", "")
            }

            try:
                res = requests.post(url_insert, headers=headers_sessao, json=payload_insert, timeout=15).json()
                if res.get("code") == 200:
                    print(f"{VERDE}[{nome_sessao}] {modelo_nome} | {plt_code} cadastrado com sucesso!{RESET}")
                    sucessos.append((modelo_nome, plt_code))
                else:
                    err_msg = res.get("data", {}).get("errMsg") or res.get("message") or str(res)
                    print(f"{VERMELHO}[{nome_sessao}] Falha em {modelo_nome} | {plt_code}: {err_msg}{RESET}")
                    erros.append((modelo_nome, plt_code, err_msg))
            except Exception as e:
                err_msg = str(e)
                print(f"{VERMELHO}[{nome_sessao}] Exceção em {modelo_nome} | {plt_code}: {err_msg}{RESET}")
                erros.append((modelo_nome, plt_code, err_msg))

            if index < total_itens - 1:
                aguardar_proximo_insert()

        relatorio_geral[nome_sessao] = {"sucessos": sucessos, "erros": erros}

    # ==========================================================================
    # 5. RELATÓRIO CONSOLIDADO FINAL
    # ==========================================================================
    print(f"\n{CIANO}{'='*60}")
    print("RESUMO FINAL DE TODAS AS SESSÕES")
    print(f"{'='*60}{RESET}")

    if erros_catalogo:
        print(f"\n{LARANJA}[ALERTA DE CATÁLOGO - NÃO ENVIADOS PARA NENHUMA CONTA]{RESET}")
        for mod, cod, msg in erros_catalogo:
            print(f"{LARANJA}- Modelo: {mod} | PLT: {cod} -> {msg}{RESET}")

    for nome_sessao, dados in relatorio_geral.items():
        print(f"\n{CIANO}>>> CONTA: {nome_sessao}{RESET}")
        print(f"{VERDE}Sucessos ({len(dados['sucessos'])}):{RESET}")
        for mod, cod in dados["sucessos"]:
            print(f"  - [{mod}] {cod}")

        print(f"{VERMELHO}Erros ({len(dados['erros'])}):{RESET}")
        if dados["erros"]:
            for mod, cod, msg in dados["erros"]:
                print(f"  - [{mod}] {cod} -> {msg}")
        else:
            print("  - Nenhum erro.")

if __name__ == "__main__":
    executar_lote()