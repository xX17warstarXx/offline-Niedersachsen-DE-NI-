"""Offline address/GeoNam enrichment regressions."""
import csv
import io
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from contextlib import closing
from tools import de_ni_enrich as e


class EnrichmentTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_house_number_normalization(self):
        self.assertEqual(e.number('0012 a'), '12A')
        self.assertEqual(e.number('12-14'), '')
        self.assertEqual(e.norm('Müllerstraße'), 'muellerstr')
        self.assertEqual(e.norm('Straße des 17. Juni'), 'str des 17 juni')

    def test_address_import_rejects_unknown_numbers_and_does_not_invent_zip(self):
        archive = self.root/'addresses.zip'
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('fixture.csv', 'street,number,city,X,Y\nMüllerstraße,12a,Teststadt,550000,5800000\nMüllerstraße,12a,Teststadt,550000,5800000\nMüllerstraße,12-14,Teststadt,550000,5800000\n')
        output = self.root/'DE-NI.sqlite'
        r = e.build_addresses(archive,output,lambda lon,lat: ('03241','Testkreis'))
        self.assertEqual(r['counts'], {'source_rows':3,'indexed':1,'exact_duplicates':1,'unsupported_or_missing_fields':1})
        with closing(sqlite3.connect(output)) as db:
            self.assertEqual(db.execute('SELECT num,norm,city,state,zip,district FROM addr').fetchone(),('12A','muellerstr','Teststadt','DE-NI','','Testkreis'))
            self.assertEqual(dict(db.execute('SELECT key,value FROM meta'))['norm'],'de-1')
        with self.assertRaises(FileExistsError):
            e.build_addresses(archive,output)

    def test_poi_duplicate_report_does_not_delete(self):
        path = self.root/'places.sqlite'
        with closing(sqlite3.connect(path)) as db:
            db.execute('CREATE TABLE place(name,kind,detail,lat,lon,rank,source)')
            db.executemany('INSERT INTO place VALUES (?,?,?,?,?,?,?)', [
                ('Testklinik','hospital','',52.1,9.1,4,'OpenStreetMap'),
                ('Testklinik','hospital','',52.1,9.1,4,'OpenStreetMap'),
                ('Testklinik','hospital','',51.1,9.1,4,'OpenStreetMap'),
                ('Unnamed parking','parking','',52.1,9.1,5,'OpenStreetMap')])
            db.commit()
        self.assertEqual(e.poi_audit(path)['extra_exact_rows'],1)
        with closing(sqlite3.connect(path)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM place').fetchone()[0],4)


if __name__ == '__main__':
    unittest.main()
