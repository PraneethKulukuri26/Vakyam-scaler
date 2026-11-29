"""Credit book money, names, and the safety planner."""

from voice_engine.domain.khata.model import (
    Customer,
    CustomerSummary,
    Entry,
    clean_phone,
    format_rupees,
    name_similarity,
    normalize_name,
    parse_amount_paise,
)
from voice_engine.domain.khata.planner import plan_operations


def _cust(cid: str, name: str, balance: int = 0, phone: str | None = None) -> CustomerSummary:
    return CustomerSummary(
        customer=Customer(
            cid, "ws", name, phone, "2026-11-01T00:00:00+00:00", "2026-11-01T00:00:00+00:00"
        ),
        balance_paise=balance,
        entry_count=1,
        last_entry_at=None,
        last_payment_at=None,
    )


def _entry(eid: str, cid: str, amount: int) -> Entry:
    return Entry(eid, "ws", cid, "credit", amount, None, "voice", "q", None, "t", "t")


SAID = "రమేష్ 2 కిలోల బియ్యం 120 అప్పు, లక్ష్మి 500 కట్టింది"


def test_money_parsing_and_indian_formatting() -> None:
    assert parse_amount_paise(120) == 12000
    assert parse_amount_paise("1,250.50") == 125050
    assert parse_amount_paise("₹ 75") == 7500
    assert parse_amount_paise(0) is None
    assert parse_amount_paise(-5) is None
    assert parse_amount_paise(10_00_001) is None  # over ₹10 lakh: almost surely misheard
    assert parse_amount_paise("abc") is None
    assert parse_amount_paise(True) is None
    assert format_rupees(124000) == "₹1,240"
    assert format_rupees(125000000) == "₹12,50,000"
    assert format_rupees(12550) == "₹125.50"
    assert format_rupees(-50000) == "-₹500"


def test_names_ignore_respect_words_and_phone_cleanup() -> None:
    assert normalize_name("Ramesh garu") == normalize_name("ramesh")
    assert normalize_name("రమేష్ గారు") == normalize_name("రమేష్")
    assert normalize_name("Gupta ji") == "gupta"
    assert name_similarity("Ramesh", "Ramesh Kumar") >= 0.9
    assert name_similarity("Ramesh", "Suresh") < 0.85
    assert clean_phone("+91 98480 22338") == "9848022338"
    assert clean_phone("098480 22338") == "9848022338"
    assert clean_phone("12345") is None
    assert clean_phone("5848022338") is None  # Indian mobiles start 6-9


def test_new_and_existing_customers_and_invented_quotes() -> None:
    plan = plan_operations(
        [
            {
                "op_type": "credit",
                "customer_name": "రమేష్",
                "amount": 120,
                "description": "బియ్యం 2kg",
                "source_quote": "రమేష్ 2 కిలోల బియ్యం 120 అప్పు",
            },
            {
                "op_type": "payment",
                "customer_id": "c_lakshmi",
                "customer_name": "లక్ష్మి",
                "amount": 500,
                "source_quote": "లక్ష్మి 500 కట్టింది",
            },
            {
                "op_type": "credit",
                "customer_name": "Suresh",
                "amount": 999,
                "source_quote": "Suresh 999",
            },
        ],
        transcript=SAID,
        customers=[_cust("c_lakshmi", "లక్ష్మి", 80000)],
        recent_entries=[],
    )
    assert not plan.questions
    assert [a["type"] for a in plan.actions] == ["add_entry", "add_entry"]
    ramesh, lakshmi = plan.actions
    assert ramesh["customer_id"] is None and ramesh["new_customer_name"] == "రమేష్"
    assert ramesh["amount_paise"] == 12000 and ramesh["kind"] == "credit"
    assert lakshmi["customer_id"] == "c_lakshmi" and lakshmi["kind"] == "payment"
    assert any("not in what was said" in r for r in plan.rejected)  # Suresh was never said


