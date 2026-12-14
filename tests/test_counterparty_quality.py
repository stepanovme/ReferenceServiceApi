import unittest
from datetime import datetime

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.counterparty_check import CounterpartyCheckDB
from app.models.reference import CounterpartyDB, DetailsIPDB, DetailsLLCDB, DetailsPhysDB
from app.services.reference_service import ReferenceService


class CounterpartyQualityTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        for model in (CounterpartyDB, DetailsIPDB, DetailsLLCDB, DetailsPhysDB, CounterpartyCheckDB):
            model.__table__.create(self.engine)
        self.db = Session(self.engine)
        self.db.add_all([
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


if __name__ == "__main__":
    unittest.main()
