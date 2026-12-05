#!/usr/bin/env python3
"""Check the real ALKIS-derived address index independently of the OSM map."""
import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import de_ni_enrich as e
from engine import address_search


def main():
    references, geo, report_path = map(Path,sys.argv[1:])
    boundaries=e.Boundaries(references/'vg250.gpkg')
    output=geo/'addresses'/'DE-NI.sqlite'
    report=e.build_addresses(references/'ni_alkis_addresses.csv.zip',output,boundaries.district)
    report['database_sha256']=e.digest(output)
    counts=report['counts']
    if counts['source_rows'] != sum(counts.get(k,0) for k in ('indexed','exact_duplicates','unsupported_or_missing_fields','invalid_or_outside_box')):
        raise ValueError('Unaccounted source addresses')
    report['runtime_search']={}
    with closing(sqlite3.connect(output)) as db:
        for city in ('Hannover','Göttingen'):
            row=db.execute("SELECT num,street,city,lat,lon FROM addr WHERE city=? AND street NOT GLOB '*[0-9]*' ORDER BY norm,num LIMIT 1",(city,)).fetchone()
            if row is None:
                raise ValueError('No valid sample address for '+city)
            num,street,town,lat,lon=row
            results=address_search.find_addresses(f'{street} {num}, {town}',geo,near=(lat,lon))
            if not any(abs(h['lat']-lat)<1e-6 and abs(h['lon']-lon)<1e-6 for h in results):
                raise ValueError('Actual address lookup failed for '+city)
            report['runtime_search'][city]='passed'
    e.write_json(report_path,report)
    print(json.dumps(report,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