def test_same_name_twins_and_close_names_become_questions() -> None:
    twins = [_cust("c1", "Ramesh", 50000, "9848000001"), _cust("c2", "Ramesh", 0, "9848000002")]
    said = "Ramesh 200 udhaar"
    # AI picked one twin but the speaker did not say which: ask.
    plan = plan_operations(
        [
            {
                "op_type": "credit",
                "customer_id": "c1",
                "customer_name": "Ramesh",
                "amount": 200,
                "source_quote": said,
            }
        ],
        transcript=said,
        customers=twins,
        recent_entries=[],
    )
    assert plan.questions and plan.questions[0]["kind"] == "choose_customer"
    values = [o["value"] for o in plan.questions[0]["options"]]
    assert values == ["c1", "c2", "new"]
    assert "…0001" in plan.questions[0]["options"][0]["label"]

    # Answering applies it to the chosen customer.
    answered = plan_operations(
        [
            {
                "op_type": "credit",
                "customer_id": "c1",
                "customer_name": "Ramesh",
                "amount": 200,
                "source_quote": said,
            }
        ],
        transcript=said,
        customers=twins,
        recent_entries=[],
        resolutions={0: {"customer": "c2"}},
    )
    assert not answered.questions and answered.actions[0]["customer_id"] == "c2"

    # A name close to an existing one is confirmed, not guessed.
    close = plan_operations(
        [{"op_type": "credit", "customer_name": "Ramesh", "amount": 50, "source_quote": said}],
        transcript=said,
        customers=[_cust("c9", "Ramesh Kumar")],
        recent_entries=[],
    )
    assert close.questions and close.questions[0]["options"][0]["value"] == "c9"


def test_missing_amount_asks_and_wrong_amount_is_rejected() -> None:
    said = "Ravi took rice and oil. Gopi 50,00,000 udhaar"
    plan = plan_operations(
        [
            {
                "op_type": "credit",
                "customer_name": "Ravi",
                "amount": None,
                "source_quote": "Ravi took rice and oil",
            },
            {
                "op_type": "credit",
                "customer_name": "Gopi",
                "amount": 5000000,
                "source_quote": "Gopi 50,00,000 udhaar",
            },
        ],
        transcript=said,
        customers=[],
        recent_entries=[],
    )
    assert [q["kind"] for q in plan.questions] == ["amount"]
    assert any("looks wrong" in r for r in plan.rejected)
    answered = plan_operations(
        [
            {
                "op_type": "credit",
                "customer_name": "Ravi",
                "amount": None,
                "source_quote": "Ravi took rice and oil",
            }
        ],
        transcript=said,
        customers=[],
        recent_entries=[],
        resolutions={0: {"amount": 30000}},
    )
    assert answered.actions[0]["amount_paise"] == 30000


def test_corrections_only_touch_recent_entries() -> None:
    said = "no not 120, 150"
    recent = [_entry("e1", "c1", 12000)]
    plan = plan_operations(
        [
            {
                "op_type": "correct_entry",
                "entry_id": "e1",
                "amount": 150,
                "source_quote": "not 120, 150",
            },
            {
                "op_type": "correct_entry",
                "entry_id": "e_old",
                "amount": 10,
                "source_quote": "not 120, 150",
            },
        ],
        transcript=said,
        customers=[_cust("c1", "Ramesh", 12000)],
        recent_entries=recent,
    )
    assert plan.actions == [
        {"type": "correct_entry", "entry_id": "e1", "amount_paise": 15000, "quote": "not 120, 150"}
    ]
    assert any("which entry" in r for r in plan.rejected)


def test_items_are_kept_summed_and_timed() -> None:
    from datetime import UTC, datetime

    from voice_engine.domain.khata.model import clean_items, items_text, parse_spoken_time

    now = datetime(2026, 11, 29, 9, 0, tzinfo=UTC)  # 14:30 in India
    said = "రమేష్ ఉదయం పది గంటలకు బియ్యం రెండు కిలోలు నూట ఇరవై, నూనె నూట ఎనభై తీసుకున్నాడు"
    plan = plan_operations(
        [
            {
                "op_type": "credit",
                "customer_name": "రమేష్",
                "amount": None,
                "items": [
                    {"name": "బియ్యం", "quantity": 2, "unit": "kg", "price": 120},
                    {"name": "నూనె", "quantity": None, "unit": None, "price": 180},
                ],
                "taken_at": "2026-11-29T10:00",
                "source_quote": said,
            }
        ],
        transcript=said,
        customers=[],
        recent_entries=[],
        now=now,
    )
    action = plan.actions[0]
    assert action["amount_paise"] == 30000  # no total said: sum of item prices
    assert [i["name"] for i in action["items"]] == ["బియ్యం", "నూనె"]
    assert action["items"][0] == {
        "name": "బియ్యం",
        "quantity": "2",
        "unit": "kg",
        "price_paise": 12000,
    }
    assert action["description"] == "బియ్యం 2 kg, నూనె"
    assert action["occurred_at"] == "2026-11-29T04:30:00+00:00"  # 10:00 India time

    # Future or very old times are ignored (entry is "now").
    assert parse_spoken_time("2026-11-29T22:00", now=now) is None
    assert parse_spoken_time("2025-01-01T10:00", now=now) is None
    assert parse_spoken_time("yesterday", now=now) is None
    assert parse_spoken_time("2026-11-28T18:00", now=now) == "2026-11-28T12:30:00+00:00"

    assert clean_items([{"name": "  "}, {"name": "పాలు", "quantity": 0.5, "unit": "L"}, "junk"]) == [
        {"name": "పాలు", "quantity": "0.5", "unit": "L", "price_paise": None}
    ]
    assert items_text([]) is None


