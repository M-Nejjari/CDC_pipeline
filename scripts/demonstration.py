import argparse, hashlib, json, time, uuid
from datetime import datetime, timezone
from urllib.request import urlopen
import verifier_sink as v

topic = "commerce.public.commandes"
traces = []
def note(step, **data):
    event = dict(utc=datetime.now(timezone.utc).isoformat(timespec="milliseconds"), etape=step, **data)
    traces.append(event)
    print(json.dumps(event,ensure_ascii=False),flush=True)

def require(test,msg):
    if not test:
        raise RuntimeError(msg)

def discover():
    names=v.api("GET","/connectors")
    found=[]
    for name in names:
        cfg=v.api("GET",f"/connectors/{name}/config")
        if cfg["connector.class"].endswith(".JdbcSinkConnector") and cfg["topics"]==topic and cfg["connection.url"].endswith("/commandes_cible") and cfg["collection.name.format"]=="commandes":
            found.append(name)
    require(len(found)==1,"Sink absent ou ambigu")
    v.SINK=found[0]
    require(v.running(v.SOURCE) and v.running(v.SINK),"Les deux connecteurs et leurs tâches doivent être RUNNING")
    return found[0]

def offsets(group):
    url="http://127.0.0.1:8080/api/clusters/TP-CDC/consumer-groups/"+group
    with urlopen(url,timeout=5) as r:
        items=[x for x in json.load(r)["partitions"] if x["topic"]==topic]
    require(items and all(isinstance(x.get(k),int) and x[k]>=0 for k in ("currentOffset","endOffset","consumerLag") for x in items),"Offsets indisponibles")
    return {"lag":sum(x["consumerLag"] for x in items),"partitions":[[x["partition"],x["currentOffset"],x["endOffset"]] for x in items]}

def mesure(sink,condition):
    def fetch():
        x=offsets("connect-"+sink)
        return x if condition(x["lag"]) else None
    return v.wait("retard du sink",fetch,150)

def rows(db,key):
    text=v.sql(db,f"SELECT id,statut,montant,devise FROM public.commandes WHERE cle_test LIKE '{key}-%' ORDER BY id")
    return {int(i):[s,a,d] for i,s,a,d in (line.split("|") for line in text.splitlines())}

def differences(src,dst):
    return {"absentes":sorted(src.keys()-dst.keys()),"en_trop":sorted(dst.keys()-src.keys()),
            "divergentes":sorted(i for i in src.keys() & dst.keys() if src[i]!=dst[i])}

def archives(i):
    events=[]
    for f in (v.ROOT/"data/nifi-output").glob("*/commerce.public.commandes-*.jsonl"):
        try:
            h=json.loads(f.read_bytes().split(b"\n",1)[0])
            if json.loads(h["key"])["payload"]["id"]==i:
                events.append((h["offset"],"tombstone" if h["tombstone"] else h["op"]))
        except (ValueError,KeyError,TypeError):
            continue
    return sorted(events)

def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()

def episode(sink,delay):
    key="demo-"+uuid.uuid4().hex
    pending=["EN_ATTENTE","125.00","MAD"]
    paid=["PAYEE","125.00","MAD"]
    i=int(v.sql("source",f"INSERT INTO public.commandes(client_id,statut,montant,devise,cle_test) VALUES (991030,'EN_ATTENTE',125.00,'MAD','{key}-principal') RETURNING id"))
    v.wait("insertion",lambda:rows("sink",key)==rows("source",key)=={i:pending})
    initial=mesure(sink,lambda lag:lag==0)
    note("reference",lot=key,id=i,source=pending,cible=pending,**initial)
    require(v.running(sink),"Le sink a changé d'état")
    try:
        v.api("PUT",f"/connectors/{sink}/pause")
        def paused():
            s=v.status(sink)
            return s["connector"]["state"]=="PAUSED" and s["tasks"] and all(t["state"]=="PAUSED" for t in s["tasks"])
        v.wait("pause",paused)
        require(v.running(v.SOURCE),"Capture interrompue")
        note("pause",sink=sink,taches="PAUSED",source="RUNNING")
        v.sql("source",f"UPDATE public.commandes SET statut='PAYEE' WHERE id={i} AND cle_test='{key}-principal'")
        ids=v.sql("source",f"""INSERT INTO public.commandes(client_id,statut,montant,devise,cle_test)
            SELECT 2100+g, (ARRAY['PAYEE','EN_ATTENTE','EXPEDIEE','ANNULEE','PAYEE'])[1+g%5],
            20+g*1.25,'MAD','{key}-'||g FROM generate_series(1,100) g RETURNING id""")
        batch=[int(a) for a in ids.splitlines()]
        require(len(set(batch))==100,"Lot incomplet")
        event=v.wait("paiement archivé",lambda:v.payment(i))
        backlog=mesure(sink,lambda lag:lag>initial["lag"])
        src=rows("source",key)
        dst=rows("sink",key)
        require(set(src)==set(batch+[i]) and src[i]==paid and dst=={i:pending},"Divergence attendue non observée")
        require(paused() and v.running(v.SOURCE),"États des tâches inattendus")
        note("pendant_pause",id=i,source=src[i],cible=dst[i],audit=event,lot_de=len(batch),premier=min(batch),dernier=max(batch),**backlog)
        time.sleep(delay)
    finally:
        v.api("PUT",f"/connectors/{sink}/resume")
        v.wait("reprise",lambda:v.running(sink))
        note("reprise",sink="RUNNING")
    v.wait("101 commandes",lambda:rows("sink",key)==src,150)
    final=mesure(sink,lambda lag:lag==0)
    dst=rows("sink",key)
    diff=differences(rows("source",key),dst)
    note("comparaison",id=i,cible=dst.get(i),nombre=len(dst),**diff,**final)
    require(dst==src and not any(diff.values()),"Comparaison incorrecte")
    if delay: time.sleep(min(delay,8))
    deleted=v.sql("source",f"DELETE FROM public.commandes WHERE id={i} AND cle_test='{key}-principal' RETURNING id")
    require(deleted==str(i),"Suppression non confirmée")
    src.pop(i)
    v.wait("suppression de la seule commande test",lambda:rows("sink",key)==rows("source",key)==src)
    v.wait("historique NiFi",lambda:[op for off,op in archives(i)]==["c","u","d","tombstone"],90)
    settled=mesure(sink,lambda lag:lag==0)
    note("suppression",id=i,historique=archives(i),restantes=len(src),empreinte=digest(src),**settled)
    return key,src

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--attente",type=int,choices=range(31),default=0)
    parser.add_argument("--cycles",type=int,choices=[1,2],default=2)
    args=parser.parse_args()
    dest=v.ROOT/"preuves"/"runs"
    dest.mkdir(exist_ok=True,parents=True)
    path=dest/f"demo-{time.time_ns()}.json"
    try:
        sink=discover()
        lots=[]
        for _ in range(args.cycles):
            lots.append(episode(sink,args.attente))
        for key,data in lots:
            require(rows("source",key)==rows("sink",key)==data,"Lot précédent altéré")
        require(v.running(sink) and v.running(v.SOURCE),"Tâche finale inactive")
        note("PASS",lots_intacts=len(lots),source="RUNNING",sink="RUNNING",nifi=offsets("nifi-commandes-tp"))
    except BaseException as exc:
        note("FAIL",erreur=str(exc))
        raise
    finally:
        path.write_text(json.dumps(traces,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")
