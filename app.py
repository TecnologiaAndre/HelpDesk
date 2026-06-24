import streamlit as st
import pandas as pd
import plotly.express as px
from supabase import create_client, Client
from ldap3 import Server, Connection, ALL  # Certifique-se de ter rodado: pip install ldap3

# --- CONFIGURAÇÃO DO SUPABASE ---
SUPABASE_URL = 
SUPABASE_KEY = 

@st.cache_resource
def init_supabase() -> Client:
    return create_client(SUPABASE_URL, SUPABASE_KEY)

supabase = init_supabase()

# --- CONFIGURAÇÃO DO ACTIVE DIRECTORY (AD) ---
AD_SERVER = "192.168.1.10"   # 🖥️ ALTERE PARA O IP OU HOSTNAME DO SEU CONTROLADOR DE DOMÍNIO
DOMINIO = "SUAEMPRESA"       # 🏢 ALTERE PARA O NOME NETBIOS DO SEU DOMÍNIO (Ex: CONTOSO)

def autenticar_no_ad(usuario, senha):
    try:
        server = Server(AD_SERVER, get_info=ALL)
        # O formato padrão do Windows costuma ser DOMINIO\usuario
        conn = Connection(server, user=f"{DOMINIO}\\{usuario}", password=senha, authentication='NTLM')
        
        if conn.bind():
            conn.unbind()
            return True
        return False
    except Exception as e:
        st.error(f"Erro de infraestrutura ao contactar o servidor AD: {e}")
        return False

# --- CONFIGURAÇÃO DA PÁGINA ---
st.set_page_config(page_title="Helpdesk T.I.", page_icon="💻", layout="wide")

# --- GERENCIAMENTO DE SESSÃO (LOGIN STATE) ---
if "autenticado" not in st.session_state:
    st.session_state.autenticado = False
    st.session_state.usuario_ad = ""

# --- TELA DE LOGIN CASO NÃO ESTEJA AUTENTICADO ---
if not st.session_state.autenticado:
    st.title("🔒 Helpdesk T.I. - Controle de Acesso")
    st.write("Por favor, faça login utilizando suas credenciais de rede padrão (Active Directory).")
    
    with st.container(border=True):
        col_login, _ = st.columns([1, 2])
        with col_login:
            usuario_input = st.text_input("Usuário da Rede", placeholder="Ex: joao.silva")
            senha_input = st.text_input("Senha da Rede", type="password")
            botao_login = st.button("Entrar no Sistema", use_container_width=True)
            
            if botao_login:
                if usuario_input and senha_input:
                    with st.spinner("Autenticando com o servidor de domínio..."):
                        if autenticar_no_ad(usuario_input, senha_input):
                            st.session_state.autenticado = True
                            st.session_state.usuario_ad = usuario_input.lower()
                            st.success("Acesso autorizado!")
                            st.rerun()
                        else:
                            st.error("❌ Usuário ou senha incorretos no Active Directory.")
                else:
                    st.warning("⚠️ Preencha ambos os campos.")
    st.stop() # Interrompe a execução do script aqui até logar

# =========================================================================
# SE CHEGOU AQUI, O USUÁRIO JÁ ESTÁ AUTENTICADO NO AD
# =========================================================================

st.title("🎫 Sistema de Chamados de T.I. com Dashboard")

# Barra lateral para identificação do usuário e Logout
st.sidebar.markdown(f"👤 Usuário: **{st.session_state.usuario_ad}**")
st.sidebar.markdown(f"🏢 Domínio: `{DOMINIO}`")
if st.sidebar.button("Logoff / Sair"):
    st.session_state.autenticado = False
    st.session_state.usuario_ad = ""
    st.rerun()

# --- CARREGAR CATÁLOGO DE PROBLEMAS ---
try:
    response_catalogo = supabase.table("catalogo_problemas").select("*").execute()
    lista_problemas = response_catalogo.data
    catalogo_dict = {p['titulo_problema']: p for p in lista_problemas}
except Exception as e:
    st.error(f"Erro ao carregar catálogo: {e}")
    catalogo_dict = {}

# --- ABAS DA APLICAÇÃO ---
aba_criar, aba_dashboard, aba_visualizar = st.tabs([
    "🆕 Abrir Chamado", 
    "📊 Dashboard de Métricas", 
    "📋 Painel de Chamados"
])

