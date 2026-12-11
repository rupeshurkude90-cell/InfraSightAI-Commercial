import platform, socket, uuid, shutil, subprocess, re, ipaddress
from datetime import datetime, timezone
from concurrent.futures import ThreadPoolExecutor, as_completed
import psutil

def _primary_ip():
    s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try: s.connect(("192.0.2.1",80)); return s.getsockname()[0]
    except OSError: return "127.0.0.1"
    finally: s.close()
def _mac_address():
    n=uuid.getnode(); return ":".join(f"{(n >> shift) & 255:02x}" for shift in range(40,-1,-8))
def _primary_interface():
    ip=_primary_ip()
    for name,addrs in psutil.net_if_addrs().items():
        for a in addrs:
            if a.family==socket.AF_INET and a.address==ip:return name,a.netmask
    return None,None
def _cpu_name():
    if platform.system()=="Windows":
        try:
            import winreg
            k=winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return winreg.QueryValueEx(k,"ProcessorNameString")[0].strip()
        except Exception:pass
    return platform.processor() or "Unknown"
def get_inventory():
    vm=psutil.virtual_memory();disks=[]
    for p in psutil.disk_partitions(all=False):
        try:
            u=psutil.disk_usage(p.mountpoint);disks.append({"device":p.device,"mountpoint":p.mountpoint,"filesystem":p.fstype,"total_gb":round(u.total/1024**3,2),"used_gb":round(u.used/1024**3,2),"free_gb":round(u.free/1024**3,2),"used_percent":u.percent})
        except (PermissionError,OSError):pass
    interfaces=[]
    for name,addrs in psutil.net_if_addrs().items():
        for a in addrs:
            if a.family==socket.AF_INET:interfaces.append({"name":name,"ipv4":a.address,"netmask":a.netmask})
    return {"collected_at":datetime.now(timezone.utc).isoformat(),"hostname":socket.gethostname(),"os":platform.platform(),"os_name":platform.system(),"os_release":platform.release(),"architecture":platform.machine(),"cpu":{"model":_cpu_name(),"physical_cores":psutil.cpu_count(logical=False),"logical_cores":psutil.cpu_count(logical=True),"utilisation_percent":psutil.cpu_percent(interval=.5)},"memory":{"total_gb":round(vm.total/1024**3,2),"available_gb":round(vm.available/1024**3,2),"used_percent":vm.percent},"disks":disks,"network":{"primary_ip":_primary_ip(),"mac_address":_mac_address(),"interfaces":interfaces}}
def get_live_metrics():
    vm=psutil.virtual_memory();net=psutil.net_io_counters();disk=shutil.disk_usage("/")
    return {"timestamp":datetime.now(timezone.utc).isoformat(),"cpu_percent":psutil.cpu_percent(interval=.5),"memory_percent":vm.percent,"memory_available_gb":round(vm.available/1024**3,2),"system_disk_used_percent":round(disk.used/disk.total*100,2) if disk.total else None,"network_bytes_sent":net.bytes_sent,"network_bytes_received":net.bytes_recv,"network_packets_sent":net.packets_sent,"network_packets_received":net.packets_recv}
def _hidden_subprocess_kwargs():
    if platform.system() != "Windows": return {}
    startupinfo=subprocess.STARTUPINFO();startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW;startupinfo.wShowWindow=subprocess.SW_HIDE
    return {"creationflags":getattr(subprocess,"CREATE_NO_WINDOW",0x08000000),"startupinfo":startupinfo}
def _arp_table():
    if platform.system()!="Windows":return []
    try:out=subprocess.run(["arp","-a"],capture_output=True,text=True,timeout=5,**_hidden_subprocess_kwargs()).stdout
    except (OSError,subprocess.TimeoutExpired):return []
    pat=re.compile(r"^\s*(\d{1,3}(?:\.\d{1,3}){3})\s+([0-9a-fA-F-]{17})\s+(\w+)");rows=[]
    for line in out.splitlines():
        m=pat.match(line)
        if m:rows.append({"ip":m.group(1),"mac":m.group(2).replace("-",":").lower(),"type":m.group(3)})
    return rows
def discover_known_devices():return {"method":"local ARP cache","local_ip":_primary_ip(),"devices":_arp_table(),"note":"Only recently contacted devices may appear; this is not a complete inventory."}
def _ping(ip):
    cmd=["ping","-n","1","-w","700",str(ip)] if platform.system()=="Windows" else ["ping","-c","1","-W","1",str(ip)]
    try:return subprocess.run(cmd,capture_output=True,text=True,timeout=2.5,**_hidden_subprocess_kwargs()).returncode==0
    except (OSError,subprocess.TimeoutExpired):return False
def scan_local_subnet():
    local=_primary_ip();iface,mask=_primary_interface()
    if not mask or local.startswith("127."):return {"status":"error","message":"Could not determine active IPv4 interface/subnet mask."}
    try:net=ipaddress.ip_network(f"{local}/{mask}",strict=False)
    except ValueError as e:return {"status":"error","message":str(e)}
    if net.prefixlen<22:return {"status":"blocked","detected_subnet":str(net),"message":"Subnet is larger than /22. Scan limited to /22 or smaller."}
    hosts=[str(h) for h in net.hosts() if str(h)!=local];alive=[]
    with ThreadPoolExecutor(max_workers=12) as pool:
        jobs={pool.submit(_ping,ip):ip for ip in hosts}
        for f in as_completed(jobs):
            try:
                if f.result():alive.append(jobs[f])
            except Exception:pass
    arp={x["ip"]:x for x in _arp_table()};devices=[]
    for ip in sorted(alive,key=lambda x:tuple(map(int,x.split(".")))):
        try:host=socket.gethostbyaddr(ip)[0]
        except (socket.herror,socket.gaierror,OSError):host=None
        devices.append({"ip":ip,"hostname":host,"mac":arp.get(ip,{}).get("mac"),"status":"reachable","note":"Detailed hardware data requires an authorised endpoint agent or approved management protocol."})
    return {"status":"completed","method":"ICMP ping + ARP cache + reverse DNS","interface":iface,"local_ip":local,"subnet":str(net),"hosts_checked":len(hosts),"responding_hosts":len(devices),"devices":devices,"limitations":["Firewalls may block ping.","MAC addresses are generally visible only on the same Layer-2 segment.","This scan does not retrieve remote CPU, RAM or disk details.","Only scan networks you own or are authorised to administer."]}
