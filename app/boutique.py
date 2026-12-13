import time
from uuid import uuid4
from commun import ETATS, base, lire, page, tableau, Decimal, st, psycopg

page(0,"Boutique de démonstration","Créez et modifiez des commandes de test dans la base source <b>commandes</b>.")
ss=st.session_state

def ajouter(client, montant, quantite, cle):
    with base("SHOP") as db:
        return db.execute("""
          INSERT INTO public.commandes (client_id,montant,statut,devise,cle_test)
          SELECT %s::int+i,%s::numeric+i,'EN_ATTENTE','MAD',%s::text||'-'||i
          FROM generate_series(0,%s::int-1) i
          ON CONFLICT (cle_test) DO NOTHING RETURNING id
        """,(int(client),Decimal(str(montant)),cle,quantite)).fetchall()

def succes(msg):
    ss["retour"]=msg
    st.rerun()

def creer(client,montant,n):
    ids=ajouter(client,montant,n,ss.requete)
    ss.requete="ui-"+uuid4().hex
    if ids:
        ss["dernier"]=ids[0]["id"]
        succes(f"Commande #{ids[0]['id']} créée." if n==1 else f"{len(ids)} commandes créées, de #{ids[0]['id']} à #{ids[-1]['id']}.")
    else:
        st.info("Demande déjà traitée.")

ss.setdefault("requete","ui-"+uuid4().hex)
if "retour" in ss:
    st.success(ss.pop("retour"))
try:
    commandes=lire("SHOP","WHERE cle_test LIKE 'ui-%%'")
except psycopg.Error:
    st.error("Base source indisponible. Vérifiez PostgreSQL et les droits de la boutique.")
    st.stop()
a,b=st.columns([1,1.18],gap="medium")
with a:
    with st.container(border=True):
        st.subheader("Nouvelle commande")
        with st.form("ajout",border=False):
            client=st.number_input("Numéro client",1,99999999,101)
            montant=st.number_input("Montant (MAD)",0.01,999999.99,125.0,step=5.0)
            if st.form_submit_button("Créer la commande",type="primary",use_container_width=True):
                try: creer(client,montant,1)
                except psycopg.Error: st.error("Création impossible. Vérifiez la source.")
with b:
    with st.container(border=True):
        st.subheader("Gestion des commandes")
        if commandes:
            choix={r["id"]:r for r in commandes}
            ident=st.selectbox("Commande de test",list(choix),format_func=lambda i:f"#{i}   ·   Client {choix[i]['client_id']}")
            r=choix[ident]
            x,y=st.columns(2)
            statut=x.selectbox("Statut",list(ETATS),index=list(ETATS).index(r["statut"]),format_func=ETATS.get,key=f"s{ident}-{r['date_modification']}")
            prix=y.number_input("Nouveau montant (MAD)",0.01,999999.99,float(r["montant"]),step=5.0,key=f"m{ident}-{r['date_modification']}")
            x,y=st.columns(2)
            save=x.button("Enregistrer",use_container_width=True)
            pay=y.button("Marquer payée",use_container_width=True,disabled=r["statut"]=="PAYEE")
            with st.expander("Supprimer cette commande"):
                delete=st.button(f"Confirmer la suppression de #{ident}")
            if save or pay or delete:
                try:
                    with base("SHOP") as db:
                        cond=" WHERE id=%s AND cle_test=%s AND date_modification IS NOT DISTINCT FROM %s RETURNING id"
                        key=(ident,r["cle_test"],r["date_modification"])
                        if delete:
                            res=db.execute("DELETE FROM public.commandes"+cond,key)
                        else:
                            res=db.execute("UPDATE public.commandes SET statut=%s,montant=%s"+cond,("PAYEE" if pay else statut,r["montant"] if pay else Decimal(str(prix)),*key))
                        if not res.fetchone():
                            raise ValueError()
                    succes(f"Commande #{ident} "+("supprimée." if delete else "mise à jour."))
                except (ValueError, psycopg.Error):
                    st.error("Modification impossible. Rechargez les données.")
        else:
            st.info("Créez une commande de test pour modifier son statut ou son montant.")
            st.caption("Les commandes historiques restent protégées.")
with st.expander("Génération de lots",expanded="gen" in ss):
    st.caption("Les commandes sont créées en MAD avec le statut En attente. Le générateur s’arrête à la limite choisie ou à la fermeture de la page.")
    if st.button("Créer 100 commandes"):
        try: creer(2000,25,100)
        except psycopg.Error: st.error("Lot refusé par la source.")
    limite=st.slider("Nombre maximal de commandes",1,100,10,disabled="gen" in ss)
    if "gen" not in ss and st.button("Démarrer le générateur"):
        ss.gen=("ui-"+uuid4().hex,0,limite,time.monotonic()+300)
        st.rerun()
@st.fragment(run_every=2 if "gen" in ss else None)
def generer():
    if "gen" not in ss: return
    cle,i,n,fin=ss.gen
    if st.button("Arrêter le générateur") or i>=n or time.monotonic()>=fin:
        del ss.gen
        succes(f"Génération terminée après {i} commandes.")
    try:
        ajouter(3000+i,50+i,1,cle+"-"+str(i))
        ss.gen=(cle,i+1,n,fin)
        st.progress((i+1)/n,text=f"{i+1} sur {n} commandes")
    except psycopg.Error:
        del ss.gen
        st.error("Génération interrompue. Vérifiez la source.")
generer()
st.subheader("Dernières commandes de test")
tableau(commandes,8)
