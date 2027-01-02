import streamlit as st
import pandas as pd
import re

# Configuração da página
st.set_page_config(page_title="UNIMED-CNU Validação Oracle 19", layout="wide")

# Link fixo da planilha Google
URL_PLANILHA = "https://docs.google.com/spreadsheets/d/1Siu_r28Y8UKDVmwvXEsEfWw87SunEBCfL-o4snSsTgg/edit?pli=1&gid=0#gid=0"

st.title("UNIMED-CNU Validação Oracle 19")
st.subheader("📊 Tabela Consolidada por Produto e Responsável")

# Códigos das 14 unidades (evita falhas por acentos ou variações no nome da aba)
PREFIXOS_UNIDADES = (
    "06", "08", "09", "10", "11", "12", "13",
    "14", "15", "16", "17", "19", "20", "21"
)

STATUS_VALIDOS = {"VALIDADO", "A INICIAR", "IMPEDIMENTO", "NAO SE APLICA", "NÃO SE APLICA"}

def eh_status(valor):
    v = valor.upper().strip()
    return v in STATUS_VALIDOS or v.startswith("NAO SE APLICA") or v.startswith("NÃO SE APLICA")

def normalizar_status(valor):
    v = valor.upper().strip()
    if v.startswith("NAO SE APLICA") or v.startswith("NÃO SE APLICA"):
        return "NAO SE APLICA"
    return v

def extrair_produto_responsavel(texto_celula):
    texto = str(texto_celula).strip()

    match_parenteses = re.match(r"^(.*?)\s*\((.*?)\)$", texto)
    if match_parenteses:
        return match_parenteses.group(1).strip(), match_parenteses.group(2).strip()

    match_sep = re.split(r"\s*(?:-|–|/|\||:)\s*", texto, maxsplit=1)
    if len(match_sep) == 2 and match_sep[0] and match_sep[1]:
        return match_sep[0].strip(), match_sep[1].strip()

    match_espacos = re.split(r"\s{2,}|\t+", texto, maxsplit=1)
    if len(match_espacos) == 2 and match_espacos[0] and match_espacos[1]:
        return match_espacos[0].strip(), match_espacos[1].strip()

    return texto, "Não atribuído"

@st.cache_data(ttl=300)
def carregar_dados(url_sheets):
    match_id = re.search(r"/d/([a-zA-Z0-9-_]+)", url_sheets)
    sheet_id = match_id.group(1)
    export_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"

    excel_file = pd.ExcelFile(export_url)
    abas_disponiveis = excel_file.sheet_names

    # Seleciona todas as abas que começam com um dos códigos de 06 a 21
    abas_alvo = [
        aba for aba in abas_disponiveis
        if re.match(r"^(" + "|".join(PREFIXOS_UNIDADES) + r")\b", aba.strip())
    ]

    registros = []

    for aba_real in abas_alvo:
        df_aba = pd.read_excel(excel_file, sheet_name=aba_real, usecols=[0, 1], header=None)
        df_aba.columns = ["Coluna_A", "Coluna_B"]

        produto_atual = None
        responsavel_atual = "Não atribuído"

        for _, row in df_aba.iterrows():
            col_a = str(row["Coluna_A"]).strip() if pd.notna(row["Coluna_A"]) else ""
            col_b = str(row["Coluna_B"]).strip() if pd.notna(row["Coluna_B"]) else ""

            if not col_a or col_a.lower() in ["produto", "funcionalidade", "módulo", "modulo", "item"]:
                continue
            if col_b.lower() in ["status", "situação", "situacao"]:
                continue

            if col_a.lower().startswith("responsável") or col_a.lower().startswith("responsavel"):
                partes_resp = re.split(r"[:\-–]", col_a, maxsplit=1)
                if len(partes_resp) == 2 and partes_resp[1].strip():
                    responsavel_atual = partes_resp[1].strip()
                elif col_b:
                    responsavel_atual = col_b
                continue

            # Linha de Produto (Coluna B vazia ou com texto que não é status)
            if col_b == "" or not eh_status(col_b):
                if col_b == "":
                    produto_atual, responsavel_atual = extrair_produto_responsavel(col_a)
                else:
                    produto_atual = col_a
                    responsavel_atual = col_b
            else:
                if produto_atual is None:
                    produto_atual = "Geral"

                registros.append({
                    "Unidade": aba_real.strip(),
                    "Produto": produto_atual,
                    "Responsável": responsavel_atual,
                    "Funcionalidade": col_a,
                    "Status": normalizar_status(col_b)
                })

    return pd.DataFrame(registros), len(abas_alvo)

# --- CARREGAMENTO ---
try:
    with st.spinner("Carregando dados da planilha..."):
        df, qtd_abas = carregar_dados(URL_PLANILHA)
except Exception as e:
    st.error(f"Erro ao carregar a planilha: {e}")
    st.stop()

if df.empty:
    st.warning("Nenhum dado encontrado nas abas configuradas.")
    st.stop()

# --- BARRA LATERAL ---
if st.sidebar.button("🔄 Atualizar Dados Agora", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

st.sidebar.caption(f"✅ {qtd_abas} abas carregadas da planilha")
st.sidebar.header("🔍 Filtros")

unidades_sel = st.sidebar.multiselect("Unidade (Aba)", options=sorted(df["Unidade"].unique()), default=sorted(df["Unidade"].unique()))
produtos_sel = st.sidebar.multiselect("Produto", options=sorted(df["Produto"].unique()), default=sorted(df["Produto"].unique()))
responsaveis_sel = st.sidebar.multiselect("Responsável", options=sorted(df["Responsável"].unique()), default=sorted(df["Responsável"].unique()))
status_sel = st.sidebar.multiselect("Status", options=sorted(df["Status"].unique()), default=sorted(df["Status"].unique()))

df_filtrado = df[
    (df["Unidade"].isin(unidades_sel)) &
    (df["Produto"].isin(produtos_sel)) &
    (df["Responsável"].isin(responsaveis_sel)) &
    (df["Status"].isin(status_sel))
]

if df_filtrado.empty:
    st.warning("Nenhum dado encontrado para os filtros selecionados.")
    st.stop()

# --- TABELA CONSOLIDADA ---
ct_qtd = pd.crosstab(
    index=[df_filtrado["Produto"], df_filtrado["Responsável"]],
    columns=df_filtrado["Status"],
    margins=True,
    margins_name="Total"
)

status_cols = [c for c in ct_qtd.columns if c != "Total"]
tabela_prod = pd.DataFrame(index=ct_qtd.index)

for col in status_cols:
    pct = (ct_qtd[col] / ct_qtd["Total"] * 100).round(1)
    tabela_prod[f"{col} (%)"] = pct.astype(str) + "% (" + ct_qtd[col].astype(str) + ")"

tabela_prod["Total Geral"] = ct_qtd["Total"]
tabela_prod = tabela_prod.reset_index()

colunas_ordenadas = ["Produto", "Responsável"] + [f"{c} (%)" for c in status_cols] + ["Total Geral"]
tabela_prod = tabela_prod[colunas_ordenadas]

st.dataframe(tabela_prod, use_container_width=True, hide_index=True)