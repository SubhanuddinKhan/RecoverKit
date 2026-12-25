"""Read USB events from the Windows DriverFrameworks-UserMode log (saved as XML)."""
import re, xml.etree.ElementTree as ET

MEANING = {"2003": "device connected", "2100": "power / removal activity",
           "2102": "power / removal activity"}

def read(path):
    root = ET.parse(path).getroot()
    rows = []
    for ev in root.iter():
        if not ev.tag.endswith("}Event") and ev.tag != "Event": continue
        eid, when = "", ""
        for x in ev.iter():
            tag = x.tag.split("}")[-1]
            if tag == "EventID": eid = (x.text or "").strip()
            if tag == "TimeCreated": when = x.get("SystemTime", "")
        text = " ".join((x.text or "") + " " + " ".join(x.attrib.values()) for x in ev.iter())
        m = re.search(r"VEN_([^&#]*)&PROD_([^&#]*)[^#]*#([^&#]+)", text, re.I)
        if eid in MEANING and m:
            rows.append(dict(time=when[:19].replace("T", " ") + " UTC", event=eid,
                             vendor=m[1], product=m[2], serial=m[3], meaning=MEANING[eid]))
    return sorted(rows, key=lambda r: r["time"])
