"""Run with:  python -m unittest discover -s tests -v   (or pytest)"""
import asyncio
import os
import sys
import tempfile
import threading
import unittest
from datetime import date, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "test.db")

import appointment_service as appts  # noqa: E402
import database  # noqa: E402
import doctor_service  # noqa: E402
import tools  # noqa: E402
from validators import ValidationError, normalize_phone, parse_date, parse_time, spoken_to_digits  # noqa: E402


def first_free(doctor_query="cardio"):
    doc = doctor_service.search_doctors(doctor_query)[0]
    slot = doctor_service.get_open_slots(doc["id"], limit=1)[0]
    return doc, slot


class Base(unittest.TestCase):
    def setUp(self):
        database.init_db(reset=True)


class ValidatorTests(unittest.TestCase):
    def test_phone_ok(self):
        self.assertEqual(normalize_phone("98765-43210"), "9876543210")
        self.assertEqual(normalize_phone("+91 98765 43210"), "+919876543210")
        self.assertEqual(normalize_phone("nine eight seven six five four three two one oh"), "9876543210")

    def test_phone_bad(self):
        for bad in ["", "12345", "abc", "1111111111", "98765432101234567", "98765#43210"]:
            with self.assertRaises(ValidationError, msg=bad):
                normalize_phone(bad)

    def test_spoken(self):
        self.assertEqual(spoken_to_digits("five 5 oh"), "550")

    def test_time_and_date(self):
        self.assertEqual(parse_time("2 pm"), "14:00")
        self.assertEqual(parse_time("10:30 AM"), "10:30")
        self.assertEqual(parse_time("12 am"), "00:00")
        self.assertEqual(parse_date("tomorrow", date(2026, 11, 25)), "2026-11-26")
        self.assertEqual(parse_date("friday", date(2026, 11, 25)), "2026-11-27")
        with self.assertRaises(ValidationError):
            parse_time("25:99")


class ServiceTests(Base):
    def test_seed(self):
        self.assertEqual(len(doctor_service.list_doctors()), 6)
        s = doctor_service.get_stats()
        self.assertEqual(s["total_doctors"], 6)
        self.assertGreater(s["available_slots"], 50)
        self.assertGreaterEqual(s["completed_bookings"], 2)

    def test_search(self):
        self.assertEqual(doctor_service.search_doctors("heart")[0]["specialization"], "Cardiologist")
        self.assertEqual(doctor_service.search_doctors("Dr. Rohan")[0]["name"], "Dr. Rohan Mehta")
        self.assertEqual(doctor_service.search_doctors("skin")[0]["specialization"], "Dermatologist")
        self.assertEqual(doctor_service.search_doctors("astronaut"), [])

    def test_book_and_cancel_frees_slot(self):
        doc, slot = first_free()
        a = appts.book("9000000001", doc["id"], slot["slot_date"], slot["slot_time"])
        self.assertEqual(a["status"], "booked")
        open_after = [s["id"] for s in doctor_service.get_open_slots(doc["id"], limit=500)]
        self.assertNotIn(slot["id"], open_after)
        appts.cancel(a["id"], phone="9000000001")
        open_again = [s["id"] for s in doctor_service.get_open_slots(doc["id"], limit=500)]
        self.assertIn(slot["id"], open_again)

    def test_no_double_booking(self):
        doc, slot = first_free()
        appts.book("9000000001", doc["id"], slot["slot_date"], slot["slot_time"])
        with self.assertRaises(appts.BookingError):
            appts.book("9000000002", doc["id"], slot["slot_date"], slot["slot_time"])

    def test_no_double_booking_under_race(self):
        doc, slot = first_free()
        results = []

        def attempt(n):
            try:
                appts.book(f"90000001{n:02d}", doc["id"], slot["slot_date"], slot["slot_time"])
                results.append("ok")
            except appts.BookingError:
                results.append("taken")

        threads = [threading.Thread(target=attempt, args=(i,)) for i in range(8)]
        [t.start() for t in threads]; [t.join() for t in threads]
        self.assertEqual(results.count("ok"), 1)
        self.assertEqual(results.count("taken"), 7)

    def test_db_unique_index_blocks_duplicates_directly(self):
        doc, slot = first_free()
        appts.book("9000000001", doc["id"], slot["slot_date"], slot["slot_time"])
        import sqlite3
        with self.assertRaises(sqlite3.IntegrityError):
            with database.transaction() as c:
                c.execute("INSERT INTO patients(phone) VALUES ('9000000009')")
                pid = c.execute("SELECT id FROM patients WHERE phone='9000000009'").fetchone()["id"]
                c.execute("INSERT INTO appointments(patient_id,doctor_id,slot_id,appointment_date,appointment_time) VALUES (?,?,?,?,?)",
                          (pid, doc["id"], slot["id"], slot["slot_date"], slot["slot_time"]))

    def test_past_slot_rejected_and_cancel_rules(self):
        doc = doctor_service.search_doctors("fatima")[0]
        with database.transaction() as c:
            past = (date.today() - timedelta(days=1)).isoformat()
            c.execute("INSERT INTO available_slots(doctor_id,slot_date,slot_time) VALUES (?,?,?)", (doc["id"], past, "09:00"))
        with self.assertRaises(appts.BookingError):
            appts.book("9000000001", doc["id"], past, "09:00")
        with self.assertRaises(appts.BookingError):
            appts.cancel(99999)
        done = [a for a in appts.list_appointments() if a["status"] == "completed"][0]
        with self.assertRaises(appts.BookingError):
            appts.cancel(done["id"])

    def test_cancel_wrong_phone(self):
        doc, slot = first_free()
        a = appts.book("9000000001", doc["id"], slot["slot_date"], slot["slot_time"])
        with self.assertRaises(appts.BookingError):
            appts.cancel(a["id"], phone="9000000002")


