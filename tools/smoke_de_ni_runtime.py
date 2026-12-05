#!/usr/bin/env python3
"""Read the actual built map through the unchanged Lastbook runtime functions."""
import json
import math
import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path


def main():
    root=Path(sys.argv[1]).resolve()
    lib=root/'library-data'
    lib.mkdir(exist_ok=True)
    (lib/'catalog.json').write_text('[]\n',encoding='utf-8')
    os.environ['LASTBOOK_DATA']=str(root)
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    import server
    from engine import address_search
    geo=root/'derived'/'geo'
    assert server.HERE.resolve()==root, 'Wrong runtime data directory'
    checked={}
    for city,lon,lat in [('Hannover',9.7386,52.3759),('Göttingen',9.9356,51.5345)]:
        z=16
        x=int((lon+180)/360*(2**z))
        y=int((1-math.asinh(math.tan(math.radians(lat)))/math.pi)/2*(2**z))
        tile=json.loads(server.map_tile(z,x,y))
        assert tile.get('layers',{}).get('road'), f'No road tile in {city}'
        results=server.places(city,near=(lat,lon))
        assert any(r['name'].casefold()==city.casefold() for r in results), f'No place result for {city}'
        checked[city]={'tile_roads':len(tile['layers']['road']),'place_search':True}
    dbpath=geo/'addresses'/'DE-NI.sqlite'
    if dbpath.exists():
        with closing(sqlite3.connect(dbpath)) as db:
            for city in checked:
                row=db.execute("SELECT num,street,city,lat,lon FROM addr WHERE city=? AND street NOT GLOB '*[0-9]*' ORDER BY norm,num LIMIT 1",(city,)).fetchone()
                assert row, f'No address fixture in {city}'
                num,street,town,lat,lon=row
                hits=address_search.find_addresses(f'{street} {num}, {town}',geo,near=(lat,lon))
                assert any(abs(h['lat']-lat)<1e-6 and abs(h['lon']-lon)<1e-6 for h in hits), f'Address search failed in {city}'
                checked[city]['real_address_search']=True
    # No actual house address is printed in the verification report.
    print(json.dumps(checked,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
