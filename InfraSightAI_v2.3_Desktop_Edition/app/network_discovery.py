"""Agentless, read-only discovery for IPv4 LANs the operator is authorised to scan."""
from __future__ import annotations
import ipaddress, platform, re, socket, subprocess, time, os
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any
import psutil
from app.device_enrichment import enrich_device

TCP_PORTS = {
    22: "SSH", 23: "Telnet", 53: "DNS", 80: "HTTP", 139: "NetBIOS", 443: "HTTPS",
    445: "SMB", 515: "LPD printer", 631: "IPP printer", 9100: "Raw printer",
    554: "RTSP media", 8008: "Cast", 8009: "Cast", 8080: "HTTP-alt", 8443: "HTTPS-alt",
    62078: "Apple service",
}

# Small offline OUI hints only. Unknown prefixes remain Unknown; no external lookup is made.
OUI_HINTS = {
    "3C:5A:B4": "Google", "F4:F5:D8": "Apple", "A8:5C:2C": "Apple",
    "FC:FB:FB": "Apple", "00:1A:11": "Google", "DC:A6:32": "Raspberry Pi",
    "B4:FB:E4": "Samsung", "8C:77:12": "Samsung", "00:1E:C2": "Samsung",
    "00:17:88": "Philips", "00:1B:A9": "HP", "3C:D9:2B": "HP",
    "00:1E:0B": "Canon", "00:26:AB": "Brother", "00:80:77": "Brother",
    "00:1B:2F": "Cisco", "00:1D:7E": "Cisco", "00:0C:29": "VMware",
}

def _interfaces() -> list[dict[str, str]]:
    found=[]
    for name, addrs in psutil.net_if_addrs().items():
        for a in addrs:
            if a.family != socket.AF_INET or not a.address or not a.netmask: continue
            try:
                ip=ipaddress.ip_address(a.address)
                if ip.is_loopback or ip.is_link_local: continue
                net=ipaddress.ip_network(f"{a.address}/{a.netmask}", strict=False)
                if net.version == 4 and net.num_addresses <= 1024:
                    found.append({"interface":name,"ip":a.address,"subnet":str(net)})
            except ValueError: pass
    return found

def _hidden_subprocess_kwargs() -> dict[str, Any]:
    """Prevent Windows console windows from flashing for every discovery probe."""
    if platform.system() != "Windows":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = subprocess.SW_HIDE
    return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000), "startupinfo": startupinfo}

def _arp_entries() -> dict[str, dict[str,str]]:
    cmd=["arp","-a"]
    try: out=subprocess.run(cmd,capture_output=True,text=True,timeout=5, **_hidden_subprocess_kwargs()).stdout
    except (OSError,subprocess.TimeoutExpired): return {}
    result={}
    for line in out.splitlines():
        m=re.match(r"\s*(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F:-]{17})\s+(\w+)",line)
        if m:
            mac=m.group(2).replace('-',':').upper()
            result[m.group(1)]={"mac":mac,"arp_type":m.group(3)}
    return result

def _ping(ip:str)->bool:
    cmd=["ping","-n","1","-w","500",ip] if platform.system()=="Windows" else ["ping","-c","1","-W","1",ip]
    try:return subprocess.run(cmd,capture_output=True,timeout=2, **_hidden_subprocess_kwargs()).returncode==0
    except (OSError,subprocess.TimeoutExpired):return False

def _tcp_probe(ip:str)->list[str]:
    opened=[]
    for port,label in TCP_PORTS.items():
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as s:
                s.settimeout(.16)
                if s.connect_ex((ip,port))==0: opened.append(label)
        except OSError: pass
    return opened

def _multicast_probe(group:str, port:int, payload:bytes, timeout:float=1.2)->list[dict[str,Any]]:
    replies=[]
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM,socket.IPPROTO_UDP) as s:
            s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            s.settimeout(.2)
            s.bind(("",port))
            s.setsockopt(socket.IPPROTO_IP,socket.IP_ADD_MEMBERSHIP,socket.inet_aton(group)+socket.inet_aton("0.0.0.0"))
            s.sendto(payload,(group,port))
            end=time.monotonic()+timeout
            while time.monotonic()<end:
                try:data,addr=s.recvfrom(8192)
                except socket.timeout:continue
                text=data.decode("utf-8","ignore")
                replies.append({"ip":addr[0],"response":text[:1500]})
    except OSError: pass
    return replies

def _service_discovery()->tuple[list[dict],list[dict],list[dict]]:
    ssdp=b"M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 1\r\nST: ssdp:all\r\n\r\n"
    mdns=b"\x00\x00\x00\x00\x00\x01\x00\x00\x00\x00\x00\x00\x09_services\x07_dns-sd\x04_udp\x05local\x00\x00\x0c\x00\x01"
    wsd=(b'<?xml version="1.0"?><e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope" xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing" xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery"><e:Header><w:MessageID>uuid:infrasight-discovery</w:MessageID><w:To>urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To><w:Action>http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action></e:Header><e:Body><d:Probe/></e:Body></e:Envelope>')
    with ThreadPoolExecutor(max_workers=3) as ex:
        a=ex.submit(_multicast_probe,"239.255.255.250",1900,ssdp,1.5)
        b=ex.submit(_multicast_probe,"224.0.0.251",5353,mdns,1.0)
        c=ex.submit(_multicast_probe,"239.255.255.250",3702,wsd,1.5)
        return a.result(),b.result(),c.result()

