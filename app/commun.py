import os
from decimal import Decimal
from html import escape
from datetime import datetime
from zoneinfo import ZoneInfo
import psycopg
from psycopg.rows import dict_row
import streamlit as st

ETATS = {"EN_ATTENTE":"En attente", "PAYEE":"Payée", "EXPEDIEE":"Expédiée", "ANNULEE":"Annulée"}
ZONE = ZoneInfo("Africa/Casablanca")
COLS = "id,client_id,statut,montant,devise,date_creation,date_modification,cle_test"

def heure():
    return datetime.now(ZONE).strftime("%H:%M:%S")

def argent(val):
    return f"{Decimal(val):,.2f}".replace(",", " ").replace(".", ",")

def base(role):
    source = role != "TARGET_READ"
    return psycopg.connect(host="postgres" if source else "postgres-sink",
        dbname="commandes" if source else "commandes_cible",
        user="cdc_boutique" if role=="SHOP" else "cdc_lecture",
        password=os.environ[role+"_PASSWORD"],connect_timeout=4,
        options="-c statement_timeout=6000",row_factory=dict_row)

def lire(role, condition="", params=()):
    with base(role) as db:
        return db.execute(f"SELECT {COLS} FROM public.commandes {condition} ORDER BY id DESC",params).fetchall()

def page(section, titre, description):
    st.set_page_config(page_title=titre+" | CDC",layout="wide")
    st.html("""<style>
    [data-testid="stHeader"] {background:transparent;height:0;visibility:hidden}
    .block-container{max-width:1200px;padding:1.5rem 2.6rem 4rem}
    .top{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid #cddadc;padding-bottom:17px;margin-bottom:6px;flex-wrap:wrap;gap:12px}
    .top b{font-size:19px;color:#163947;letter-spacing:-.5px}
    .top b span{background:#006f62;color:white;border-radius:6px;padding:5px 9px;margin-right:10px;letter-spacing:1px;font-size:14px}
    .top a{padding:7px 12px;font-size:14px;font-weight:600;text-decoration:none;color:#486372}
    .top a.sel{background:#ddf1ec;color:#00665c;border-radius:6px}
    h1{font-size:33px!important;letter-spacing:-1.1px!important;padding:0 0 5px!important}
    h3{font-size:19px!important;padding:0!important}
    [data-testid="stMetric"]{background:white;border:1px solid #d8e3e4;border-radius:10px;padding:13px 17px}
    [data-testid="stMetricValue"]{font-size:26px;font-weight:650}
    [data-testid="stVerticalBlockBorderWrapper"]{background:white}
    .hint{color:#506977;font-size:15px;margin-bottom:4px}
    .badge{display:inline-block;padding:3px 9px;border-radius:5px;font-weight:600;font-size:13px}
    .rows{background:white;border:1px solid #dbe4e6;border-radius:9px;overflow:auto}
    .rows table{border-collapse:collapse;width:100%;font-size:14px;text-align:left}
    .rows th,.rows td{border:0!important;padding:10px 14px!important;white-space:nowrap}
    .rows th{font-size:12px;background:#e9f0f2;color:#43606b}.rows td{border-top:1px solid #e8eef0!important}
    .rows td:last-child,.rows th:last-child{text-align:right;font-variant-numeric:tabular-nums}
    @media(max-width:700px){.block-container{padding:1rem}.top a{padding:5px}.top b{font-size:16px}}
    </style>""")
    links="".join(f'<a target="_self" class="{"sel" if i==section else ""}" href="http://127.0.0.1:{8501+i}">{n}</a>' for i,n in enumerate(["Boutique","Ventes","Supervision"]))
    st.html(f'<div class="top"><b><span>CDC</span>Commandes</b><nav>{links}</nav></div>')
    st.html(f'<h1>{titre}</h1><div class="hint">{description}</div>')

def tableau(rows,limite=10):
    if not rows:
        st.info("Aucune commande à afficher.")
        return
    couleurs={"PAYEE":("#d9f4e9","#08634c"),"EN_ATTENTE":("#fff0d4","#82520c"),"EXPEDIEE":("#e0ebff","#234976"),"ANNULEE":("#fce3df","#892d1e")}
    html='<div class="rows"><table><tr><th>Commande</th><th>Client</th><th>Création</th><th>Statut</th><th>Montant</th></tr>'
    for r in rows[:limite]:
        bg,fg=couleurs[r["statut"]]
        d=r["date_creation"].astimezone(ZONE).strftime("%d/%m/%Y  %H:%M")
        html+=f'<tr><td><b>#{r["id"]}</b></td><td>{r["client_id"]}</td><td>{d}</td><td><span class="badge" style="background:{bg};color:{fg}">{ETATS[r["statut"]]}</span></td><td>{argent(r["montant"])} {escape(r["devise"] or "devise inconnue")}</td></tr>'
    st.html(html+"</table></div>")
