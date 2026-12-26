"""Pure helpers, no camera credentials or machine-specific assumptions."""
import math
from urllib.parse import urlsplit

def origin(url):
    p = urlsplit(url)
    if p.scheme != "https" or not p.hostname or p.username or p.password:
        raise ValueError("Use an HTTPS URL without embedded credentials")
    return f"https://{p.hostname.lower()}" + (f":{p.port}" if p.port and p.port != 443 else "")

def regions(value):
    if not isinstance(value, list) or len(value) != 4:
        raise ValueError("Exactly four camera rectangles are required")
    result=[]
    for r in value:
        if not isinstance(r,list) or len(r)!=4 or any(type(v) not in (int,float) or not math.isfinite(v) for v in r):
            raise ValueError("Each rectangle must contain four finite numbers")
        x,y,w,h=r
        if min(x,y)<0 or min(w,h)<.02 or x+w>1.000001 or y+h>1.000001:
            raise ValueError("Rectangle outside the image or too small")
        result.append([x,y,w,h])
    return result

def crop_bounds(r, width, height):
    x,y,w,h=r
    return int(x*width),int(y*height),min(width, math.ceil((x+w)*width)),min(height,math.ceil((y+h)*height))

DEFAULT_REGIONS=[[0,0,.5,.5],[.5,0,.5,.5],[0,.5,.5,.5],[.5,.5,.5,.5]]
CLASSES={0:"person",1:"bicycle",2:"car",3:"motorcycle",5:"bus",7:"truck"}