class ToolTests(Base):
    def run_tool(self, name, args, session):
        return asyncio.run(tools.execute_tool(name, args, session=session))

    def test_availability_tool(self):
        r = tools.check_doctor_availability("cardiologist")
        self.assertTrue(r["success"])
        self.assertEqual(r["doctors"][0]["name"], "Dr. Anjali Sharma")
        self.assertTrue(r["doctors"][0]["availability"])
        self.assertFalse(tools.check_doctor_availability("dentist-on-mars")["success"])
        self.assertTrue(tools.check_doctor_availability()["success"])

    def test_phone_confirmation_gate(self):
        s = tools.ToolSession()
        doc, slot = first_free()
        args = dict(phone_number="9111111111", phone_confirmed=True, doctor=doc["name"],
                    date=slot["slot_date"], time=slot["slot_time"])
        # 1st call: even though the model claims confirmed, we must read back first
        r1 = self.run_tool("book_appointment", args, s)
        self.assertTrue(r1["needs_phone_confirmation"])
        self.assertEqual(r1["phone_read_back"], "9 1 1 1 1 1 1 1 1 1")
        # model tries again without the caller speaking: still blocked
        self.assertTrue(self.run_tool("book_appointment", args, s)["needs_phone_confirmation"])
        # caller says "yes"
        s.user_turns += 1
        r3 = self.run_tool("book_appointment", args, s)
        self.assertTrue(r3["success"], r3)
        self.assertIn("Reference number", r3["confirmation"])

    def test_book_asks_for_missing_slot_and_handles_taken(self):
        s = tools.ToolSession(); doc, slot = first_free()
        self.run_tool("book_appointment", dict(phone_number="9111111111", phone_confirmed=False, doctor=doc["name"]), s)
        s.user_turns += 1
        r = self.run_tool("book_appointment", dict(phone_number="9111111111", phone_confirmed=True, doctor=doc["name"]), s)
        self.assertTrue(r["needs_slot"])
        full = dict(phone_number="9111111111", phone_confirmed=True, doctor=doc["name"], date=slot["slot_date"], time=slot["slot_time"])
        self.assertTrue(self.run_tool("book_appointment", full, s)["success"])
        s2 = tools.ToolSession(); s2.readback_turn["9222222222"] = 0; s2.user_turns = 1
        again = self.run_tool("book_appointment", {**full, "phone_number": "9222222222"}, s2)
        self.assertFalse(again["success"])
        self.assertIn("taken", again["error"])

    def test_invalid_phone(self):
        r = tools.book_appointment("123", True, "Fatima", "tomorrow", "10:00")
        self.assertFalse(r["success"])

    def test_cancel_flow(self):
        s = tools.ToolSession()
        phone = "9876543210"  # seeded patient with an upcoming appointment
        r1 = self.run_tool("cancel_appointment", dict(phone_number=phone, phone_confirmed=False), s)
        self.assertTrue(r1["needs_phone_confirmation"])
        s.user_turns += 1
        r2 = self.run_tool("cancel_appointment", dict(phone_number=phone, phone_confirmed=True), s)
        self.assertTrue(r2["needs_selection"]); self.assertEqual(len(r2["appointments"]), 1)
        bad = self.run_tool("cancel_appointment", dict(phone_number=phone, phone_confirmed=True, appointment_id=9999), s)
        self.assertFalse(bad["success"])
        r3 = self.run_tool("cancel_appointment", dict(phone_number=phone, phone_confirmed=True,
                                                      appointment_id=r2["appointments"][0]["appointment_id"]), s)
        self.assertTrue(r3["success"]); self.assertEqual(r3["appointment"]["status"], "cancelled")
        r4 = self.run_tool("cancel_appointment", dict(phone_number=phone, phone_confirmed=True), s)
        self.assertFalse(r4["success"])

    def test_events_broadcast(self):
        class Hub:
            def __init__(self): self.msgs = []
            async def broadcast(self, m): self.msgs.append(m)
        h = Hub(); s = tools.ToolSession(); doc, slot = first_free()
        a = dict(phone_number="9333333333", phone_confirmed=True, doctor=doc["name"], date=slot["slot_date"], time=slot["slot_time"])
        s.readback_turn["9333333333"] = 0; s.user_turns = 1
        asyncio.run(tools.execute_tool("book_appointment", a, s, h))
        self.assertEqual(h.msgs[0]["type"], "appointment_booked")

    def test_unknown_tool(self):
        self.assertFalse(self.run_tool("drop_tables", {}, tools.ToolSession())["success"])


