#!/usr/bin/env python3
"""Fetch public official reference archives for the fork's verification run only."""
import argparse
import csv
import hashlib
import io
import json
import re
import shutil
import unicodedata
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

STAC = 'https://alkis.stac.lgln.niedersachsen.de/collections/alkis-strassennamen/items'
ARCGIS = 'https://www.arcgis.com/sharing/rest/'


def get(url):
    if urllib.parse.urlsplit(url).scheme != 'https':
        raise ValueError('Expected HTTPS reference URL')
    response = urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Lastbook-DE-NI-verification/1.0'}),timeout=120)
    if urllib.parse.urlsplit(response.geturl()).scheme != 'https':
        response.close()
        raise ValueError('Non-HTTPS redirect')
    return response


def json_get(url):
    with get(url) as r:
        return json.load(r)


def download(url, path):
    with get(url) as response, path.open('wb') as out:
        shutil.copyfileobj(response, out, 1 << 20)
        final = response.geturl()
    with path.open('rb') as data:
        checksum = hashlib.file_digest(data,'sha256').hexdigest()
    return {'url': final, 'bytes': path.stat().st_size, 'sha256': checksum}


def read_csv_asset(path):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            csvs = [n for n in z.namelist() if n.lower().endswith('.csv')]
            if len(csvs) != 1:
                raise ValueError('Expected one street CSV, got ' + repr(csvs))
            raw = z.read(csvs[0])
    else:
        raw = path.read_bytes()
    for encoding in ('utf-8-sig','cp1252'):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            pass
    else:
        raise ValueError('Unknown official CSV encoding')
    dialect = csv.Sniffer().sniff(text[:16384], delimiters=';,\t')
    reader = csv.DictReader(io.StringIO(text),dialect=dialect)
    rows = list(reader)
    if not rows or not reader.fieldnames:
        raise ValueError('Empty official street CSV')
    return reader.fieldnames, rows, encoding, dialect.delimiter


def field_key(value):
    value = unicodedata.normalize('NFKC',value).casefold().replace('ä','ae').replace('ö','oe').replace('ü','ue')
    return re.sub(r'[^a-z0-9]','',value)


def prepare_streets(folder):
    document = json_get(STAC)
    features = document.get('features', [])
    if not features or any(link.get('rel')=='next' for link in document.get('links',[])):
        raise ValueError('Unexpected paginated or empty STAC street collection; inspect before choosing an asset')
    assets = []
    for item in features:
        for name, asset in item.get('assets',{}).items():
            href = asset.get('href','')
            if urllib.parse.urlsplit(href).path.lower().endswith(('.csv','.zip')):
                assets.append((item.get('id'), name, href))
    print('Official street STAC assets:', assets)
    if len(assets) != 1:
        raise ValueError('Expected one official statewide CSV/ZIP asset')
    item, asset, url = assets[0]
    meta = download(url,folder/'official-streets.raw')
    meta.update({'stac_item':item, 'asset':asset, 'licence':'CC BY 4.0','attribution':'LGLN (2026)'})
    (folder/'street-source.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding='utf-8')
    fields, rows, encoding, delimiter = read_csv_asset(folder/'official-streets.raw')
    print('Official CSV header:', fields, 'encoding:',encoding,'delimiter:',repr(delimiter))
    names = {field_key(k):k for k in fields}
    street_candidates = [names[k] for k in ('strassenname','strassenbezeichnung','strasse','name') if k in names]
    if len(street_candidates)!=1:
        raise ValueError('Street name column not unambiguous: ' + repr(street_candidates))
    street = street_candidates[0]
    # Recognize the full municipality code by its schema and values, not by arbitrary numeric columns.
    ags_candidates = [names[k] for k in ('ags','amtlichergemeindeschluessel','gemeindeschluessel','gemeindekennziffer','gemeindekennzeichen') if k in names]
    full = [k for k in ags_candidates if all(re.fullmatch(r'03\d{6}',(r[k] or '').strip()) for r in rows)]
    if len(full)!=1:
        raise ValueError('Official AGS field is absent or not a full eight-digit code; inspect header before comparing')
    with (folder/'official-streets.csv').open('w',encoding='utf-8',newline='') as out:
        writer=csv.writer(out,delimiter=';')
        writer.writerow(['AGS','street'])
        writer.writerows((r[full[0]].strip(),r[street].strip()) for r in rows)
    print('Prepared official street records:',len(rows))


def prepare_geonam(folder):
    # The official LGLN product page links to this ArcGIS Hub document by title.
    query = urllib.parse.urlencode({'q':'title:"Ortsverzeichnis Niedersachsen"','f':'json','num':100})
    result = json_get(ARCGIS+'search?'+query)
    matches = [r for r in result.get('results',[]) if r.get('title','').strip().casefold()=='ortsverzeichnis niedersachsen'
               and 'lgln' in r.get('owner','').casefold()]
    print('Official GeoNam candidates:',[(r['id'],r.get('title'),r.get('owner'),r.get('type')) for r in matches])
    if len(matches)!=1:
        raise ValueError('Cannot identify the official LGLN GeoNam item unambiguously')
    item=matches[0]
    meta=download(ARCGIS+'content/items/'+item['id']+'/data',folder/'Ortsverzeichnis.zip')
    with zipfile.ZipFile(folder/'Ortsverzeichnis.zip') as archive:
        if archive.namelist().count('GeoNam.txt')!=1 or archive.testzip() is not None:
            raise ValueError('Unexpected GeoNam archive')
    meta.update({'item':item['id'],'owner':item['owner'],'licence':'CC BY 4.0','attribution':'LGLN (2026)'})
    (folder/'geonam-source.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False),encoding='utf-8')
    print('GeoNam source verified:',meta)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind',choices=('streets','geonam'))
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    args.folder.mkdir(parents=True,exist_ok=True)
    {'streets':prepare_streets,'geonam':prepare_geonam}[args.kind](args.folder)


if __name__=='__main__':
    main()
