import json, ssl, time, uuid, os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from urllib.error import HTTPError

root=Path(__file__).resolve().parents[1]
port=int(os.getenv("NIFI_LOCAL_PORT","8443"))
base=f"https://localhost:{port}/nifi-api/"
headers={"Host":"localhost:8443"}
context=ssl._create_unverified_context()

def api(route,method="GET",data=None,typ="application/json"):
    if isinstance(data,dict):
        data=json.dumps(data).encode()
    request=Request(base+route,data,headers={**headers,"Content-Type":typ},method=method)
    with urlopen(request,context=context,timeout=15) as response:
        content=response.read().decode()
    return json.loads(content) if content.startswith(("{","[")) else content

def attendre(fn,label,seconds=150):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        try:
            result=fn()
            if result:return result
        except HTTPError as e:
            if e.code not in [502,503,504]:raise
        except OSError:
            pass
        time.sleep(2)
    raise RuntimeError("NiFi indisponible : "+label)

def flow(group):
    return api("flow/process-groups/"+group)["processGroupFlow"]["flow"]

def install():
    password=next(line.split("=",1)[1] for line in (root/".env").read_text().splitlines() if line.startswith("NIFI_PASSWORD="))
    credentials=urlencode(dict(username="etudiant",password=password)).encode()
    token=attendre(lambda:api("access/token","POST",credentials,"application/x-www-form-urlencoded"),"connexion")
    headers["Authorization"]="Bearer "+token
    matches=[g for g in flow("root")["processGroups"] if g["component"]["name"]=="TP CDC"]
    if len(matches)>1: raise RuntimeError("Plusieurs groupes TP CDC")
    if matches:
        gid=matches[0]["id"]
    else:
        boundary=uuid.uuid4().hex
        parts=[]
        form={"groupName":"TP CDC","positionX":"100","positionY":"100","clientId":str(uuid.uuid4()),"disconnectedNodeAcknowledged":"false"}
        for k,v in form.items():
            parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="commandes.json"\r\nContent-Type: application/json\r\n\r\n'.encode())
        parts.append((root/"nifi/commandes.json").read_bytes())
        parts.append(f'\r\n--{boundary}--\r\n'.encode())
        gid=api("process-groups/root/process-groups/upload","POST",b"".join(parts),"multipart/form-data; boundary="+boundary)["id"]
    current=flow(gid)["processors"]
    if len(current)!=12 or not any(p["component"]["config"]["properties"].get("Group ID")=="nifi-commandes-tp" for p in current):
        raise RuntimeError("Flux existant différent, vérifier le canevas")
    def services():
        return api("flow/process-groups/"+gid+"/controller-services")["controllerServices"]
    for s in services():
        if s["component"]["state"]=="DISABLED":
            api("controller-services/"+s["id"]+"/run-status","PUT",dict(revision=s["revision"],state="ENABLED"))
    attendre(lambda:all(s["component"]["state"]=="ENABLED" for s in services()),"service Kafka")
    def processors():
        return [p["component"] for p in flow(gid)["processors"]]
    attendre(lambda:all(p.get("validationStatus")=="VALID" or p["state"]=="RUNNING" for p in processors()),"validation")
    if not all(p["state"]=="RUNNING" for p in processors()):
        api("flow/process-groups/"+gid,"PUT",dict(id=gid,state="RUNNING"))
    attendre(lambda:all(p["state"]=="RUNNING" for p in processors()),"démarrage")
    print("NiFi TP CDC : 12 processeurs RUNNING")

if __name__=="__main__":
    install()
