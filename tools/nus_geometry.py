"""Audit Campus Map route lines separately from uNivUS parent and call positions.

Never execute source scripts or write downloaded HTML. Default output contains
only aggregate checks. Creating a local candidate is not release authorisation.
"""
import argparse
import hashlib
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import re
import urllib.request
from tools.import_nus import canonical, require
from tools.nus import NUS

SOURCE = 'https://map.nus.edu.sg/main/mobile/shuttle_routes'
# Local tangent plane at 1.3 degrees north. Millimetre storage avoids drift
# when subtracting adjacent chainages, not a claim of survey precision.
NORTH = 6371000 * math.pi / 180
EAST = NORTH * math.cos(math.radians(1.3))
MAX_OFFSET = 50
MAX_END = 200
MAX_EDGE = 200


class Lines(HTMLParser):
    def __init__(self):
        super().__init__()
        self.routes = {}

    def handle_starttag(self, tag, attributes):
        attrs = dict(attributes)
        action = attrs.get('onclick') or ''
        if tag != 'input' or 'shuttle_bus_line(' not in action:
            return
        match = re.fullmatch(r'shuttle_bus_line\(this, "([A-Z0-9]+)", "#[0-9a-fA-F]{6}", "([0-9., ]+)", [0-9]+\)',action)
        require(match and match[1] == attrs.get('name') == attrs.get('value'), 'invalid line declaration')
        name = match[1]
        require(name not in self.routes, 'duplicate line')
        tokens = match[2].split(',')
        require(4 <= len(tokens) <= 8000 and len(tokens)%2 == 0, 'invalid line dimension')
        coords = list(map(float,tokens))
        # Provider lon,lat; published projection lat,lon in E7 integers.
        points = [(round(y*1e7),round(x*1e7)) for x,y in zip(coords[::2],coords[1::2])]
        require(all(1.2e7 < y < 1.4e7 and 103.6e7 < x < 103.9e7 for y,x in points), 'out of bounds')
        self.routes[name] = points


def xy(point):
    lat,lon = point
    return ((lon/1e7 - 103.8)*EAST, (lat/1e7 - 1.3)*NORTH)


def cumulative(path):
    lengths = [0.0]
    for a,b in zip(path,path[1:]):
        length = math.dist(a,b)
        require(0 < length <= MAX_EDGE, 'zero or discontinuous edge')
        lengths.append(lengths[-1]+length)
    return lengths


def projections(path,lengths,point):
    # Project onto edges rather than vertices: COM3 lies in a long edge.
    for i,((ax,ay),(bx,by)) in enumerate(zip(path,path[1:])):
        dx,dy = bx-ax,by-ay
        t = min(1,max(0,((point[0]-ax)*dx+(point[1]-ay)*dy)/(dx*dx+dy*dy)))
        offset = math.dist(point,(ax+t*dx,ay+t*dy))
        if offset <= MAX_OFFSET:
            yield lengths[i]+t*(lengths[i+1]-lengths[i]),offset


def ordered(path,calls):
    lengths = cumulative(path)
    states = [(0, [])]
    for i,call in enumerate(calls):
        point = ((call['lon']-103.8)*EAST,(call['lat']-1.3)*NORTH)
        new = []
        for along,offset in projections(path,lengths,point):
            if i==0 and along>MAX_END or i==len(calls)-1 and lengths[-1]-along>MAX_END:
                continue
            prior = min((s for s in states if not s[1] or along-s[1][-1][0]>=10),default=None)
            if prior:
                new.append((prior[0]+offset**2,prior[1]+[(along,offset)]))
        states = new
    return min(states,default=None)