def test_return_goods_lowers_balance_and_partial_remove_never_deletes_more() -> None:
    said = "రవి పెరుగు ప్యాకెట్ తిరిగి ఇచ్చేశాడు, పది రూపాయలు తీసేయ్"
    ravi = _cust("c_ravi", "రవి", 10000)
    plan = plan_operations(
        [
            {
                "op_type": "return_goods",
                "customer_id": "c_ravi",
                "amount": 10,
                "items": [{"name": "పెరుగు"}],
                "source_quote": said,
            }
        ],
        transcript=said,
        customers=[ravi],
        recent_entries=[],
    )
    action = plan.actions[0]
    assert action["kind"] == "payment" and action["amount_paise"] == 1000
    assert action["description"].startswith("↩")
    # The AI says "remove" but with a smaller amount: lower by 10, do not delete the 100 entry.
    recent = [_entry("e1", "c_ravi", 10000)]
    plan = plan_operations(
        [{"op_type": "remove_entry", "entry_id": "e1", "amount": 10, "source_quote": said}],
        transcript=said,
        customers=[ravi],
        recent_entries=recent,
    )
    assert plan.actions[0]["type"] == "add_entry" and plan.actions[0]["amount_paise"] == 1000


def test_same_name_group_id_and_look_alike_names_said_separately() -> None:
    twins = [_cust("c1", "రమేష్", 100, "9848000001"), _cust("c2", "రమేష్", 200, "9848000002")]
    said = "రమేష్ వంద అప్పు"
    plan = plan_operations(
        [
            {
                "op_type": "credit",
                "customer_id": "ask:రమేష్",
                "customer_name": "రమేష్",
                "amount": 100,
                "source_quote": said,
            }
        ],
        transcript=said,
        customers=twins,
        recent_entries=[],
    )
    assert plan.questions[0]["kind"] == "choose_customer" and not plan.actions
    # "not Arun's, it was Varun's": Varun is a new person, not a look-alike of Arun.
    said = "That 200 was not Arun's, it was Varun's"
    plan = plan_operations(
        [
            {
                "op_type": "credit",
                "customer_name": "Varun",
                "amount": 200,
                "source_quote": "it was Varun's",
            }
        ],
        transcript=said,
        customers=[_cust("c_arun", "Arun", 20000)],
        recent_entries=[],
    )
    assert not plan.questions and plan.actions[0]["new_customer_name"] == "Varun"


def test_correction_cannot_flip_kind_and_partial_prices_ask_for_total() -> None:
    said = "నరేష్ మూడొందలు కట్టాడు, లేదు లేదు నాలుగొందలు కట్టాడు"
    recent = [_entry("e_credit", "c_n", 50000)]  # an old CREDIT
    plan = plan_operations(
        [
            {
                "op_type": "correct_entry",
                "entry_id": "e_credit",
                "entry_kind": "payment",
                "amount": 400,
                "source_quote": "నాలుగొందలు కట్టాడు",
            }
        ],
        transcript=said,
        customers=[_cust("c_n", "నరేష్", 50000)],
        recent_entries=recent,
    )
    assert not plan.actions and any("wrong kind" in r for r in plan.rejected)

    said = "లత పాలు ముప్పై రూపాయలు, బ్రెడ్ కూడా తీసుకుంది, అప్పు"
    plan = plan_operations(
        [
            {
                "op_type": "credit",
                "customer_name": "లత",
                "amount": 30,
                "items": [{"name": "పాలు", "price": 30}, {"name": "బ్రెడ్"}],
                "source_quote": said,
            }
        ],
        transcript=said,
        customers=[],
        recent_entries=[],
    )
    assert [q["kind"] for q in plan.questions] == ["amount"]  # bread must not cost ₹0
