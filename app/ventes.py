from commun import ETATS, lire, heure, argent, tableau, page, st, psycopg

page(1,"Tableau des ventes","État courant de <b>commandes_cible</b> · Lecture seule · Actualisation toutes les 3 secondes")
filtre=st.text_input("Rechercher une commande ou un client",placeholder="Numéro de commande ou de client").strip().lstrip("#")

@st.fragment(run_every=3)
def ventes():
    try:
        rows=lire("TARGET_READ")
    except psycopg.Error:
        st.error("Base cible indisponible. Vente et indicateurs suspendus.")
        st.caption("Dernière lecture réussie : "+st.session_state.get("heure","indisponible"))
        return
    st.session_state.heure=heure()
    paid=[r for r in rows if r["statut"]=="PAYEE" and r["devise"]=="MAD"]
    counts={k:sum(r["statut"]==k for r in rows) for k in ETATS}
    c1,c2,c3=st.columns([1,1,1.3])
    c1.metric("Commandes",len(rows))
    c2.metric("En attente",counts["EN_ATTENTE"])
    c3.metric("Montant payé en MAD",argent(sum(r["montant"] for r in paid)))
    st.caption(f"Dernière lecture réussie à {st.session_state.heure} (Casablanca)   ·   {sum(not r['devise'] for r in rows)} commandes sans devise exclues du total monétaire.")
    colors=["#d28a36","#007568","#517cb1","#9e5c67"]
    bar="".join(f'<div style="height:9px;background:{color};width:{100*counts[k]/max(1,len(rows))}%"></div>' for color,k in zip(colors,ETATS))
    legend="".join(f'<div><span style="color:{color}">●</span> {label} <b>{counts[k]}</b></div>' for (k,label),color in zip(ETATS.items(),colors))
    st.html(f'<div style="display:flex;border-radius:6px;overflow:hidden">{bar}</div><div style="display:flex;gap:25px;flex-wrap:wrap;margin-top:10px;font-size:14px">{legend}</div>')
    found=[r for r in rows if not filtre or filtre in (str(r["id"]),str(r["client_id"]))]
    st.subheader(f"Commandes affichées ({len(found)})")
    debut=0
    if len(found)>12:
        p=st.selectbox("Page",range(1,(len(found)+11)//12+1),key="page_"+filtre)
        debut=12*(p-1)
    tableau(found[debut:],12)
ventes()
