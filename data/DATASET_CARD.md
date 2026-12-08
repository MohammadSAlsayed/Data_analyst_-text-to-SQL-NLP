# Dataset Card — KAUST NLP Text-to-SQL

Updated: 2026-12-08. Data preparation: Sultan Al-Mutairi. Independent Golden Test reviewer: Mohammad Al-Sayyid.

## Sources and licensing
- [b-mc2/sql-create-context](https://huggingface.co/datasets/b-mc2/sql-create-context) (2023): 78,577 English text-to-SQL examples derived from WikiSQL and Spider. Upstream card declares [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute b-mc2, WikiSQL (Zhong et al., 2017), and Spider (Yu et al., 2018); disclose changes. The original local source revision was not pinned; the revised files are identified by their fingerprints below.
- Golden Test: 100 team-created questions, SQL and expected results across five synthetic SQLite databases. The team's separate benchmark licensing/reuse terms have not been established. No production database is required.

## Preparation and splits
The local source contained 78,575 candidates. Removed three normalized duplicate triples; initial schema-grouped train/validation split was 74,768/3,804 (78,572 total). Following overlap screening, six additional training records were removed. Revised train: **74,762**. Validation: **3,804**. Total: **78,566**. Use train only for fine-tuning, validation only for development, and the Golden Test only for final evaluation. No exact normalized schema overlap between train and validation.

Training fields: `question`, `context` (CREATE TABLE schema), `answer` (SQL). Golden Test includes `id`, `question`, `db_id`, `schema`, `gold_sql`, `expected` (ordered rows), and compatibility fields. Benchmark allocation: analyst 15, sales 15, university 25, support 25, inventory 20.

## Quality and leakage checks
Benchmark commit: `07320ac3163b46675374a54907f706d30dd584ed`. Independent read-only SQL execution and exact expected-row comparison passed 100/100, with no errors. All six benchmark files matched their GitHub blob hashes. Sultan and Mohammad approved all 100 per the supplied workbook. Supplemental edge cases GT042, GT051, GT055 and GT089 are documented; original databases remain unchanged.

Normalized text comparisons found zero exact questions, question/schema pairs and schemas in the original train/validation files, but two identical reference SQL strings (GT011 and GT081). Word unigram/bigram TF-IDF nearest-neighbor screening and targeted review identified six records for conservative exclusion, associated with GT011, GT031, GT033 and GT081. Revised partitions have zero exact question, question/schema, schema or SQL matches with the Golden Test. See [verification report](../results/golden_test_verification.json). This is not proof of exhaustive semantic disjointness. The Golden Test is unchanged.

## Revised training-file fingerprints
- `sql_train_clean.jsonl`: SHA-256 `6dfda7028e0b0f79a3995a0d0f17eb36d15a1b4f8382afb9277331fa8c147437`
- `sql_validation_clean.jsonl`: SHA-256 `2f08be09a6414068073f18117ad6d6558441458a5435ce17ca957b7af306f469`

The revised training ZIP is supplied separately to Ali. Confirm these exact files and that training has not started before formal freeze. Do not use Golden Test for training, tuning or model selection.

## Limitations
Small synthetic databases and English-only questions cannot cover all real-world schemas or SQL dialects. SELECT-prefix screening does not prove SQL safety. Reference execution is not model accuracy; evaluate model and application safety separately. Lexical screening cannot guarantee detection of every semantic duplicate.
