"""InfraSight endpoint collector. Can run standalone or in the controller's agent supervisor."""
import os, time, socket, logging, threading
import requests
import psutil
from datetime import datetime, timezone

SERVER_URL=os.environ.get("INFRASIGHT_SERVER_URL","http://127.0.0.1:8000").rstrip("/")
TOKEN=os.environ.get("INFRASIGHT_AGENT_TOKEN","")
INTERVAL=int(os.environ.get("INFRASIGHT_INTERVAL_SECONDS","60"))
AGENT_ID=os.environ.get("INFRASIGHT_AGENT_ID",socket.gethostname().lower())
log=logging.getLogger("infrasight.endpoint_agent")

def platform_cpu_name():
    import platform
    if platform.system()=="Windows":
        try:
            import winreg
            k=winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return winreg.QueryValueEx(k,"ProcessorNameString")[0].strip()
        except Exception: pass
    return platform.processor() or "Unknown"

def inventory():
    import platform
    vm=psutil.virtual_memory();disks=[];interfaces=[]
    for p in psutil.disk_partitions(all=False):
        try:
            u=psutil.disk_usage(p.mountpoint);disks.append({"device":p.device,"mountpoint":p.mountpoint,"filesystem":p.fstype,"total_gb":round(u.total/1024**3,2),"used_gb":round(u.used/1024**3,2),"free_gb":round(u.free/1024**3,2),"used_percent":u.percent})
        except (PermissionError,OSError): pass
    for name,addrs in psutil.net_if_addrs().items():
        for a in addrs:
            if a.family==socket.AF_INET: interfaces.append({"name":name,"ipv4":a.address,"netmask":a.netmask})
    return {"collected_at":datetime.now(timezone.utc).isoformat(),"hostname":socket.gethostname(),"os":platform.platform(),"os_name":platform.system(),"os_release":platform.release(),"architecture":platform.machine(),"cpu":{"model":platform_cpu_name(),"physical_cores":psutil.cpu_count(logical=False),"logical_cores":psutil.cpu_count(logical=True)},"memory":{"total_gb":round(vm.total/1024**3,2),"available_gb":round(vm.available/1024**3,2),"used_percent":vm.percent},"disks":disks,"network":{"interfaces":interfaces}}

def metrics():
    vm=psutil.virtual_memory();net=psutil.net_io_counters()
    return {"timestamp":datetime.now(timezone.utc).isoformat(),"cpu_percent":psutil.cpu_percent(interval=1),"memory_percent":vm.percent,"memory_available_gb":round(vm.available/1024**3,2),"network_bytes_sent":net.bytes_sent,"network_bytes_received":net.bytes_recv,"network_packets_sent":net.packets_sent,"network_packets_received":net.packets_recv}

def main(stop_event: threading.Event | None = None):
    token=os.environ.get("INFRASIGHT_AGENT_TOKEN",TOKEN)
    server=os.environ.get("INFRASIGHT_SERVER_URL",SERVER_URL).rstrip("/")
    if not token:
        log.error("Endpoint agent disabled: INFRASIGHT_AGENT_TOKEN is not configured.")
        return
    url=server+"/api/agents/ingest"
    log.info("Endpoint agent started for %s; reporting to local controller.",AGENT_ID)
    session=requests.Session()
    stop_event=stop_event or threading.Event()
    while not stop_event.is_set():
        try:
            payload={"agent_id":AGENT_ID,"inventory":inventory(),"metrics":metrics()}
            response=session.post(url,json=payload,headers={"X-Agent-Token":token},timeout=15)
            response.raise_for_status()
            log.info("Endpoint report accepted for %s.",AGENT_ID)
        except requests.RequestException as exc:
            log.warning("Endpoint report failed; will retry: %s",exc)
        except Exception:
            log.exception("Unexpected endpoint agent error")
        stop_event.wait(max(15,INTERVAL))
    session.close()
    log.info("Endpoint agent stopped.")

if __name__=="__main__":
    logging.basicConfig(level=logging.INFO,format="%(asctime)s %(levelname)s %(message)s")
    main()
