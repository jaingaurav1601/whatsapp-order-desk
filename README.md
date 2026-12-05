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

| Step | SIE call | SIE model | Where (`orderdesk.py`) |
|------|----------|-----------|------------------------|
| Voice note to text | `extract` | `openai/whisper-large-v3-turbo` | line 44 |
| Photo to text | `extract` | `lightonai/LightOnOCR-3-4B` | line 47 |
| PDF to text | `extract` | `docling` | line 50 |
| Text to typed JSON record, and reply drafting | `chat_completions` | `Qwen/Qwen3.8-27B-FP8` | `llm()` line 54-57, used by extraction (line 121) and `reply()` (line 152) |
| Catalogue embeddings and candidate retrieval (dense) | `encode` | `BAAI/bge-m3` | lines 35 (catalogue) and 74 (query) |
| Rerank and confidence | `score` | `Qwen/Qwen3-Reranker-4B` | line 78 |
| Outbound message guard | `chat_completions` | `Qwen/Qwen3Guard-Gen-4B` | line 164 |

All seven call sites go through one `SIEClient` (`orderdesk.py` line 25). In the demo video every case runs the live SIE pipeline: the panel says "Running on SIE: read, extract, match, rules, reply, guard" and the bottom captions read "Live on SIE, case N of 5" from 0:00 to 1:20, with the SIE models named in each caption.

The extraction step is shown the catalogue names so it can repair speech and OCR garbling, and the matcher then scores every line on its own. Confidence is `0.75 * reranker + 0.25 * embedding similarity`. At 0.72 or above the line is matched. Between 0.40 and 0.72 the agent asks. Below 0.40 it reports no match. A bare brand that several products share always asks.

## Rules (see `orderdesk.py`)

- Order value plus the customer's outstanding dues above their credit limit: held for the owner.
- A line more than 3x the customer's usual quantity: held for a person.
- Replies come back in the customer's language. A guard model checks each one, and a regex blocks any leak of internal credit data. A blocked reply is never sent.
- Every order carries `approval.required = true`. Committing money waits for a person.

## Evaluation: how well does the matcher work?

`python eval/run_eval.py` runs 64 messy item names against the 20-SKU catalogue (57 real items, 2 bare-brand cases, 5 items we do not stock). **I wrote the names myself** (typos, Hinglish, Devanagari, speech-style spellings), each with a known right answer. They are not real customer data and the catalogue is small and synthetic, so read the numbers as a regression test, not as a production accuracy claim. Raw rows are in `eval/results.json`.

| Variant | Auto-matched correctly | Wrong auto-match | Asked a person on a real item | Bare brand asked | Not-stocked item refused |
|---------|------------------------|------------------|-------------------------------|------------------|--------------------------|
| Shipped matcher (names + aliases, embedding + reranker) | 57/57 | 0 | 0 | 1/2 | 5/5 |
| Ablation: names only, no alias list | 52/57 | 0 | 5 | 1/2 | 5/5 |
| Ablation: embedding only, no reranker | 13/57 | 0 | 44 | 2/2 | 2/5 |

What this says, and does not say:
- The alias list matters. Dropping it loses 5 auto-matches (those go to a person instead of being guessed). Some eval names overlap the aliases, so the first row is flattered. The names-only row is the stricter test.
- Without the reranker the same confidence bands almost never clear the bar. That row is not a fair accuracy contest, because the bands were tuned for the blended score. It shows the reranker is what makes auto-matching possible, nothing more.
- No variant made a wrong auto-match on this set. The set is small, so zero errors is not a proven error rate.
- One miss in the shipped matcher: "tata ka saman" (a bare brand in a sentence) came back as no_match instead of asking which Tata product. It books nothing, but the reply would be less helpful than it should be.
- The extractor is shown catalogue names to repair garbled voice and OCR text. I did not measure an ablation without that hint, so I make no claim about how much it helps.

## Cost per order

`python eval/cost.py` adds up the `credits_charged` that SIE returns for every call while it processes each demo case end to end (extraction, matching, reply, guard). One credit is $0.00001 ([SIE Cloud FAQ](https://superlinked.com/docs/cloud/faq)).

| Case | Format | Credits | USD |
|------|--------|---------|-----|
| 1 | English text | 60 | $0.00060 |
| 2 | Hinglish text | 52 | $0.00052 |
| 3 | Hindi voice note | 109 | $0.00109 |
| 4 | PDF | 126 | $0.00126 |
| 5 | Photo | 95 | $0.00095 |
| Mean | | 88 | $0.00088 |

That is under a tenth of a US cent per order on SIE Serverless at today's rate book. It excludes the one-time catalogue embedding, hosting and the WhatsApp Business API fees, which I did not price.

## Market and business context

- **Who buys.** India has roughly 13 to 14 million kirana stores, and about 85 to 90 percent of mass grocery retail is still traditional trade ([Redseer, March 2026](https://redseer.com/digests/rethinking-fmcg-market-in-indias-hybrid-retail-economy/)). The government describes 1.4 crore (14 million) kiranas and is pushing FMCG procurement online through DigiDukaan ([PIB, 12 June 2026](https://www.pib.gov.in/PressReleasePage.aspx?PRID=2272311&lang=1&reg=3)).
- **Who serves them.** Brands reach those shops through distributors. Hindustan Unilever's own distribution presentation lists 3,000+ distributors for its network alone ([HUL](https://www.hul.co.in/files/origin/f08a742979752ed3e6a3d43e88577702ce6baef4.pdf/HUL-CD-Presentation-Final.pdf)). Each of them takes orders from many small shops.
- **Where orders arrive.** WhatsApp is the default business channel in India. Meta India says over 2 lakh small businesses use click-to-WhatsApp ads ([The Hindu BusinessLine, April 2025](https://www.thehindubusinessline.com/companies/over-2-lakh-smbs-in-india-use-whatsapp-ads-to-reach-customers-ravi-garg-director-business-messaging-meta-india/article69505553.ece)), and WhatsApp's India business is a large, regulated market ([TechCrunch, December 2025](https://techcrunch.com/2025/12/14/whatsapps-biggest-market-is-becoming-its-toughest-test/)).
- **Existing products.** Udyant, VIKMO and Shopap already sell WhatsApp order intake to distributors (see above). This repo does not claim to beat them. It is an open, inspectable reference.
- **Business model (my hypothesis, not researched).** A distributor would pay a monthly fee per desk. At under $0.001 of inference per order, model cost is not the constraint. Integration with each distributor's billing system and getting the catalogue clean are the real costs, and I have not tested either.

## Run it

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt pytest
export SIE_API_KEY=...        # free key from console.superlinked.com
pip install gtts reportlab pillow
python samples/make_samples.py   # builds the voice, PDF and photo inputs
python orderdesk.py samples/case*
pytest -q test_e2e.py
python eval/run_eval.py   # matcher eval and ablation
python eval/cost.py       # credits per demo order
```

## License

MIT, Copyright (c) 2026 Gaurav Jain. See LICENSE.