def _classify(ports:list[str], services:list[str], vendor:str)->tuple[str,str]:
    low=" ".join(ports+services).lower()
    if any(x in low for x in ("printer","ipp","lpd","raw printer")): return "Printer","high"
    if any(x in low for x in ("ssdp","upnp","mediarenderer","dial","cast","rtsp")): return "Smart TV / Media","medium"
    if "ws-discovery" in low or "smb" in low or "netbios" in low: return "Computer / Network Device","medium"
    if vendor in ("Apple","Samsung","Google"): return "Mobile / Consumer Device","low"
    if any(x in low for x in ("ssh","https","http")): return "Network / IoT Device","low"
    return "Unknown","low"

def run_discovery()->dict[str,Any]:
    started=datetime.now(timezone.utc).isoformat()
    interfaces=_interfaces()
    if not interfaces:
        return {"status":"error","message":"No eligible active IPv4 subnet found. Check that the computer is connected to the target LAN."}
    networks=[]
    for item in interfaces:
        net=ipaddress.ip_network(item["subnet"])
        if net not in networks: networks.append(net)
    if any(n.num_addresses>1024 for n in networks):
        networks=[n for n in networks if n.num_addresses<=1024]
    hosts=[]
    for net in networks:
        hosts.extend(str(h) for h in net.hosts())
    hosts=list(dict.fromkeys(hosts))
    if len(hosts)>1022:
        return {"status":"blocked","message":"Discovery is limited to a maximum of 1,022 addresses per scan. Use a dedicated authorised subnet/VLAN scope."}
    arp=_arp_entries()
    host_set=set(hosts)
    arp={ip:row for ip,row in arp.items() if ip in host_set}
    alive=set(arp.keys())
    with ThreadPoolExecutor(max_workers=16) as pool:
        jobs={pool.submit(_ping,ip):ip for ip in hosts if ip not in alive}
        for f in as_completed(jobs):
            try:
                if f.result(): alive.add(jobs[f])
            except Exception: pass
    ssdp,mdns,wsd=_service_discovery()
    service_map:dict[str,set[str]]={}
    response_map:dict[str,list[str]]={}
    for rows, label in ((ssdp,"SSDP/UPnP"),(mdns,"mDNS"),(wsd,"WS-Discovery")):
        for row in rows:
            ip=row["ip"]
            if ip not in host_set: continue
            alive.add(ip); service_map.setdefault(ip,set()).add(label)
            response_map.setdefault(ip,[]).append(row["response"])
    # Probe common service ports only on addresses already observed via ARP, ICMP or multicast.
    devices=[]
    with ThreadPoolExecutor(max_workers=12) as pool:
        jobs={pool.submit(_tcp_probe,ip):ip for ip in alive}
        for f in as_completed(jobs):
            ip=jobs[f]
            try: ports=f.result()
            except Exception: ports=[]
            entry=arp.get(ip,{})
            mac=entry.get("mac")
            vendor=OUI_HINTS.get(mac[:8],"Unknown") if mac else "Unknown"
            services=sorted(service_map.get(ip,set()))
            # Add service-specific hints from protocol responses without retaining full payloads.
            text=" ".join(response_map.get(ip,[])).lower()
            if "printer" in text or "print" in text: services.append("Printer service")
            if "mediarenderer" in text or "dial" in text: services.append("Media renderer")
            if "ws-discovery" in services: services.append("WS-Discovery")
            category,confidence=_classify(ports,services,vendor)
            try: hostname=socket.gethostbyaddr(ip)[0]
            except (OSError,socket.herror): hostname=None
            devices.append({"ip":ip,"hostname":hostname,"mac":mac,"manufacturer":vendor,"category":category,
                "confidence":confidence,"status":"reachable" if ip not in arp else "seen_on_lan",
                "discovery_methods":sorted(set((["ARP"] if mac else []) + (["ICMP"] if ip not in arp else []) + services)),
                "services":sorted(set(services+ports)),"last_seen":datetime.now(timezone.utc).isoformat(),
                "agent_managed":False,"note":"Agentless network observation; hardware telemetry requires an endpoint agent or supported management protocol."})
    devices=[enrich_device(d, response_map.get(d["ip"], [])) for d in devices]
    devices.sort(key=lambda d:tuple(int(x) for x in d["ip"].split(".")))
    return {"status":"completed","started_at":started,"completed_at":datetime.now(timezone.utc).isoformat(),
        "interfaces":interfaces,"subnets":[str(n) for n in networks],"hosts_considered":len(hosts),
        "device_count":len(devices),"devices":devices,
        "methods":["ARP cache","ICMP echo","TCP service fingerprint","SSDP/UPnP","mDNS","WS-Discovery","HTTP banner enrichment","optional Net-SNMP system MIB"],
        "limitations":["Wi-Fi client isolation, VLAN boundaries and host firewalls can hide devices.",
        "Phones and TVs may suppress discovery responses; absence from results does not prove disconnection.",
        "MAC vendor hints use a small offline prefix list and may be Unknown or inaccurate.",
        "Monitors connected only by HDMI/DisplayPort are not network devices.",
        "This scan does not retrieve CPU, RAM or disk telemetry. SNMP support is a later, opt-in phase."]}
