**Workflow:** A distributor in India gets orders on WhatsApp as free-form messages and has to turn each one into a priced, checked sales order before dispatch.
**Input:** A WhatsApp text (English or Hinglish), a Hindi voice note, a PDF purchase order, or a photo of a handwritten list.
**Action:** Reads the message with SIE models, matches each messy item name to the catalogue with a confidence score, applies the distributor's rules and the customer's history, replies in the customer's language through a guard check, and parks the order for a person to approve.
**Proof:** `python orderdesk.py samples/case*` writes `output/results.json` (typed records, confidences, decisions and reasons, outbound messages with guard verdicts). `pytest test_e2e.py` runs the five cases live against SIE and passes.

Superlinked has permission to republish this project as an example.

# Order Desk: WhatsApp orders for Indian distributors (Infer-a-thon, Track 1)

Entry for Infer-a-thon Track 1, Agentic Businesses in India. Everything runs on the Superlinked Inference Engine (SIE). The catalogue, customers and orders are synthetic and the approval step is a mock: nothing here moves money or dispatches goods.

## What already exists

The closest products I found are WhatsApp order-intake tools for Indian distributors: Udyant (udyant.com), VIKMO (vikmo.app) and Shopap (shopap.tech). They also read text, voice and photos in Hindi, English and Hinglish. They are closed SaaS and I could not see inside them, so I do not claim they lack any of the behaviours below. What this project adds is an open, auditable reference you can read and run end to end: every line gets a confidence score, an unclear or unknown item is never guessed, every decision comes with a written reason in JSON, and the whole pipeline uses one inference API.

## The five demo cases

| # | Input | Format / language | What happens |
|---|-------|-------------------|--------------|
| 1 | `case1_whatsapp_en.txt` | text, English | Both items matched with high confidence, total computed, order waits for owner approval |
| 2 | `case2_whatsapp_hinglish.txt` | text, Hinglish | "Tata" is only a brand and three products carry it. The agent asks which one and books nothing |
| 3 | `case3_voice_hindi.mp3` | voice note, Hindi | Whisper mis-hears "Parle G" as two odd words. Extraction repairs it, and it still matches the right SKU with a score |
| 4 | `case4_purchase_order.pdf` | PDF, English | "Britania Gud Day" matches the right cookie. "Blue Premium Detergent Powder" is not in the catalogue, so the agent says so instead of picking a near item |
| 5 | `case5_photo_list.jpg` | photo (OCR), Hinglish | Order value plus dues is above the customer's credit limit. Held by rule for the owner. The reply never mentions the limit |

## How it uses SIE

| Step | SIE model |
|------|-----------|
| Voice note to text | `openai/whisper-large-v3-turbo` |
| Photo to text | `lightonai/LightOnOCR-3-4B` |
| PDF to text | `docling` |
| Text to typed JSON record, and reply drafting | `Qwen/Qwen3.8-27B-FP8` |
| Candidate retrieval (dense) | `BAAI/bge-m3` |
| Rerank and confidence | `Qwen/Qwen3-Reranker-4B` |
| Outbound message guard | `Qwen/Qwen3Guard-Gen-4B` |

The extraction step is shown the catalogue names so it can repair speech and OCR garbling, and the matcher then scores every line on its own. Confidence is `0.75 * reranker + 0.25 * embedding similarity`. At 0.72 or above the line is matched. Between 0.40 and 0.72 the agent asks. Below 0.40 it reports no match. A bare brand that several products share always asks.

## Rules (see `orderdesk.py`)

- Order value plus the customer's outstanding dues above their credit limit: held for the owner.
- A line more than 3x the customer's usual quantity: held for a person.
- Replies come back in the customer's language. A guard model checks each one, and a regex blocks any leak of internal credit data. A blocked reply is never sent.
- Every order carries `approval.required = true`. Committing money waits for a person.

## Run it

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
export SIE_API_KEY=...        # free key from console.superlinked.com
pip install gtts reportlab pillow
python samples/make_samples.py   # builds the voice, PDF and photo inputs
python orderdesk.py samples/case*
pytest -q test_e2e.py
```

## License

MIT. See LICENSE.
