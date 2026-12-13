from pathlib import Path
from datetime import datetime
from urllib.request import urlopen
import json
from commun import ZONE,ETATS,argent,heure,lire,page,st,psycopg

page(2,"Supervision CDC","PostgreSQL, Kafka Connect et NiFi · <b>commerce.public.commandes</b> · Mesures toutes les 4 secondes")
ident=st.number_input("Numéro de commande à comparer",1,9007199254740991,1)
NA="Indisponible"

def get(url):
    try:
        with urlopen(url,timeout=3) as r:
            return json.load(r)
    except (OSError,ValueError):
        return {}

def etat(n):
    d=get("http://connect:8083/connectors/"+n+"/status")
    return d.get("connector",{}).get("state",NA),", ".join(str(t["id"])+" "+t["state"] for t in d.get("tasks",[])) or NA

def archives():
    files=Path("/archive").glob("*/commerce.public.commandes-*.jsonl")
    for f in sorted(files,key=lambda p:p.stat().st_mtime_ns,reverse=True):
        try:
            with f.open("rb") as handle:
                h=json.loads(handle.readline())
            yield {"Heure":datetime.fromtimestamp(h["timestamp"]/1000,ZONE).strftime("%d/%m %H:%M:%S"),"Commande":str(json.loads(h["key"])["payload"]["id"]),"Opération":f.parent.name,"Partition":str(h["partition"]),"Offset":str(h["offset"])}
        except (OSError,ValueError,TypeError,KeyError):
            continue

@st.fragment(run_every=4)
def mesures():
    source,s_tasks=etat("postgres-commandes")
    sink,t_tasks=etat("postgres-sink-commandes")
    group=get("http://kafka-ui:8080/api/clusters/TP-CDC/consumer-groups/connect-postgres-sink-commandes")
    parts=[p for p in (group.get("partitions") or []) if p.get("topic")=="commerce.public.commandes"]
    lag=sum(p["consumerLag"] for p in parts) if parts and all(isinstance(p.get("consumerLag"),int) and p["consumerLag"]>=0 and isinstance(p.get("currentOffset"),int) and p["currentOffset"]>=0 for p in parts) else NA
    c1,c2,c3=st.columns(3)
    for col,name,val,task in [(c1,"Source Debezium",source,s_tasks),(c2,"Sink JDBC",sink,t_tasks)]:
        col.metric(name,val)
        col.caption("Tâche "+task)
    c3.metric("Retard du sink",str(lag))
    c3.caption("connect-postgres-sink-commandes")
    for col,role,name in zip(st.columns(2),["SOURCE_READ","TARGET_READ"],["commandes","commandes_cible"]):
        with col.container(border=True):
            st.subheader(f"{name}  /  #{ident}")
            try:
                rows=lire(role,"WHERE id=%s",(ident,))
                if rows:
                    r=rows[0]
                    st.write(f"**{ETATS[r['statut']]}**  ·  {argent(r['montant'])} {r['devise'] or 'devise inconnue'}")
                else: st.caption("Commande absente")
            except psycopg.Error:
                st.warning("Lecture indisponible")
    st.subheader("Journal NiFi")
    only=st.checkbox("Uniquement la commande sélectionnée")
    result=[]
    for e in archives():
        if not only or str(ident)==e["Commande"]: result.append(e)
        if len(result)>=8: break
    if result: st.dataframe(result,hide_index=True,use_container_width=True)
    else: st.caption("Aucune archive disponible pour cette sélection.")
    st.caption("Mesure à "+heure()+" (Casablanca)   ·   [Kafka UI](http://127.0.0.1:8080)   ·   [NiFi](https://localhost:8443/nifi/)")
mesures()
