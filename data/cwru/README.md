# data/cwru/ — CWRU reference data (pretraining only)

Place the **CWRU 48 kHz drive-end** `.mat` files here (Guide 4.2: 48 kHz is
closest to 51.2 kHz, so upsampling adds the fewest artifacts — `48000 -> 51200`
is exactly x16/15).

`ingestion/cwru_loader.py` reads the `*_DE_time` variable (drive-end accelerometer),
takes `fs`/class mapping from `config['cwru']`, and can upsample to `model_fs`.
Used **only** to pretrain the model (Phase 3), then transferred to ZHT1.