# --- ABA 1: CRIAR CHAMADO ---
with aba_criar:
    st.header("Selecione o seu problema")
    if catalogo_dict:
        opcao_selecionada = st.selectbox("O que está acontecendo?", options=list(catalogo_dict.keys()), index=0)
        problema_escolhido = catalogo_dict[opcao_selecionada]
        
        st.markdown("---")
        with st.form("form_chamado", clear_on_submit=True):
            st.info(f"**Categoria Detectada:** {problema_escolhido['categoria']}")
            observacao_usuario = st.text_area("Informações adicionais (Opcional)", placeholder="Ex: Patrimônio do equipamento, sala, urgência...")
            botao_enviar = st.form_submit_button("Confirmar e Abrir Chamado")
            
            if botao_enviar:
                descricao_final = problema_escolhido['descricao_padrao']
                if observacao_usuario:
                    descricao_final += f"\n\n**Observação do usuário:** {observacao_usuario}"
                    
                dados_chamado = {
                    "titulo": problema_escolhido['titulo_problema'],
                    "categoria": problema_escolhido['categoria'],
                    "descricao": descricao_final,
                    "status": "Aberto",
                    "criado_por": st.session_state.usuario_ad # 🔑 GRAVA O USUÁRIO DO AD AQUI
                }
                supabase.table("chamados").insert(dados_chamado).execute()
                st.success("🎉 Chamado aberto com sucesso!")
                st.rerun()

# --- BUSCAR DADOS DOS CHAMADOS ---
try:
    response_chamados = supabase.table("chamados").select("*").order("criado_em", desc=True).execute()
    chamados_dados = response_chamados.data
except Exception as e:
    st.error(f"Erro ao carregar chamados: {e}")
    chamados_dados = []

# --- ABA 2: DASHBOARD ---
with aba_dashboard:
    st.header("Indicadores de Desempenho (T.I.)")
    if not chamados_dados:
        st.info("Sem dados suficientes no banco de dados para gerar os gráficos.")
    else:
        df = pd.DataFrame(chamados_dados)
        
        total_chamados = len(df)
        abertos = len(df[df['status'] == 'Aberto'])
        em_atendimento = len(df[df['status'] == 'Em Atendimento'])
        resolvidos = len(df[df['status'] == 'Resolvido'])
        
        col_m1, col_m2, col_m3, col_m4 = st.columns(4)
        col_m1.metric("Total de Chamados", total_chamados)
        col_m2.metric("Abertos 🔴", abertos)
        col_m3.metric("Em Atendimento 🟡", em_atendimento)
        col_m4.metric("Resolvidos 🟢", resolvidos)
        
        st.markdown("---")
        col_g1, col_g2 = st.columns(2)
        with col_g1:
            st.subheader("Distribuição por Status")
            fig_status = px.pie(df, names='status', color='status',
                                color_discrete_map={'Aberto': '#EF553B', 'Em Atendimento': '#FECB52', 'Resolvido': '#00CC96'})
            st.plotly_chart(fig_status, use_container_width=True)
        with col_g2:
            st.subheader("Volume por Categoria")
            contagem_categoria = df['categoria'].value_counts().reset_index()
            contagem_categoria.columns = ['Categoria', 'Quantidade']
            fig_cat = px.bar(contagem_categoria, x='Categoria', y='Quantidade', color='Categoria', text_auto=True)
            st.plotly_chart(fig_cat, use_container_width=True)

# --- ABA 3: LISTA DE CHAMADOS E ATUALIZAÇÃO ---
with aba_visualizar:
    st.header("Gerenciamento de Chamados")
    if not chamados_dados:
        st.info("Nenhum chamado registrado até o momento.")
    else:
        for chamado in chamados_dados:
            with st.container(border=True):
                col1, col2, col3 = st.columns([3, 1, 1])
                with col1:
                    st.subheader(f"#{chamado['id']} - {chamado['titulo']}")
                    # Exibe quem foi o usuário do AD que abriu o ticket
                    criador = chamado.get('criado_por') or "Não Identificado"
                    st.caption(f"**Usuário:** {criador} | **Categoria:** {chamado['categoria']} | **Criado em:** {chamado['criado_em'][:10]}")
                    st.write(chamado['descricao'])
                with col2:
                    status = chamado['status']
                    if status == "Aberto": st.error(f"🔴 {status}")
                    elif status == "Em Atendimento": st.warning(f"🟡 {status}")
                    else: st.success(f"🟢 {status}")
                with col3:
                    novo_status = st.selectbox(
                        "Alterar Status", ["Aberto", "Em Atendimento", "Resolvido"], 
                        key=f"status_{chamado['id']}",
                        index=["Aberto", "Em Atendimento", "Resolvido"].index(status)
                    )
                    if novo_status != status:
                        supabase.table("chamados").update({"status": novo_status}).eq("id", chamado['id']).execute()
                        st.rerun()