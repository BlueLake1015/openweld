# Batch 32 · Supplier and site integration

[56 missing fields](../results/sourcing/requests.csv) · [Baseline result](../results/sourcing/status.json) · [Component sources](../results/sourcing/lifecycle.csv) · [Original requirements](24-suppliers.md)

**All nine review areas remain on hold.** No vendor was contacted and no quote, sign-off or installed configuration was assumed. The repository has an offline evidence checker. Successful parsing leaves records unverified. Keep actual returns outside Git.

## Priority returns

1. **Scanner and optical timing** — Obtain LLT3000-25/BL order-specific CAD, drawing, cable exits, SDK manifest, conversion log, firmware revision and independent optical timebase. The [manufacturer download page](https://www.micro-epsilon.com/2d-3d-measurement/laser-profile-scanners/software/download/) supplies software through an email link. The local Aravis probe still lacks llt and mescan. The 250 Hz simulation does not establish access to a second gain channel or exposure identity.
2. **Torch** — Resolve the conventional and PAP interfaces with the [iWave Robotics instructions](https://manuals.fronius.com/html/4204260434/en-US.html) and the manufacturer's [CAD portal startup](https://cad-download.fronius.com/). Require the exact torch, collision unit, insulation, flange, retention, holder and hosepack as an assembly with tool datum. The 30 mm discrepancy in the provisional geometry remains open. The STEP reader verifies solid validity and reports extents in the supplied orientation. It cannot confirm order, alignment or mounting suitability.
3. **Fieldbus and control** — Obtain the actual copper RI module GSDML, selected module and submodule identifiers, recorded input states, CPU XML export and matching TIA project. The [Fronius manual](https://www.fronius.com/~/downloads/Perfect%20Welding/Operating%20Instructions/42%2C0410%2C2200.pdf) does not identify a site's installed configuration. The existing check compares the declared 40-byte process images, two raw reference words and the declared byte order.
4. **Motion** — The [eight operating points](../results/sourcing/drives.csv) use the higher load scenarios for the 4 and 8 mm leads. Provide evidence for the 23HS22-2804S and EM542S combination including supply, current convention and microstepping. The [motor drawing](https://www.omc-stepperonline.com/download/23HS22-2804S.pdf) cannot establish torque at speed. The curve checker requires exact RPM matches and retains negative margins. Installed leads, drive input compatibility, pulse records, encoder options, scale and alarm measurements are still missing.
5. **Site, independent review and procurement** — Provide the jurisdiction, service, electrical and facility records in the site section. The 17 review items require independent disposition. All 89 quotation lines are blank. The [materials table](../results/production/materials.csv) has eight prior catalog entries with historical subtotals of €2,196.83 for the cell and €12.09 for bench equipment. The mechanical scope and alternatives are unpriced. Board detail is separate from assembled prices. The ten donor stock conflicts remain open until reconciled against actual stock.

## Replacement options

The [Advantech ordering sheet](https://advdownload.advantech.com/productfile/PIS/UNO-2484G/file/UNO-2484G-V1_DS%28072425%2920250724202620.pdf#page=3) and [configurator](https://buy.advantech.com/Configure-System/bypn-UNO-2484G-7531BE.htm) support reviewing UNO-2484G-7531BE with the matching adapter separately from the legacy AE. Recheck network interfaces, storage, cooling, timing and availability before changing the baseline.

The [Siemens G2 manual](https://cache.industry.siemens.com/dl/files/791/109997791/att_1350879/v1/S71200_G2_system_manual_en-US_en-US.pdf) sections A.8.1 and A.10.1 give the module and board specifications used for the [G2 alternatives](../results/sourcing/replacement.csv). The screening model retains the 270 × 185 × 190 mm reservation and the previous 80 × 125 × 100 mm CPU plus cooling allowance. It assumes the signal board fits inside a free CPU slot. The signal module uses another 30 mm of rail. The two options are mutually exclusive in this comparison.

| Option for 6ES7214-1AH50-0XB0 | Analog inputs | Additional 5 V bus | Additional 24 V | Module loss | Spare width |
|---|---:|---:|---:|---:|---:|
| SB 1231, 6ES7231-4HD50-0XB0 | 4 | 28 mA | 30 mA | 1.4 W | 140 mm |
| SM 1231, 6ES7231-4HF50-0XB0 | 8 | 75 mA | 45 mA | 2.5 W | 110 mm |

Both studies leave 10 mm of vertical allowance and 65 mm depth. The external supply, internal bus and heat figures describe different budgets. Do not sum them as electrical demand. Review temperature derating, input types, ranges, scaling, common potentials, port access, firmware, project migration and the complete module stack before selecting hardware.

## Private intake workflow

Use an unused folder outside the checkout. The header-only curve file is optional. Its setup field should identify one supplier configuration across all speeds. Reference files must exist inside the private folder. The checker records content hashes. It does not execute vendor code, submit requests or open devices.

```bash
python -m tools.supplier_review --init /private/openweld-review
cp docs/results/sourcing/curve.csv /private/openweld-review/curve.csv
python -m tools.sourcing --folder /private/openweld-review
```

Populate the request and existing CSV templates with real returns. Keep attachment names relative to the folder. Run the last command again and compare the private hashes and outstanding items with the original submission. Use `--as-of YYYY-MM-DD` to reproduce a dated quotation check. The public baseline was evaluated on 2026-12-24 and contains no supplier evidence. No automated check changes the commissioning or welding qualification records.
