# Regenerating the demo video

The site's video is a scripted, silent recording of the demo app with closed captions timed from the recording itself.

```bash
python -m onehealth build && python -m onehealth serve --port 8765 &   # fresh data, app on :8765
(cd site && python -m http.server 8766 &)                           # static site (owner lookup scene)
mkdir -p out && node scripts/record_demo.js out                       # needs Node + Playwright with Chromium
cd out
ffmpeg -y -i raw.webm -an -c:v libx264 -pix_fmt yuv420p -crf 27 -preset slow -movflags +faststart -r 25 demo.mp4
ffmpeg -y -i raw.webm -an -c:v libvpx-vp9 -b:v 0 -crf 40 -row-mt 1 -r 25 demo.webm
ffmpeg -y -ss 2 -i demo.mp4 -frames:v 1 -vf "drawbox=x=0:y=0:w=24:h=24:color=0xfdfdfd:t=fill" -q:v 3 poster.jpg   # title card
cp demo.mp4 demo.webm poster.jpg captions.en.vtt ../site/media/
```

Rebuild the data before each recording: the walkthrough confirms a case, which changes the database.

# Rebuilding the product safety data (`site/products/data/`)

The "Is this pet product safe?" page uses official records only:

- **FDA-regulated animal drugs:** DailyMed's animal label bulk file (SPL XML), from https://dailymed.nlm.nih.gov/dailymed/spl-resources-all-drug-labels.cfm (the "Animal" zip, about 1.3 GB).
- **EPA-registered pet pesticides** (flea and tick collars, spot-ons, shampoos, sprays): EPA's PPIS bulk files plus the public PPLS product API.
- **FDA adverse-event counts** by ingredient come from `site/owners/data/`, so build that first (`build_fda_owner_data.py`).

```bash
python3 scripts/fetch_epa_pet_products.py path/to/ppis path/to/ppls.jsonl    # about 20 min; resumes
python3 scripts/build_product_data.py path/to/animal.zip path/to/ppls.jsonl  # writes site/products/data/
```

Official notices (FDA isoxazoline communication, Librela letter, EPA Seresto review and OIG report, EPA spot-on evaluation) are listed by hand in `NOTICES` in `build_product_data.py`. Add new ones there.

# Rebuilding the vet practice directory (`site/ask/vets.json`)

"Ask your vet" and the sign-in page search real US practices as you type, by name, town or ZIP code. About 45,600 practices: Overture Maps places categorised as a veterinarian, animal hospital or veterinary care (about 46,000, open and with confidence of at least 0.5), merged with every place tagged as a vet in OpenStreetMap (about 9,000). Rows listed by both are merged when the core name or phone matches within about 400 m. Towns and states missing from either source come from the US Census list of places. The commands are at the top of `build_vet_directory.py`. The page credits Overture Maps and OpenStreetMap, as their licences require.

`vets.json` holds only what search needs (name, town, state, ZIP, location). Phone, email and website are in `vets/<n>.json`, 1,000 practices per file, fetched once someone picks a practice.

`site/ask/zips.txt` is the centre of every US ZIP code area, from the Census ZCTA Gazetteer (`2023_Gaz_zcta_national.zip`). Typing a full ZIP code lists practices by distance from it. The shared search code is `site/ask/vetsearch.js`.

# Animal types and breeds

`build_fda_owner_data.py` maps every animal type in the FDA reports (about 100) to a group, and prints any it doesn't know. Each group's file lists its animal types and every breed reported for them, which the Symptoms page uses for its animal and breed pickers.

## FDA Form 1932a (`build_fda_form.py`)

Writes `site/report/fda-1932a.pdf`, the form the report page fills in. FDA publishes Form 1932a as an Adobe-only (XFA) form; the script takes FDA's accessible copy, opens it (it's encrypted with an empty password), removes the XFA layer and saves it, so ordinary PDF form fields work in any viewer. Rerun it when FDA updates the form. The copy FDA serves as of December 2026 still shows an OMB expiration date of 08/31/2026, so check for a newer version now and then.

    pip install -e ".[forms]"
    python3 scripts/build_fda_form.py
