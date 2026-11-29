# Voice form filling — field accuracy

| Scope | Cases | Field recall | Field precision | Member count | Hallucinated | Median latency |
|---|---|---|---|---|---|---|
| overall | 12 | 0.989 | 1.0 | 1.0 | 0 | 5419 ms |
| en | 5 | 0.969 | 1.0 | 1.0 | 0 | 11681 ms |
| hi | 3 | 1.0 | 1.0 | 1.0 | 0 | 9468 ms |
| te | 4 | 1.0 | 1.0 | 1.0 | 0 | 3877 ms |

## Per case

### hh_en_basic (en) — 24/24 correct

### hh_en_correction (en) — 12/13 correct
- members.0.sex: expected 'M', got None
- follow-up questions: ['Member 1 · Head · 62 · Sex?', 'Member 1 · Head · 62 · Has Aadhaar?']

### hh_en_except (en) — 18/19 correct
- household.ration_card_type: expected 'NONE', got None
- follow-up questions: ['Village / area?']

### hh_en_vague (en) — 9/9 correct
- follow-up questions: ['Village / area?', 'Member 1 · Head · 31 · Has Aadhaar?']

### hh_te_basic (te) — 23/23 correct
- follow-up questions: ['సభ్యుడు 1 · కుటుంబ పెద్ద · 50 · ఆధార్ ఉందా?', 'సభ్యుడు 2 · భార్య / భర్త · 45 · ఆధార్ ఉందా?']

### hh_te_codemix (te) — 22/22 correct

### hh_te_correction (te) — 15/15 correct
- follow-up questions: ['గ్రామం / ప్రాంతం?']

### hh_te_numbers (te) — 14/14 correct
- follow-up questions: ['సభ్యుడు 1 · కుటుంబ పెద్ద · 35 · ఆధార్ ఉందా?', 'సభ్యుడు 2 · సోదరుడు · 28 · ఆధార్ ఉందా?']

### hh_hi_basic (hi) — 20/20 correct
- follow-up questions: ['सदस्य 1 · मुखिया · 42 · आधार है?', 'सदस्य 2 · पत्नी / पति · 38 · आधार है?']

### hh_hi_except (hi) — 20/20 correct
- follow-up questions: ['गाँव / इलाका?']

### hh_hi_correction (hi) — 10/10 correct
- follow-up questions: ['सदस्य 1 · मुखिया · 30 · आधार है?', 'सदस्य 2 · बहन · 26 · आधार है?']

### hh_en_no_info (en) — 0/0 correct
- follow-up questions: ['Tell me about each Member.', 'Village / area?']