class VoiceAgentImportTests(unittest.TestCase):
    def test_pipecat_imports_support_installed_context_layout(self):
        import importlib.util
        import voice_agent

        if importlib.util.find_spec("pipecat") is None:
            self.skipTest("Pipecat is not installed")
        imports = voice_agent._imports()

        self.assertIn("OpenAILLMContext", imports)
        if "LLMContextAggregatorPair" in imports:
            self.assertTrue(callable(imports["LLMContextAggregatorPair"]))

    def test_piper_provider_uses_http_service_when_available(self):
        import importlib.util
        from unittest.mock import PropertyMock, patch

        if importlib.util.find_spec("pipecat") is None:
            self.skipTest("Pipecat is not installed")
        try:
            from pipecat.services.piper.tts import PiperHttpTTSService
        except ImportError:
            self.skipTest("Pipecat Piper HTTP service is not available")

        import voice_agent

        async def make_service():
            import aiohttp

            async with aiohttp.ClientSession() as session:
                return voice_agent.build_tts(session)

        with patch.object(type(voice_agent.settings), "resolved_tts",
                          new_callable=PropertyMock(return_value="piper")):
            service = asyncio.run(make_service())

        self.assertIsInstance(service, PiperHttpTTSService)
        self.assertEqual(service._base_url, f"{voice_agent.settings.piper_base_url.rstrip('/')}/synthesize")


if __name__ == "__main__":
    unittest.main()