def align(points,calls):
    path = list(map(xy,points))
    forward,backward = ordered(path,calls),ordered(path[::-1],calls)
    require(forward or backward, 'no ordered match within 50 m')
    if forward and backward:
        # A retraced road can support both orders. Reject ties rather than
        # assert direction based only on source vertex order.
        require(max(forward[0],backward[0])>1.25*min(forward[0],backward[0]),'direction ambiguous')
    reverse = not forward or (backward is not None and backward[0]<forward[0])
    cost,rows = backward if reverse else forward
    oriented = path[::-1] if reverse else path
    lengths = cumulative(oriented)
    # The same stand can be passed twice. A good route-order match does not
    # prove the berth occurrence. Flag plausible alternate passes for review.
    review = []
    for i,(along,offset) in enumerate(rows):
        call = calls[i]
        point = ((call['lon']-103.8)*EAST,(call['lat']-1.3)*NORTH)
        lo = rows[i-1][0]+10 if i else 0
        hi = rows[i+1][0]-10 if i+1<len(rows) else lengths[-1]
        if any(lo<=x<=hi and abs(x-along)>75 and d<=offset+15
               for x,d in projections(oriented,lengths,point)):
            review.append(call['code'])
    return dict(review=review,pointsE7=points[::-1] if reverse else points, reversed=reverse,
                codes=[c['code'] for c in calls], chainMM=[round(m*1000) for m,_ in rows],
                offsetMM=[round(d*1000) for _,d in rows], lengthMM=round(cumulative(path)[-1]*1000),
                alternateRMS=None if not (forward and backward) else round(math.sqrt(max(forward[0],backward[0])/len(rows)),2),
                rms=round(math.sqrt(cost/len(rows)),2))


def audit(page,network):
    parser = Lines()
    parser.feed(page)
    parser.close()
    routes = {r['service']:r['calls'] for r in network['routes']}
    require(set(parser.routes)==set(routes) and len(network['routes'])==len(routes),'service set changed')
    result = {}
    for name,calls in routes.items():
        try:
            result[name]=align(parser.routes[name],calls)
        except ValueError as e:
            raise ValueError(f'{name}: {e}') from e
    return dict(schema=1,source=SOURCE,networkSHA256=hashlib.sha256(canonical(network)).hexdigest(),
                sourceSHA256=hashlib.sha256(canonical(parser.routes)).hexdigest(),routes=result)


def verify(pack,network):
    require(pack['schema']==1 and pack['source']==SOURCE and
            pack['networkSHA256']==hashlib.sha256(canonical(network)).hexdigest(),'stale geometry')
    patterns={r['service']:r['calls'] for r in network['routes']}
    require(set(pack['routes'])==set(patterns),'route mismatch')
    source={}
    for name,route in pack['routes'].items():
        points=route['pointsE7']
        require(2<=len(points)<=4000 and all(len(p)==2 and all(type(x) is int for x in p)
                and 1.2e7<p[0]<1.4e7 and 103.6e7<p[1]<103.9e7 for p in points),'invalid shape')
        source[name]=points[::-1] if route['reversed'] else points
        require(canonical(route)==canonical(align(source[name],patterns[name])),'geometry evidence mismatch')
    require(hashlib.sha256(canonical(source)).hexdigest()==pack['sourceSHA256'],'source mismatch')


def report(pack):
    print('network',pack['networkSHA256'],'geometry',pack['sourceSHA256'])
    for name,r in pack['routes'].items():
        print(name, 'reverse' if r['reversed'] else 'forward',len(r['pointsE7']),'points',
              r['lengthMM']/1000,'m',len(r['codes']),'calls',max(r['offsetMM'])/1000,'m max offset',
              r['rms'],'m RMS; other direction',r['alternateRMS'],'review',r['review'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--page',type=Path)
    source.add_argument('--live',action='store_true')
    parser.add_argument('--candidate',type=Path,help='New private local file only; not a release')
    args=parser.parse_args()
    if args.live:
        with urllib.request.urlopen(SOURCE,timeout=20) as response:
            require(response.url==SOURCE,'unexpected source redirect')
            raw=response.read(1000001)
    else:
        raw=args.page.read_bytes()
    require(len(raw)<=1000000,'page exceeds limit')
    network=json.loads((NUS/'network.json').read_bytes())
    pack=audit(raw.decode('utf8'),network)
    verify(pack,network)
    report(pack)
    if args.candidate:
        with args.candidate.open('xb') as output:
            output.write(canonical(pack))
