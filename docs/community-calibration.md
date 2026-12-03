# Community colour calibration

File: `conflictguard/data/community_calibrations.json` (bundled with each release).

## Why calibration is needed

Sending the same colour code to different RGB parts gives different colours: LEDs, diffusers and firmware differ. To make "white" look the same everywhere, each part needs its own correction: three percentages for red, green and blue. Conflict Guard sends `colour x correction` to each part.

## Format

```json
{
  "schema_version": 1,
  "devices": {
    "lian li uni hub sl infinity": { "samples": [[100.0, 60.78, 30.59]], "reports": 1 }
  }
}
```

- Keys are the device name OpenRGB reports, in lower case, with `-` and `_` replaced by spaces, and without Conflict Guard's `#2` numbering.
- Each sample is one person's `[red, green, blue]` percentages (0-100).
- The value used is the **median** of all samples for each colour, so one unusual report can't skew it.
- `reports` is the number of people who contributed.

## Important caveats

- Values are **relative** to the other parts on the contributor's PC (often the brightest part is 100%). They work best when most of your parts are in the database.
- Some OpenRGB names identify a controller chip, not a product. "ENE DRAM" covers RAM from several brands. Treat those entries as approximate.
- Room lighting and personal perception affect results. Use the guided eye test in a dimly lit room.

## Contributing

1. Match your parts in RGB Studio (eye test or Fine-tune).
2. Community > Create share file. It contains only model names and percentages.
3. Open a "Share colour calibration" issue with the file's contents, or add your samples to the JSON file in a pull request.

## Online updates

Releases bundle the latest file. Users can also opt in to downloading updates between releases. Set `COMMUNITY_URL` in `conflictguard/rgb.py` to the raw GitHub URL of this file once the repository is public. The download is HTTPS-only, limited to 1 MB, and validated before use.
