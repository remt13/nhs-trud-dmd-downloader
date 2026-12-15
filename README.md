# NHS dm+d EAN Table: automated weekly pipeline

Every Monday, this pipeline downloads the latest **NHS dm+d** (Dictionary of Medicines and Devices) release from the NHS **TRUD** API, builds a single table that links every product **EAN/GTIN barcode** to its product name and **UK legal category** (GSL, P or POM), and publishes it to a Google Sheet.

The goal is to give anyone working with UK pharmacy catalogues a reliable, always-current way to look up what a barcode is and whether it is a general sale, pharmacy-only or prescription-only product.

```
NHS TRUD API ──► download + unpack ──► join dm+d files ──► Google Sheet
 (item 24)       trud_download.py      build_ean_table.py   upload_to_sheets.py
                         └────────── GitHub Actions, weekly ──────────┘
```

## What the output looks like

One row per EAN, about 82,000 current EANs in the 14 December 2026 release:

| EAN | product_name | legal_category |
|---|---|---|
| 3574660411805 | Nicorette 500micrograms/dose nasal spray (McNeil Products Ltd) 10 ml | GSL |
| 3574660496970 | Benylin Mucus Cough Night oral solution (McNeil Products Ltd) 150 ml | P |
| 0085412161730 | Eribulin 880micrograms/2ml solution for injection vials (Baxter Healthcare Ltd) 1 vial | POM |

Columns: `EAN`, `GTIN_as_published`, `product_name`, `base_product_name`, `supplier`, `legal_category`, `pack_info`, `AMPP_id`, `VPP_id`, `gtin_start`, `gtin_end`, `pack_discontinued`.

## How it works

1. **`trud_download.py`** calls the TRUD API (`/api/v1/keys/{key}/items/24/releases?latest`), downloads the latest release, verifies its SHA-256 checksum, and unpacks it. The GTIN data ships as a zip nested inside the main archive, and the script unpacks those too (with a path check against zip-slip).
2. **`build_ean_table.py`** streams the large XML files and joins four of them:
   - GTIN file: pack ID to barcode
   - AMPP file: pack name and legal category code
   - AMP file: base product name and supplier code
   - lookup file: codes to readable text (for example `0003` to `POM`)
3. **`upload_to_sheets.py`** replaces the contents of one tab in a Google Sheet. EANs are written as text so leading zeros are kept.
4. **`.github/workflows/trud_weekly.yml`** runs all three on a schedule, or on demand from the Actions tab.

### Notes on the data

- By default only **current** GTINs are kept (no end date). Run `build_ean_table.py` with `--include-ended` to include retired ones.
- dm+d stores some EAN-13 codes as 14 digits with a leading zero. These are normalised to 13 digits so duplicates collapse. Genuine 14-digit codes (case and outer-pack barcodes) are left as they are.
- dm+d covers **medicines and devices**. Products with legal category `Not Applicable` are mostly devices and appliances, not general retail products.

## Setup

### 1. TRUD access
- Create a free account at [isd.digital.nhs.uk](https://isd.digital.nhs.uk/trud/users/guest/filters/0/home) and subscribe to **NHS dm+d** (item 24). Subscriptions can need approval.
- Copy your **API key** from your TRUD account page. Do not share it.

### 2. Google Sheets access
- In Google Cloud, enable the **Google Sheets API** and **Google Drive API**.
- Create a **service account** and download its JSON key.
- Create a Google Sheet and share it with the service account's email as **Editor**.
- Copy the Sheet ID from the URL (the part between `/d/` and `/edit`).

### 3. GitHub secrets
In **Settings, Secrets and variables, Actions**, add:

| Secret | Value |
|---|---|
| `TRUD_API_KEY` | your TRUD API key |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | the full contents of the service-account JSON file |
| `SHEET_ID` | the Google Sheet ID |

Then open **Actions, TRUD weekly download, Run workflow** to test. The schedule is every Monday at 07:00 UTC.

## Running locally

```bash
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

export TRUD_API_KEY=your_key       # Windows PowerShell: $env:TRUD_API_KEY="your_key"
python trud_download.py --items 24 --out data
python build_ean_table.py data/item_24/latest/xml --out ean_table.csv
```

## Security

- Credentials live only in GitHub secrets or environment variables. Nothing sensitive is committed.
- The downloaded dm+d files and the CSV are excluded by `.gitignore` and are never uploaded as public artifacts.

## Data source and licence

Source data: **NHS Dictionary of Medicines and Devices (dm+d)**, published by the NHS Business Services Authority and distributed through NHS Digital's TRUD service. It contains public sector information licensed under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/). Check the current dm+d and TRUD terms before redistributing the data.

This is an independent project and is not affiliated with or endorsed by the NHS.

The code in this repository is released under the MIT licence.
