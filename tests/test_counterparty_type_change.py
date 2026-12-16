import unittest
import importlib.util
from datetime import datetime
from pathlib import Path

from pydantic import TypeAdapter, ValidationError
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import CounterpartyIdentifierGuard
from app.database import get_db
from app.middleware.auth_middleware import get_session
from app.models.counterparty_check import CounterpartyCheckDB
from app.models.reference import (CounterpartyDB, CounterpartyDetailsDraftDB, CounterpartyAdditionalDB,
                                  BankAccountDB, PersonDB, EmployeeDB, DetailsIPDB, DetailsLLCDB, DetailsPhysDB)
from app.schemas import CounterpartyTypeChange, DetailsLLCUpdate, DetailsPhysUpdate
from app.services.reference_service import DuplicateCompanyError, ReferenceService


class CounterpartyTypeChangeTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
        for model in (CounterpartyIdentifierGuard, CounterpartyDB, CounterpartyDetailsDraftDB,
                      CounterpartyAdditionalDB, BankAccountDB, PersonDB, EmployeeDB, DetailsLLCDB, DetailsIPDB,
                      DetailsPhysDB, CounterpartyCheckDB):
            model.__table__.create(self.engine)
        self.db = Session(self.engine)
        self.db.add_all([
            CounterpartyIdentifierGuard(id=1),
            CounterpartyDB(id="a", type="LLC", short_name="A", full_name="Company A", is_internal=False, created_at=datetime.now()),
            CounterpartyDB(id="b", type="PHYSIC", short_name="B", full_name="Person B", is_internal=False, created_at=datetime.now()),
            DetailsLLCDB(id=1, counterparties_id="a", inn="123", kpp="456", ogrn="1", legal_address="A", actual_address="A", postal_address="A", director_person_id="p"),
            DetailsPhysDB(counterparty_id="b", person_id="p", inn="789"),
        ])
        self.db.commit()
        self.service = ReferenceService(self.db)
        self.adapter = TypeAdapter(CounterpartyTypeChange)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def change(self, cp_id, data):
        return self.service.change_counterparty_type(cp_id, self.adapter.validate_python(data))

    def test_change_and_restore_preserves_old_details_and_uses_active_inn(self):
        result = self.change("a", {"type": "IP", "details": {"inn": "789", "person_id": "p"}})
        self.assertEqual(result, {"id": "a", "type": "IP", "details_reused": False})
        self.assertEqual(self.db.get(CounterpartyDB, "a").type, "IP")
        self.assertEqual(self.db.query(DetailsLLCDB).filter_by(counterparties_id="a").one().inn, "123")
        self.assertEqual(self.service.list_counterparties("IP", None)[0]["inn"], "789")
        self.assertTrue(self.change("a", {"type": "LLC"})["details_reused"])
        self.assertEqual(self.db.get(CounterpartyDB, "a").type, "LLC")

    def test_new_company_cannot_duplicate_inn_and_kpp(self):
        details = {"inn": "123", "kpp": "456", "ogrn": "1", "legal_address": "A", "actual_address": "A", "postal_address": "A", "director_person_id": "p"}
        with self.assertRaises(DuplicateCompanyError):
            self.change("b", {"type": "LLC", "details": details})
        self.db.rollback()
        self.assertEqual(self.db.get(CounterpartyDB, "b").type, "PHYSIC")
        self.assertEqual(self.db.query(DetailsLLCDB).count(), 1)

    def test_rejects_mismatched_id(self):
        with self.assertRaises(ValueError):
            self.change("b", {"type": "IP", "details": {"inn": "123", "person_id": "p", "counterparty_id": "other"}})
        self.db.rollback()
        self.assertEqual(self.db.get(CounterpartyDB, "b").type, "PHYSIC")
        with self.assertRaises(ValidationError):
            self.adapter.validate_python({"type": "INVALID"})

    def test_does_not_replace_preexisting_target_details(self):
        self.change("a", {"type": "IP", "details": {"inn": "789", "person_id": "p"}})
        with self.assertRaises(ValueError):
            self.change("a", {"type": "LLC", "details": {"inn": "1", "kpp": "2", "ogrn": "3", "legal_address": "A", "actual_address": "A", "postal_address": "A", "director_person_id": "p"}})
        self.db.rollback()
        self.assertEqual(self.db.get(CounterpartyDB, "a").type, "IP")

    def test_api_change_type_and_validation(self):
        spec = importlib.util.spec_from_file_location("test_reference_routes", Path(__file__).resolve().parents[1] / "app/routes/reference_routes.py")
        routes = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(routes)
        app = FastAPI()
        app.include_router(routes.counterparties_router)
        app.dependency_overrides[get_db] = lambda: self.db
        app.dependency_overrides[get_session] = lambda: "test-session"
        with TestClient(app) as client:
            response = client.patch("/counterparties/a/type", json={"type": "IP", "details": {"inn": "789", "person_id": "p"}})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json(), {"id": "a", "type": "IP", "details_reused": False})
            self.assertEqual(client.patch("/counterparties/a/type", json={"type": "OTHER"}).status_code, 422)
            self.assertEqual(client.patch("/counterparties/missing/type", json={"type": "IP"}).status_code, 404)
            self.assertEqual(client.patch("/counterparties/a/type", json={"type": "PHYSIC", "details": {}}).status_code, 200)
            self.assertEqual(client.get("/counterparties/phys/a").status_code, 200)

    def test_empty_details_for_every_type_and_edit_phys_draft(self):
        self.change("a", {"type": "PHYSIC", "details": {}})
        self.assertIsNone(self.service.get_counterparty_phys("a")["personal_data"]["name"])
        self.service.update_details_phys("a", DetailsPhysUpdate(phone="123"))
        self.assertEqual(self.service.get_counterparty_phys("a")["personal_data"]["phone"], "123")
        self.change("a", {"type": "IP", "details": {}})
        self.assertIsNone(self.service.get_counterparty_ip("a")["details"]["inn"])
        self.change("b", {"type": "LLC", "details": {}})
        self.assertIsNone(self.service.get_counterparty_llc("b")["details"]["inn"])

    def test_partial_company_draft_and_duplicate_check(self):
        self.change("b", {"type": "LLC", "details": {"inn": "123"}})
        self.assertEqual(self.service.get_counterparty_llc("b")["details"]["inn"], "123")
        with self.assertRaises(DuplicateCompanyError):
            self.service.update_details_llc("b", DetailsLLCUpdate(kpp="456"))
        self.db.rollback()
        self.assertIsNone(self.service.get_counterparty_llc("b")["details"]["kpp"])
        self.service.update_details_llc("b", DetailsLLCUpdate(kpp="999", ogrn="1", legal_address="A", actual_address="A", postal_address="A", director_person_id="p"))
        self.assertIsNone(self.db.get(CounterpartyDetailsDraftDB, ("b", "LLC")))
        self.assertEqual(self.db.query(DetailsLLCDB).filter_by(counterparties_id="b").one().inn, "123")


if __name__ == "__main__":
    unittest.main()
