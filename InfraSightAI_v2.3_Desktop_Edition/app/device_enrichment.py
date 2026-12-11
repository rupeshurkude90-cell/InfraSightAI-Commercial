"""Read-only, bounded agentless enrichment for authorised LAN inventory."""
from __future__ import annotations
import re, socket, urllib.request, urllib.error, xml.etree.ElementTree as ET, os
from typing import Any

HTTP_PORTS=(80,443,8080,8443,8008,8009)

def _http_fingerprint(ip:str, port:int)->dict[str,Any]:
    scheme="https" if port in (443,8443) else "http"
    req=urllib.request.Request(f"{scheme}://{ip}:{port}/",headers={"User-Agent":"InfraSightAI-Inventory/2.4","Accept":"text/html,*/*"})
    try:
        with urllib.request.urlopen(req,timeout=1.4) as r:
            body=r.read(32768).decode("utf-8","ignore")
            title=re.search(r"(?is)<title[^>]*>(.*?)</title>",body)
            return {"http_server":r.headers.get("Server"),"http_title":re.sub(r"\s+"," ",title.group(1)).strip()[:120] if title else None,"http_status":r.status}
    except Exception:
        return {}

def _snmp_fingerprint(ip:str)->dict[str,Any]:
    """Use Net-SNMP snmpget if installed; credentials are never guessed or transmitted."""
    import shutil, subprocess
    exe=shutil.which("snmpget")
    community=os.getenv("INFRASIGHT_SNMP_COMMUNITY", "").strip()
    if not community: return {"snmp_status":"not_configured"}
    if not exe: return {"snmp_status":"client_not_installed"}
    try:
        p=subprocess.run([exe,"-v2c","-c",community,"-t","1","-r","0",ip,"1.3.6.1.2.1.1.1.0"],capture_output=True,text=True,timeout=2)
        if p.returncode==0:
            lines=[x.strip() for x in p.stdout.splitlines() if "=" in x]
            values=[x.split("=",1)[1].strip().strip('"') for x in lines]
            return {"snmp_status":"responded","snmp_sysdescr":values[0][:240] if values else None,"snmp_objects":len(lines)}
        return {"snmp_status":"no_response_or_access_denied"}
    except Exception: return {"snmp_status":"probe_failed"}

def enrich_device(device:dict[str,Any], responses:list[str]|None=None)->dict[str,Any]:
    """Augment a discovery record with passive banners and protocol metadata."""
    out=dict(device); responses=responses or []; evidence=[]
    text="\n".join(responses)
    # SSDP commonly exposes manufacturer/model/firmware in response headers or XML description.
    for key,patterns in {"manufacturer":[r"(?im)^manufacturer\s*:\s*(.+)$"],"model":[r"(?im)^modelName\s*:\s*(.+)$",r"(?im)^model\s*:\s*(.+)$"],"firmware":[r"(?im)^firmware\s*:\s*(.+)$",r"(?im)^softwareVersion\s*:\s*(.+)$"]}.items():
        if not out.get(key) or out.get(key)=="Unknown":
            for pat in patterns:
                m=re.search(pat,text)
                if m: out[key]=m.group(1).strip()[:160]; evidence.append("SSDP metadata"); break
    # Extract UPnP XML device descriptor fields if the response contains a location URL.
    loc=re.search(r"(?im)^location\s*:\s*(https?://[^\s]+)",text)
    if loc:
        try:
            with urllib.request.urlopen(loc.group(1),timeout=1.5) as r: xml=r.read(65536)
            root=ET.fromstring(xml)
            vals={x.tag.split("}")[-1].lower(): (x.text or "").strip() for x in root.iter()}
            for target,keys in (("manufacturer",("manufacturer","manufacturername")),("model",("modelname","modelnumber")),("firmware",("softwareversion","firmwareversion"))):
                if not out.get(target) or out.get(target)=="Unknown":
                    v=next((vals[k] for k in keys if vals.get(k)),None)
                    if v: out[target]=v[:160]; evidence.append("UPnP device description")
            if vals.get("friendlyname"): out["friendly_name"]=vals["friendlyname"][:160]
        except Exception: pass
    ports=out.get("services",[])
    for p in HTTP_PORTS:
        if any(str(p) in str(x) for x in ports):
            fp=_http_fingerprint(out["ip"],p)
            if fp: out.update(fp); evidence.append("HTTP banner"); break
    if os.getenv("INFRASIGHT_SNMP_COMMUNITY", "").strip():
        snmp=_snmp_fingerprint(out["ip"]); out.update(snmp)
        if snmp.get("snmp_sysdescr"): evidence.append("SNMP system MIB")
    if out.get("manufacturer") not in (None,"Unknown"): out["manufacturer_source"]="MAC OUI or protocol metadata"
    out["model"]=out.get("model") or None
    out["firmware"]=out.get("firmware") or None
    out["os_details"]=out.get("snmp_sysdescr") or None
    out["enrichment_sources"]=sorted(set(evidence))
    fields=(out.get("manufacturer"),out.get("model"),out.get("firmware"),out.get("http_server"),out.get("snmp_sysdescr"),out.get("hostname"))
    out["enrichment_status"]="enriched" if sum(bool(x) and x!="Unknown" for x in fields)>=3 else ("partial" if any(fields) else "basic discovery only")
    out["data_limitations"]="Agentless inventory is limited to information exposed by network protocols and device permissions."
    return out
