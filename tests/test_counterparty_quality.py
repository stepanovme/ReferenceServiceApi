import unittest
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.database import CounterpartyIdentifierGuard
from app.models.counterparty_check import CounterpartyCheckDB
from app.models.reference import CounterpartyDB, CounterpartyDetailsDraftDB, DetailsIPDB, DetailsLLCDB, DetailsPhysDB
from app.schemas import DetailsLLCCreate, DetailsLLCUpdate
from app.services.reference_service import DuplicateCompanyError, ReferenceService


class CounterpartyQualityTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        for model in (CounterpartyDB, CounterpartyDetailsDraftDB, DetailsIPDB, DetailsLLCDB, DetailsPhysDB, CounterpartyCheckDB, CounterpartyIdentifierGuard):
            model.__table__.create(self.engine)
        self.db = Session(self.engine)
        self.db.add_all([
            CounterpartyIdentifierGuard(id=1),
            CounterpartyDB(id="a", type="LLC", short_name="Ромашка", full_name="ООО Ромашка", is_internal=True, created_at=datetime.now()),
            CounterpartyDB(id="b", type="LLC", short_name="Другой", full_name="ООО Другой", is_internal=False, created_at=datetime.now()),
            CounterpartyDB(id="c", type="LLC", short_name="  ромашка ", full_name="ООО Ромашка", is_internal=False, created_at=datetime.now()),
            CounterpartyDB(id="d", type="IP", short_name="ИП Иванов", full_name="ИП Иванов", is_internal=False, created_at=datetime.now()),
            DetailsLLCDB(id=1, counterparties_id="a", inn="123 456", kpp="1", ogrn="999", legal_address="Адрес", actual_address="", postal_address="", director_person_id="person"),
            DetailsLLCDB(id=2, counterparties_id="b", inn="123456", kpp="2", ogrn="888", legal_address="Адрес", actual_address="", postal_address="", director_person_id="person"),
            DetailsIPDB(id=1, counterparty_id="d", inn="123456", ogrnip="777", person_id="person"),
        ])
        self.db.commit()
        self.service = ReferenceService(self.db)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def test_duplicates_include_records_outside_filter_and_reasons(self):
        result = self.service.list_counterparties("LLC", True)
        self.assertEqual(len(result), 1)
        item = result[0]
        self.assertTrue(item["possible_duplicate"])
        self.assertEqual({d["id"]: d["matched_fields"] for d in item["possible_duplicates"]},
                         {"b": ["inn"], "c": ["name"]})
        self.assertFalse(item["has_missing_data"])
        self.assertEqual(item["missing_fields"], [])

    def test_missing_details_and_different_types(self):
        result = {item["id"]: item for item in self.service.list_counterparties(None, None)}
        self.assertEqual(result["c"]["missing_fields"], ["inn", "kpp", "ogrn", "legal_address", "director_person_id"])
        self.assertTrue(result["c"]["has_missing_data"])
        self.assertFalse(result["d"]["possible_duplicate"])
        self.assertFalse(result["d"]["has_missing_data"])

    def test_search_checks_against_all_records(self):
        result = self.service.search_counterparties("Другой")
        self.assertEqual(result[0]["possible_duplicates"][0]["id"], "a")

    def test_create_rejects_duplicate_pair_but_allows_other_kpp(self):
        data = dict(counterparties_id="c", inn=" 123456 ", kpp="1", ogrn="1",
                    legal_address="Адрес", actual_address="Адрес", postal_address="Адрес",
                    director_person_id="person")
        with self.assertRaises(DuplicateCompanyError):
            self.service.create_details_llc(DetailsLLCCreate(**data))
        data["kpp"] = "3"
        self.service.create_details_llc(DetailsLLCCreate(**data))
        self.assertEqual(self.db.query(DetailsLLCDB).filter_by(counterparties_id="c").one().inn, "123456")

    def test_edit_rejects_duplicate_pair(self):
        with self.assertRaises(DuplicateCompanyError):
            self.service.update_details_llc("b", DetailsLLCUpdate(kpp="1"))
        self.assertEqual(self.db.query(DetailsLLCDB).filter_by(counterparties_id="b").one().kpp, "2")

    def test_simultaneous_creates_with_same_pair(self):
        with tempfile.TemporaryDirectory() as directory:
            engine = create_engine(f"sqlite:///{Path(directory) / 'concurrency.db'}")
            CounterpartyIdentifierGuard.__table__.create(engine)
            CounterpartyDetailsDraftDB.__table__.create(engine)
            DetailsLLCDB.__table__.create(engine)
            with Session(engine) as db:
                db.add(CounterpartyIdentifierGuard(id=1))
                db.commit()
            barrier = threading.Barrier(2)

            def create(counterparty_id):
                with Session(engine) as db:
                    payload = DetailsLLCCreate(counterparties_id=counterparty_id, inn="1234567890", kpp="123456789",
                                               ogrn="1", legal_address="Адрес", actual_address="Адрес",
                                               postal_address="Адрес", director_person_id="person")
                    barrier.wait(timeout=5)
                    try:
                        ReferenceService(db).create_details_llc(payload)
                        return "created"
                    except DuplicateCompanyError:
                        return "duplicate"

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(create, ("a", "b")))
            self.assertCountEqual(results, ["created", "duplicate"])
            with Session(engine) as db:
                self.assertEqual(db.query(DetailsLLCDB).count(), 1)
            engine.dispose()


if __name__ == "__main__":
    unittest.main()
